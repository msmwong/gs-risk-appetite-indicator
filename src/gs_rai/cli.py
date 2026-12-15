"""Command-line interface (`gs-rai`) for Project Christian Risk Appetite Indicator."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import List, Optional

from gs_rai.alerts import (
    dispatch_email,
    load_json_state,
    render_alert_email,
    render_weekly_email,
)
from gs_rai.analytics import build_and_save_payload
from gs_rai.config import (
    DASHBOARD_PAYLOAD_PATH,
    DEFAULT_RECIPIENT_EMAIL,
    RAI_STATE_PATH,
)
from gs_rai.dashboard_builder import build_dashboard
from gs_rai.data_loader import load_all_rai_data
from gs_rai.models import compute_gs_rai

LOGGER = logging.getLogger(__name__)


def _load_payload(path: Path = DASHBOARD_PAYLOAD_PATH) -> dict:
    if not path.exists():
        raise FileNotFoundError(
            f"Payload not found at {path}. Run `gs-rai run` first to generate RAI outputs."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_run(args: argparse.Namespace) -> int:
    ds = load_all_rai_data(refresh=args.refresh)
    model = compute_gs_rai(ds)
    payload = build_and_save_payload(ds, model)

    out_html_msg = "(skipped: templates/dashboard.html not yet present)"
    try:
        out_html = build_dashboard()
        out_html_msg = str(out_html)
    except FileNotFoundError as exc:
        LOGGER.warning("Dashboard build deferred: %s", exc)

    latest = payload["latest"]
    hl = latest["headline"]
    mr = latest["macro_regime"]
    print(f"GS Risk Appetite Indicator Pipeline Complete ({latest['as_of_date']})")
    print(
        f"  Headline RAI   : {hl['value']:+.3f} ({hl['regime_label']}) | "
        f"WoW: {hl['wow_delta']:+.3f} | 5Y Pct: {hl['percentile_5y']:.1f}%"
    )
    print(
        f"  RAI Momentum   : {hl['momentum']:+.3f} (WoW: {hl['momentum_wow']:+.3f}) | "
        f"1M Cross-Asset Corr: {mr['cross_asset_corr_1m']:.3f}"
    )
    print("  Fixed Exhibit 45 Principal Components:")
    for pc in latest["pcs"]:
        print(
            f"    {pc['code']} {pc['name']:16s}: {pc['value']:+6.2f} "
            f"(WoW {pc['wow_delta']:+5.2f} | 5Y Z {pc['zscore_5y']:+5.2f}σ | "
            f"5Y Pct {pc['percentile_5y']:5.1f}%)"
        )
    print(f"  Payload JSON   : {DASHBOARD_PAYLOAD_PATH}")
    print(f"  Dashboard HTML : {out_html_msg}")
    return 0


def cmd_dashboard(_args: argparse.Namespace) -> int:
    out_html = build_dashboard()
    print(f"Rebuilt interactive dashboard: {out_html} ({out_html.stat().st_size / 1024:.1f} KB)")
    return 0


def cmd_weekly(args: argparse.Namespace) -> int:
    payload = _load_payload()
    rendered = render_weekly_email(payload)
    rec = dispatch_email(
        rendered=rendered,
        payload=payload,
        mode=args.mode,
        recipient=args.to or DEFAULT_RECIPIENT_EMAIL,
        force=args.force,
    )
    print(f"[weekly] status={rec['status']} | subject={rec['subject']} | preview={rec['preview_file']}")
    return 0


def cmd_alert(args: argparse.Namespace) -> int:
    payload = _load_payload()
    prev_state = load_json_state(RAI_STATE_PATH, None)
    rendered = render_alert_email(payload, prev_state=prev_state, force=args.force)
    rec = dispatch_email(
        rendered=rendered,
        payload=payload,
        mode=args.mode,
        recipient=args.to or DEFAULT_RECIPIENT_EMAIL,
        force=args.force,
    )
    print(
        f"[alert] status={rec['status']} | severity={rec['severity']} | triggers={rec['trigger_count']} | "
        f"subject={rec['subject']} | preview={rec['preview_file']}"
    )
    return 0


def cmd_audit(_args: argparse.Namespace) -> int:
    payload = _load_payload()
    cal = payload["calibration"]
    sample = cal["rai_sample"]
    m5 = cal["marquee_5y"]

    print(f"=== GS RAI CALIBRATION AUDIT (as of {payload['latest']['as_of_date']}) ===")
    print(f"\n1. vs RAI_SAMPLE.xls ({sample['window']['start']} to {sample['window']['end']}):")
    print(
        f"   Avg Corr={sample['avg_corr']} | Avg MAE={sample['avg_mae']} | "
        f"Headline Corr={sample['headline_corr']} | Headline MAE={sample['headline_mae']}"
    )
    print(f"   {'Metric':26s} {'GS Mean':>9s} {'Recon':>9s} {'MAE':>8s} {'Corr':>8s} {'Dir%':>7s} {'Sign%':>7s}")
    for row in sample["metrics"]:
        c_str = f"{row['corr']:8.4f}" if row["corr"] is not None else "     N/A"
        d_str = f"{row['direction_match_pct']:6.1f}%" if row["direction_match_pct"] is not None else "    N/A"
        s_str = f"{row['sign_match_pct']:6.1f}%" if row["sign_match_pct"] is not None else "    N/A"
        print(
            f"   {row['metric']:26s} {row['gs_mean']:9.4f} {row['recon_mean']:9.4f} "
            f"{row['mae']:8.4f} {c_str} {d_str} {s_str}"
        )

    print(f"\n2. vs Marquee 5Y Benchmark ({m5['window']['start']} to {m5['window']['end']}):")
    print(f"   {'PC':24s} {'Src':7s} {'Low':>7s} {'High':>7s} {'First':>7s} {'Last':>7s} {'Avg':>7s} {'Std':>7s} {'Z5Y':>7s} {'Pct':>7s}")
    for item in m5["series"]:
        for src_key, src_lbl in (("gs", "GS"), ("fixed", "Fixed"), ("empirical", "Emp")):
            st = item[src_key]
            print(
                f"   {item['label'][:24]:24s} {src_lbl:7s} "
                f"{st['low']:7.2f} {st['high']:7.2f} {st['first']:7.2f} {st['last']:7.2f} "
                f"{st['avg']:7.2f} {st['stddev']:7.3f} {st['zscore']:+7.2f} {st['percentile']:6.1f}%"
            )

    oas = cal.get("fred_oas_validation", [])
    if oas:
        print("\n3. Credit Proxy Validation vs FRED ICE BofA OAS (rolling 3Y overlap):")
        for item in oas:
            print(f"   {item['label']:52s}: r={item['z_corr']:+.4f} (n={item['n_days']}, {item['start']}..{item['end']})")

    emp_info = payload["meta"].get("empirical_pca_info", {})
    if emp_info:
        print("\n4. Empirical PCA vs Exhibit 45 Eigenvector Alignment:")
        print(f"   Sample: {emp_info.get('sample_start')}..{emp_info.get('sample_end')} (n={emp_info.get('n_obs')})")
        print(f"   Empirical R2% (PC1-4): {emp_info.get('r2_pct')} (cum={emp_info.get('cumulative_r2_pct')}%)")
        print(f"   Cosine Sim vs Ex.45  : {emp_info.get('cosine_similarity_vs_exhibit45')}")

    ml = cal.get("marquee_live", {})
    if ml.get("available"):
        print(
            f"\n5. Live GS Marquee RAI Overlay ({ml['window_start']} to {ml['as_of_date']}, "
            f"n={ml['n_days']}, source={ml['source']}):"
        )
        print(
            f"   Headline Full r={ml['headline_corr_full']} | 1Y r={ml['headline_corr_1y']} | "
            f"1Y MAE={ml['headline_mae_1y']} | Latest GS={ml['headline_latest_gs']:+.4f} "
            f"vs Recon={ml['headline_latest_recon']:+.4f} (Drift={ml['headline_latest_diff']:+.4f})"
        )
        print(
            f"   {'Metric':26s} {'GS Now':>8s} {'Recon':>8s} {'Drift':>8s} "
            f"{'1Y r':>7s} {'Full r':>7s} {'1Y MAE':>7s} {'Dir1Y%':>7s}"
        )
        for row in ml.get("metrics", []):
            c1 = f"{row['corr_1y']:7.4f}" if row["corr_1y"] is not None else "    N/A"
            cf = f"{row['full_corr']:7.4f}" if row["full_corr"] is not None else "    N/A"
            d1 = f"{row['direction_match_1y_pct']:6.1f}%" if row["direction_match_1y_pct"] is not None else "    N/A"
            print(
                f"   {row['metric']:26s} {row['gs_latest']:+8.4f} {row['recon_latest']:+8.4f} "
                f"{row['latest_diff']:+8.4f} {c1} {cf} {row['mae_1y']:7.4f} {d1}"
            )
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import threading

    from gs_rai.config import DIST_DIR

    if not (DIST_DIR / "index.html").exists():
        build_dashboard()

    refresh_lock = threading.Lock()

    class _RaiHandler(SimpleHTTPRequestHandler):
        def _send_json(self, code: int, body: dict) -> None:
            raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path.split("?", 1)[0] == "/api/health":
                self._send_json(200, {"ok": True, "mode": "local", "busy": refresh_lock.locked()})
                return
            super().do_GET()

        def do_POST(self) -> None:
            if self.path.split("?", 1)[0] != "/api/refresh":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return
            if not refresh_lock.acquire(blocking=False):
                self._send_json(409, {"ok": False, "error": "Refresh already in progress"})
                return
            try:
                ds = load_all_rai_data(refresh=True)
                model = compute_gs_rai(ds)
                payload = build_and_save_payload(ds, model)
                build_dashboard()
                self._send_json(200, {"ok": True, "payload": payload})
            except Exception as exc:  # pragma: no cover
                LOGGER.exception("Local on-demand refresh failed")
                self._send_json(500, {"ok": False, "error": str(exc)})
            finally:
                refresh_lock.release()

    handler = partial(_RaiHandler, directory=str(DIST_DIR))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    url = f"http://{args.host}:{args.port}/"
    print(f"Serving GS RAI interactive dashboard at {url} (POST /api/refresh enabled; Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gs-rai",
        description="Project Christian Risk Appetite Indicator: Goldman Sachs Paper No. 33 Multi-Asset RAI Engine",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run full data ingestion, RAI models, analytics, and dashboard build")
    p_run.add_argument("--refresh", action="store_true", help="Force fresh download from public APIs (ignore cache)")
    p_run.set_defaults(func=cmd_run)

    p_dash = sub.add_parser("dashboard", help="Rebuild standalone interactive HTML dashboard from cached payload")
    p_dash.set_defaults(func=cmd_dashboard)

    p_audit = sub.add_parser("audit", help="Print calibration scorecard vs RAI_SAMPLE.xls and Marquee 5Y benchmark")
    p_audit.set_defaults(func=cmd_audit)

    p_serve = sub.add_parser("serve", help="Serve interactive dashboard locally with POST /api/refresh endpoint")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    p_serve.set_defaults(func=cmd_serve)

    for name, fn, help_txt in (
        ("weekly", cmd_weekly, "Render or dispatch Monday Weekly GS RAI Briefing"),
        ("alert", cmd_alert, "Check extreme RAI / PC thresholds and render/dispatch alert"),
    ):
        p = sub.add_parser(name, help=help_txt)
        p.add_argument("--mode", choices=["dry-run", "draft", "send", "smtp"], default="dry-run")
        p.add_argument("--to", default=DEFAULT_RECIPIENT_EMAIL, help="Recipient email address(es), comma-separated")
        p.add_argument("--force", action="store_true", help="Bypass trigger check and deduplication")
        p.set_defaults(func=fn)

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
