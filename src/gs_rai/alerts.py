"""Extreme-regime alert trigger engine, Jinja2 email rendering, SHA-256 deduplication,
and Gmail CLI / SMTP dispatch for Project Christian Risk Appetite Indicator (GS RAI).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import smtplib
import ssl
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from gs_rai.config import (
    ALERT_CORR_1M_HIGH,
    ALERT_HEADLINE_HIGH,
    ALERT_HEADLINE_LOW_CRIT,
    ALERT_HEADLINE_LOW_WARN,
    ALERT_HISTORY_PATH,
    ALERT_MOMENTUM_ABS,
    ALERT_PC_ZSCORE_5Y,
    ALERT_PREVIEW_PATH,
    DEFAULT_DASHBOARD_URL,
    DEFAULT_RECIPIENT_EMAIL,
    DEFAULT_TIMEZONE,
    RAI_STATE_PATH,
    TEMPLATES_DIR,
    WEEKLY_PREVIEW_PATH,
)

MAX_ALERT_HISTORY_ENTRIES = 100
VALID_MODES = ("dry-run", "draft", "send", "smtp")


@dataclass
class RenderedEmail:
    """Rendered HTML email container for preview or dispatch."""

    email_type: str  # "weekly" or "alert"
    as_of_date: str
    subject: str
    headline: str
    severity: str    # "CRITICAL", "WARNING", "INFO"
    html: str
    triggers: List[Dict[str, Any]]
    fingerprint: str
    should_send: bool


def _now_hkt_str() -> str:
    return datetime.now(timezone.utc).astimezone(ZoneInfo(DEFAULT_TIMEZONE)).strftime(
        "%Y-%m-%d %H:%M:%S %Z"
    )


def _jinja_env(templates_dir: Path = TEMPLATES_DIR) -> Environment:
    return Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )


def load_json_state(path: Path, default: Any) -> Any:
    if not path.exists():
        return copy.deepcopy(default)
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json_state(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def _snapshot_state(payload: Dict[str, Any]) -> Dict[str, Any]:
    latest = payload["latest"]
    hl = latest["headline"]
    return {
        "as_of_date": str(latest["as_of_date"]),
        "updated_at_hkt": _now_hkt_str(),
        "rai_headline": hl["value"],
        "rai_momentum": hl["momentum"],
        "regime_label": hl["regime_label"],
        "cross_asset_corr_1m": latest["macro_regime"]["cross_asset_corr_1m"],
        "pcs": {p["id"]: {"value": p["value"], "zscore_5y": p["zscore_5y"]} for p in latest["pcs"]},
    }


def detect_rai_triggers(
    payload: Dict[str, Any],
    prev_state: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Detect extreme risk-appetite conditions across Headline RAI, PC1-PC4, Momentum, and 1M Correlation."""
    del prev_state  # Current level/extreme rules are evaluated directly against daily state; fingerprint handles dedup
    latest = payload["latest"]
    hl = latest["headline"]
    mr = latest["macro_regime"]
    triggers: List[Dict[str, Any]] = []

    hl_val = hl.get("value")
    if hl_val is not None:
        if hl_val <= ALERT_HEADLINE_LOW_CRIT:
            triggers.append(
                {
                    "code": "RAI_CAPITULATION",
                    "severity": "CRITICAL",
                    "title": f"Extreme Risk-Off Capitulation (Headline RAI {hl_val:+.2f})",
                    "metric": "Headline RAI",
                    "current_value": float(hl_val),
                    "threshold": float(ALERT_HEADLINE_LOW_CRIT),
                    "direction": "BELOW",
                    "rationale": (
                        "Headline RAI breached the -2.00 deep-stress capitulation threshold; "
                        "historically associated with elevated forward 6M-12M contrarian S&P 500 returns."
                    ),
                }
            )
        elif hl_val <= ALERT_HEADLINE_LOW_WARN:
            triggers.append(
                {
                    "code": "RAI_RISK_OFF",
                    "severity": "WARNING",
                    "title": f"Deep Risk-Off Stress (Headline RAI {hl_val:+.2f})",
                    "metric": "Headline RAI",
                    "current_value": float(hl_val),
                    "threshold": float(ALERT_HEADLINE_LOW_WARN),
                    "direction": "BELOW",
                    "rationale": (
                        "Headline RAI fell below -1.50, signaling broad multi-asset de-risking "
                        "across credit, equities, volatility, bonds, and FX."
                    ),
                }
            )
        elif hl_val >= ALERT_HEADLINE_HIGH:
            triggers.append(
                {
                    "code": "RAI_EUPHORIA",
                    "severity": "WARNING",
                    "title": f"Stretched Risk-On Euphoria (Headline RAI {hl_val:+.2f})",
                    "metric": "Headline RAI",
                    "current_value": float(hl_val),
                    "threshold": float(ALERT_HEADLINE_HIGH),
                    "direction": "ABOVE",
                    "rationale": (
                        "Headline RAI rose to +1.00 or higher, indicating stretched risk appetite "
                        "where GS Paper No. 33 documents asymmetric near-term equity pullback risk."
                    ),
                }
            )

    # PC1-PC4 extreme 5Y z-score breaches (|z_5y| >= 2.0)
    for pc in latest.get("pcs", []):
        z5 = pc.get("zscore_5y")
        if z5 is not None and abs(float(z5)) >= ALERT_PC_ZSCORE_5Y:
            is_pos = float(z5) > 0
            sev = "CRITICAL" if abs(float(z5)) >= 2.50 else "WARNING"
            triggers.append(
                {
                    "code": f"{pc['code']}_EXTREME",
                    "severity": sev,
                    "title": f"{pc['code']} ({pc['name']}) 5Y Extreme ({float(z5):+.2f}σ)",
                    "metric": f"{pc['code']}: {pc['name']} (5Y Z)",
                    "current_value": float(z5),
                    "threshold": float(ALERT_PC_ZSCORE_5Y if is_pos else -ALERT_PC_ZSCORE_5Y),
                    "direction": "ABOVE" if is_pos else "BELOW",
                    "rationale": (
                        f"{pc['code']} ({pc['name']}) sits at {pc['value']:+.2f} "
                        f"({pc['percentile_5y']:.1f}th 5Y pct): {pc['interpretation']}."
                    ),
                }
            )

    # RAI Momentum extreme (|rai_momentum| >= 1.50)
    mom_val = hl.get("momentum")
    if mom_val is not None and abs(float(mom_val)) >= ALERT_MOMENTUM_ABS:
        is_pos = float(mom_val) > 0
        triggers.append(
            {
                "code": "MOMENTUM_EXTREME",
                "severity": "WARNING",
                "title": f"Rapid Risk Appetite {'Surge' if is_pos else 'Unwind'} (Momentum {float(mom_val):+.2f})",
                "metric": "RAI Momentum (3M Δ)",
                "current_value": float(mom_val),
                "threshold": float(ALERT_MOMENTUM_ABS if is_pos else -ALERT_MOMENTUM_ABS),
                "direction": "ABOVE" if is_pos else "BELOW",
                "rationale": (
                    "3-month cross-asset risk appetite velocity breached ±1.50σ, "
                    "highlighting an unusually rapid regime transition."
                ),
            }
        )

    # 1M cross-asset correlation spike (>= 0.65)
    corr_val = mr.get("cross_asset_corr_1m")
    if corr_val is not None and float(corr_val) >= ALERT_CORR_1M_HIGH:
        triggers.append(
            {
                "code": "CORR_SPIKE",
                "severity": "WARNING",
                "title": f"Systemic Cross-Asset Correlation Spike ({float(corr_val):.2f})",
                "metric": "1M Avg Pairwise Subindex Corr",
                "current_value": float(corr_val),
                "threshold": float(ALERT_CORR_1M_HIGH),
                "direction": "ABOVE",
                "rationale": (
                    "1-month average pairwise correlation across the 5 RAI subindices exceeded 0.65, "
                    "signaling macro-driven 'risk-on/risk-off' correlation convergence."
                ),
            }
        )

    return triggers


def _compute_fingerprint(email_type: str, as_of_date: str, triggers: List[Dict[str, Any]]) -> str:
    canonical_trigs = [
        {
            "code": t.get("code"),
            "direction": t.get("direction"),
            "threshold": t.get("threshold"),
        }
        for t in triggers
    ]
    raw = json.dumps({"type": email_type, "date": as_of_date, "triggers": canonical_trigs}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def render_weekly_email(
    payload: Dict[str, Any],
    templates_dir: Path = TEMPLATES_DIR,
) -> RenderedEmail:
    """Render Monday Weekly GS RAI Briefing HTML email using Kiva's email_weekly.html."""
    latest = payload["latest"]
    hl = latest["headline"]
    as_of = str(latest["as_of_date"])
    hl_val = hl.get("value")
    hl_str = f"{hl_val:+.2f}" if hl_val is not None else "N/A"
    reg_label = hl.get("regime_label", "Neutral")

    subject = f"[GS RAI Weekly] Headline {hl_str} ({reg_label}) — {as_of}"
    lead = f"Global Risk Appetite sits at {hl_str} ({reg_label})"

    env = _jinja_env(templates_dir)
    tpl = env.get_template("email_weekly.html")
    html = tpl.render(
        report_date=as_of,
        generated_hkt=_now_hkt_str(),
        dashboard_url=payload.get("meta", {}).get("dashboard_url", DEFAULT_DASHBOARD_URL),
        headline=hl,
        pcs=latest["pcs"],
        subindices=latest["subindices"],
        macro_regime=latest["macro_regime"],
        top_movers=latest["top_movers"],
        contrarian_context=payload["contrarian_study"]["current_context"],
        calibration_note=payload["calibration"]["calibration_note"],
    )

    fp = _compute_fingerprint("weekly", as_of, [{"code": "WEEKLY", "direction": reg_label, "threshold": hl_val}])
    return RenderedEmail(
        email_type="weekly",
        as_of_date=as_of,
        subject=subject,
        headline=lead,
        severity="INFO",
        html=html,
        triggers=[],
        fingerprint=fp,
        should_send=True,
    )


def render_alert_email(
    payload: Dict[str, Any],
    prev_state: Optional[Dict[str, Any]] = None,
    force: bool = False,
    templates_dir: Path = TEMPLATES_DIR,
) -> RenderedEmail:
    """Render Event-Driven Extreme Risk Appetite Alert HTML email using Kiva's email_alert.html."""
    latest = payload["latest"]
    hl = latest["headline"]
    as_of = str(latest["as_of_date"])
    triggers = detect_rai_triggers(payload, prev_state=prev_state)
    should_send = bool(triggers) or force

    if any(t.get("severity") == "CRITICAL" for t in triggers):
        severity = "CRITICAL"
    elif triggers:
        severity = "WARNING"
    else:
        severity = "INFO"

    if triggers:
        lead = triggers[0]["title"]
    else:
        hl_val = hl.get("value")
        hl_str = f"{hl_val:+.2f}" if hl_val is not None else "N/A"
        lead = f"Routine RAI Check: Headline {hl_str} ({hl.get('regime_label', 'Neutral')})"

    subject = f"[GS RAI {severity}] {lead} — {as_of}"
    env = _jinja_env(templates_dir)
    tpl = env.get_template("email_alert.html")
    html = tpl.render(
        report_date=as_of,
        generated_hkt=_now_hkt_str(),
        dashboard_url=payload.get("meta", {}).get("dashboard_url", DEFAULT_DASHBOARD_URL),
        alert_severity=severity,
        alert_headline=lead,
        triggers=triggers,
        headline=hl,
        pcs=latest["pcs"],
        subindices=latest["subindices"],
        macro_regime=latest["macro_regime"],
    )

    fp = _compute_fingerprint("alert", as_of, triggers)
    return RenderedEmail(
        email_type="alert",
        as_of_date=as_of,
        subject=subject,
        headline=lead,
        severity=severity,
        html=html,
        triggers=triggers,
        fingerprint=fp,
        should_send=should_send,
    )


def _send_via_smtp(recipient: str, subject: str, html: str) -> None:
    host = (os.environ.get("SMTP_HOST") or "").strip() or "smtp.gmail.com"
    port_raw = (os.environ.get("SMTP_PORT") or "").strip()
    port = int(port_raw) if port_raw else 465
    user = (os.environ.get("SMTP_USER") or "").strip()
    password = (os.environ.get("SMTP_PASS") or os.environ.get("GMAIL_APP_PASSWORD") or "").strip()
    recipients = [r.strip() for r in str(recipient or "").split(",") if r.strip()]
    if not (user and password and recipients):
        raise RuntimeError("SMTP dispatch requires SMTP_USER, SMTP_PASS (or GMAIL_APP_PASSWORD), and recipient.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = ", ".join(recipients)
    msg.set_content(
        "This email requires an HTML-capable client. Open the Project Christian GS RAI dashboard for full details."
    )
    msg.add_alternative(html, subtype="html")

    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as srv:
            srv.login(user, password)
            srv.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as srv:
            srv.starttls(context=ctx)
            srv.login(user, password)
            srv.send_message(msg)


def _send_via_gmail_cli(recipient: str, subject: str, html: str, draft_only: bool = False) -> None:
    gmail_bin = shutil.which("gmail")
    if not gmail_bin:
        raise RuntimeError("`gmail` CLI binary not found on PATH.")
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
        tmp.write(html)
        html_path = tmp.name
    try:
        cmd = [
            gmail_bin,
            "drafts" if draft_only else "send",
            "create" if draft_only else "",
            "--to",
            recipient,
            "--subject",
            subject,
            "--html-file",
            html_path,
        ]
        cmd = [c for c in cmd if c]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    finally:
        try:
            os.unlink(html_path)
        except OSError:
            pass


def dispatch_email(
    rendered: RenderedEmail,
    payload: Dict[str, Any],
    mode: str = "dry-run",
    recipient: str = DEFAULT_RECIPIENT_EMAIL,
    force: bool = False,
    state_path: Path = RAI_STATE_PATH,
    history_path: Path = ALERT_HISTORY_PATH,
    preview_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Preview or dispatch a rendered email with SHA-256 deduplication and state persistence."""
    if mode not in VALID_MODES:
        raise ValueError(f"Unsupported mode '{mode}'. Choose from {VALID_MODES}.")

    out_preview = preview_path or (WEEKLY_PREVIEW_PATH if rendered.email_type == "weekly" else ALERT_PREVIEW_PATH)
    out_preview.parent.mkdir(parents=True, exist_ok=True)
    out_preview.write_text(rendered.html, encoding="utf-8")

    history: List[Dict[str, Any]] = load_json_state(history_path, [])
    already_sent = any(
        h.get("fingerprint") == rendered.fingerprint and h.get("status") == "SENT" for h in history
    )

    if not rendered.should_send and not force:
        status = "SKIPPED_NO_TRIGGER"
    elif already_sent and not force and mode != "dry-run":
        status = "SKIPPED_DUPLICATE"
    elif mode == "dry-run":
        status = "DRY_RUN_SAVED"
    elif mode == "smtp":
        _send_via_smtp(recipient=recipient, subject=rendered.subject, html=rendered.html)
        status = "SENT"
    elif mode == "send":
        _send_via_gmail_cli(recipient=recipient, subject=rendered.subject, html=rendered.html, draft_only=False)
        status = "SENT"
    elif mode == "draft":
        _send_via_gmail_cli(recipient=recipient, subject=rendered.subject, html=rendered.html, draft_only=True)
        status = "DRAFT_CREATED"
    else:
        status = "PREVIEW_ONLY"

    record = {
        "timestamp_hkt": _now_hkt_str(),
        "as_of_date": rendered.as_of_date,
        "email_type": rendered.email_type,
        "severity": rendered.severity,
        "mode": mode,
        "status": status,
        "subject": rendered.subject,
        "headline": rendered.headline,
        "trigger_count": len(rendered.triggers),
        "trigger_codes": [t.get("code") for t in rendered.triggers],
        "fingerprint": rendered.fingerprint,
        "preview_file": str(out_preview),
    }

    if mode != "dry-run" or not history_path.exists():
        history.insert(0, record)
        save_json_state(history_path, history[:MAX_ALERT_HISTORY_ENTRIES])
        save_json_state(state_path, _snapshot_state(payload))

    return record
