"""Calibration audit, cross-asset PC factor regressions, contrarian S&P 500 forward-return study,
and dashboard JSON/CSV serialization for GS RAI.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from gs_rai.config import (
    ALERT_HISTORY_PATH,
    CANONICAL_METRICS,
    COMPONENT_SPECS,
    CROSS_ASSET_SPECS,
    DAILY_CSV_PATH,
    DASHBOARD_PAYLOAD_PATH,
    DEFAULT_DASHBOARD_URL,
    DEFAULT_TIMEZONE,
    MACRO_EVENTS,
    MARQUEE_5Y_BENCHMARK_PATH,
    PC_META,
    RAI_SAMPLE_XLS_PATH,
    REPORT_START_DATE,
    SUBINDEX_META,
)
from gs_rai.data_loader import RAIDataset
from gs_rai.models import PC_COLUMNS, RAIModelOutput, SUBINDEX_COLUMNS


def _clean_float(val: Any, ndigits: int = 4) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, ndigits)


def _series_to_list(s: pd.Series, ndigits: int = 4) -> List[Optional[float]]:
    return [_clean_float(v, ndigits) for v in s.to_numpy()]


def _sanitize_json(obj: Any) -> Any:
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return obj


def _window_stats(s: pd.Series, window_days: int = 1260) -> Dict[str, Optional[float]]:
    """Compute Marquee-style 5Y window statistics (Low, High, First, Last, Median, Avg, StdDev, Zscore, Percentile)."""
    clean = s.dropna()
    if clean.empty:
        return {
            "low": None,
            "high": None,
            "first": None,
            "last": None,
            "median": None,
            "avg": None,
            "stddev": None,
            "zscore": None,
            "percentile": None,
        }
    end_dt = clean.index[-1]
    start_dt = end_dt - pd.DateOffset(years=5)
    win = clean.loc[clean.index >= start_dt]
    if len(win) < 20:
        win = clean.tail(window_days)

    arr = win.to_numpy(dtype=float)
    last_val = float(arr[-1])
    avg = float(np.mean(arr))
    std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
    zscore = (last_val - avg) / std if std > 1e-12 else 0.0
    pct = 100.0 * float(np.mean(arr <= last_val))

    return {
        "low": _clean_float(np.min(arr), 3),
        "high": _clean_float(np.max(arr), 3),
        "first": _clean_float(arr[0], 3),
        "last": _clean_float(last_val, 3),
        "median": _clean_float(np.median(arr), 3),
        "avg": _clean_float(avg, 3),
        "stddev": _clean_float(std, 4),
        "zscore": _clean_float(zscore, 2),
        "percentile": _clean_float(pct, 2),
    }


def _classify_headline_regime(value: Optional[float]) -> tuple[str, str]:
    """Map headline RAI level to human label and Kiva template tone ('bullish'|'caution'|'bearish'|'neutral')."""
    if value is None:
        return "Neutral", "neutral"
    if value >= 1.00:
        return "Euphoric / Stretched Risk-On", "caution"
    if value >= 0.40:
        return "Constructive Risk-On", "bullish"
    if value > -0.40:
        return "Neutral / Balanced", "neutral"
    if value > -1.50:
        return "Cautious / Risk-Off", "bearish"
    if value > -2.00:
        return "Deep Risk-Off Stress", "bearish"
    return "Extreme Capitulation", "bearish"


def _summarize_macro_regime(
    headline_val: Optional[float],
    pcs_summary: List[Dict[str, Any]],
    corr_1m: Optional[float],
) -> Dict[str, Any]:
    """Synthesize a concise macro regime label and 1-sentence interpretation from PC1-PC4 + correlation."""
    pc_map = {p["code"]: p for p in pcs_summary}
    pc1 = pc_map.get("PC1", {}).get("zscore_5y") or 0.0
    pc2 = pc_map.get("PC2", {}).get("zscore_5y") or 0.0
    pc3 = pc_map.get("PC3", {}).get("zscore_5y") or 0.0
    pc4 = pc_map.get("PC4", {}).get("zscore_5y") or 0.0

    # Determine dominant driver by absolute 5Y z-score
    drivers = [
        ("PC1", pc1, "Global Growth Optimism", "Global Growth Scare"),
        ("PC2", pc2, "Dovish Policy Relief", "Hawkish Rate Tightening"),
        ("PC3", pc3, "Weaker USD Reflation", "Strong USD Tightening"),
        ("PC4", pc4, "Benign Euro Periphery", "Euro Area Stress"),
    ]
    dom_code, dom_z, pos_lbl, neg_lbl = max(drivers, key=lambda d: abs(d[1]))

    if abs(dom_z) < 0.65:
        label = "Balanced Cross-Asset Regime"
    else:
        label = pos_lbl if dom_z >= 0 else neg_lbl
        # Add secondary qualifier if another factor is also strong
        sec_candidates = [d for d in drivers if d[0] != dom_code and abs(d[1]) >= 1.0]
        if sec_candidates:
            _, sz, sp, sn = max(sec_candidates, key=lambda d: abs(d[1]))
            label = f"{label} + {sp if sz >= 0 else sn}"

    hl_str = f"{headline_val:+.2f}" if headline_val is not None else "N/A"
    corr_str = f"{corr_1m:.2f}" if corr_1m is not None else "N/A"
    corr_note = (
        "elevated systemic co-movement"
        if (corr_1m is not None and corr_1m >= 0.65)
        else ("moderate cross-asset alignment" if (corr_1m is not None and corr_1m >= 0.35) else "dispersed cross-asset pricing")
    )

    summary = (
        f"Headline RAI sits at {hl_str} with {dom_code} ({dom_z:+.2f}σ vs 5Y) as the dominant macro impulse; "
        f"1M cross-asset correlation is {corr_str} ({corr_note})."
    )
    return {
        "label": label,
        "summary": summary,
        "cross_asset_corr_1m": _clean_float(corr_1m, 3),
    }


# ---------------------------------------------------------------------------
# 1. Calibration Audit vs RAI_SAMPLE.xls & Marquee 5Y Benchmark
# ---------------------------------------------------------------------------
def load_rai_sample_reference(path: Path = RAI_SAMPLE_XLS_PATH) -> Optional[pd.DataFrame]:
    """Load GS RAI_SAMPLE.xls into a wide DataFrame (date x 11 canonical metrics)."""
    if not path.exists():
        return None
    df = pd.read_excel(path, skiprows=2)
    if not {"date", "metricName", "metricValue"}.issubset(df.columns):
        return None
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    df["metricValue"] = pd.to_numeric(df["metricValue"], errors="coerce")
    df = df.dropna(subset=["date", "metricName", "metricValue"])
    piv = df.pivot_table(index="date", columns="metricName", values="metricValue")
    return piv.sort_index()


def compute_calibration_audit(
    dataset: RAIDataset,
    model: RAIModelOutput,
    sample_path: Path = RAI_SAMPLE_XLS_PATH,
    marquee_path: Path = MARQUEE_5Y_BENCHMARK_PATH,
) -> Dict[str, Any]:
    """Compare reconstructed series against GS RAI_SAMPLE.xls, Marquee 5Y stats, and FRED ICE BofA OAS."""
    # A. RAI_SAMPLE.xls (2021-12-01..2021-12-10)
    sample_ref = load_rai_sample_reference(sample_path)
    sample_rows: List[Dict[str, Any]] = []
    sample_window: Dict[str, Optional[str]] = {"start": None, "end": None}

    if sample_ref is not None and not sample_ref.empty:
        sample_window = {
            "start": sample_ref.index[0].strftime("%Y-%m-%d"),
            "end": sample_ref.index[-1].strftime("%Y-%m-%d"),
        }
        common_dates = sample_ref.index.intersection(model.canonical_fixed.index)
        for metric in CANONICAL_METRICS:
            if metric not in sample_ref.columns or metric not in model.canonical_fixed.columns:
                continue
            gs_s = sample_ref.loc[common_dates, metric].astype(float)
            rc_s = model.canonical_fixed.loc[common_dates, metric].astype(float)
            both = pd.concat([gs_s.rename("gs"), rc_s.rename("recon")], axis=1).dropna()
            if both.empty:
                continue
            mae = float(np.mean(np.abs(both["recon"] - both["gs"])))
            corr = float(both["gs"].corr(both["recon"])) if len(both) >= 3 and both["gs"].std() > 0 and both["recon"].std() > 0 else None
            # Daily direction agreement (change sign match)
            d_gs = both["gs"].diff().dropna()
            d_rc = both["recon"].diff().dropna()
            dir_match = float(100.0 * np.mean(np.sign(d_gs) == np.sign(d_rc))) if len(d_gs) > 0 else None
            sign_match = float(100.0 * np.mean(np.sign(both["gs"]) == np.sign(both["recon"])))
            pairs = [
                {
                    "date": dt.strftime("%Y-%m-%d"),
                    "gs": _clean_float(row["gs"], 4),
                    "recon": _clean_float(row["recon"], 4),
                }
                for dt, row in both.iterrows()
            ]
            sample_rows.append(
                {
                    "metric": metric,
                    "n_days": int(len(both)),
                    "gs_mean": _clean_float(both["gs"].mean(), 4),
                    "recon_mean": _clean_float(both["recon"].mean(), 4),
                    "mae": _clean_float(mae, 4),
                    "corr": _clean_float(corr, 4),
                    "direction_match_pct": _clean_float(dir_match, 1),
                    "sign_match_pct": _clean_float(sign_match, 1),
                    "daily_pairs": pairs,
                }
            )

    corrs_valid = [r["corr"] for r in sample_rows if r["corr"] is not None]
    maes_valid = [r["mae"] for r in sample_rows if r["mae"] is not None]
    hl_row = next((r for r in sample_rows if r["metric"] == "rai_headline"), None)

    rai_sample_summary = {
        "window": sample_window,
        "n_metrics": len(sample_rows),
        "avg_corr": _clean_float(np.mean(corrs_valid), 4) if corrs_valid else None,
        "avg_mae": _clean_float(np.mean(maes_valid), 4) if maes_valid else None,
        "headline_corr": hl_row["corr"] if hl_row else None,
        "headline_mae": hl_row["mae"] if hl_row else None,
        "metrics": sample_rows,
    }

    # B. Marquee 5Y Benchmark (2021-12-14..2026-12-10)
    marquee_comp: List[Dict[str, Any]] = []
    marquee_window: Dict[str, Optional[str]] = {"start": None, "end": None}
    if marquee_path.exists():
        m_ref = json.loads(marquee_path.read_text(encoding="utf-8"))
        w_start = pd.Timestamp(m_ref["window_start"])
        w_end = pd.Timestamp(m_ref["window_end"])
        marquee_window = {"start": m_ref["window_start"], "end": m_ref["window_end"]}

        for pc_id in PC_COLUMNS:
            gs_stats = m_ref["series"].get(pc_id)
            if not gs_stats:
                continue

            def _slice_stats(df_pcs: pd.DataFrame) -> Dict[str, Optional[float]]:
                s = df_pcs[pc_id].loc[(df_pcs.index >= w_start) & (df_pcs.index <= w_end)].dropna()
                if s.empty:
                    return {k: None for k in ("low", "high", "first", "last", "median", "avg", "stddev", "zscore", "percentile")}
                arr = s.to_numpy(dtype=float)
                last_v = float(arr[-1])
                avg_v = float(np.mean(arr))
                std_v = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
                z_v = (last_v - avg_v) / std_v if std_v > 1e-12 else 0.0
                pct_v = 100.0 * float(np.mean(arr <= last_v))
                return {
                    "low": _clean_float(np.min(arr), 2),
                    "high": _clean_float(np.max(arr), 2),
                    "first": _clean_float(arr[0], 2),
                    "last": _clean_float(last_v, 2),
                    "median": _clean_float(np.median(arr), 2),
                    "avg": _clean_float(avg_v, 2),
                    "stddev": _clean_float(std_v, 4),
                    "zscore": _clean_float(z_v, 2),
                    "percentile": _clean_float(pct_v, 2),
                }

            fx_stats = _slice_stats(model.fixed_pcs)
            em_stats = _slice_stats(model.empirical_pcs)

            marquee_comp.append(
                {
                    "id": pc_id,
                    "label": gs_stats["label"],
                    "gs": {
                        "low": gs_stats["low"],
                        "high": gs_stats["high"],
                        "first": gs_stats["first"],
                        "last": gs_stats["last"],
                        "median": gs_stats["median"],
                        "avg": gs_stats["avg"],
                        "stddev": gs_stats["stddev"],
                        "zscore": gs_stats["zscore"],
                        "percentile": gs_stats["percentile"],
                    },
                    "fixed": fx_stats,
                    "empirical": em_stats,
                    "delta_fixed": {
                        "stddev": _clean_float((fx_stats["stddev"] or 0.0) - float(gs_stats["stddev"]), 4),
                        "zscore": _clean_float((fx_stats["zscore"] or 0.0) - float(gs_stats["zscore"]), 2),
                        "percentile": _clean_float((fx_stats["percentile"] or 0.0) - float(gs_stats["percentile"]), 2),
                    },
                }
            )

    # C. Credit proxy validation vs FRED ICE BofA OAS (rolling 3Y overlap)
    oas_val: List[Dict[str, Any]] = []
    val_df = dataset.fred_validation_oas
    if not val_df.empty:
        checks = [
            ("us_ig", "BAMLC0A0CM", "US IG Proxy vs FRED ICE BofA US IG OAS"),
            ("us_hy_ig", "HY_MINUS_IG", "US HY-IG Proxy vs FRED ICE BofA HY-IG OAS"),
            ("eur_hy_ig", "BAMLHE00EHYIOAS", "EUR HY-IG Proxy vs FRED ICE BofA EUR HY OAS"),
            ("em_usd_credit", "BAMLEMCBPIOAS", "EM USD Credit Proxy vs FRED ICE BofA EM Corp OAS"),
        ]
        for comp_key, ref_key, label in checks:
            if ref_key == "HY_MINUS_IG":
                if {"BAMLH0A0HYM2", "BAMLC0A0CM"}.issubset(val_df.columns):
                    ref_s = val_df["BAMLH0A0HYM2"] - val_df["BAMLC0A0CM"]
                else:
                    continue
            elif ref_key in val_df.columns:
                ref_s = val_df[ref_key]
            else:
                continue
            ref_z = -(ref_s - ref_s.rolling(252, min_periods=126).mean()) / ref_s.rolling(252, min_periods=126).std(ddof=1)
            both = pd.concat([model.components_z[comp_key].rename("proxy"), ref_z.rename("fred_oas")], axis=1).dropna()
            if len(both) >= 60:
                oas_val.append(
                    {
                        "component": comp_key,
                        "label": label,
                        "n_days": int(len(both)),
                        "start": both.index[0].strftime("%Y-%m-%d"),
                        "end": both.index[-1].strftime("%Y-%m-%d"),
                        "z_corr": _clean_float(both["proxy"].corr(both["fred_oas"]), 4),
                    }
                )

    # D. Live GS Marquee RAI Overlay (optional, when GS_MARQUEE_CLIENT_ID / SECRET or local cache is available)
    metric_labels: Dict[str, str] = {
        "rai_headline": "Headline RAI (GSRAII)",
        "rai_momentum": "RAI Momentum (GSRAIM)",
        "rai_equities": "Equities Subindex",
        "rai_volatility": "Volatility Subindex",
        "rai_credit": "Credit Subindex",
        "rai_bonds": "Bonds Subindex",
        "rai_fx_gold": "FX & Gold Subindex",
        "rai_global_growth_pc1": "PC1: Global Growth",
        "rai_monetary_policy_pc2": "PC2: Monetary Policy",
        "rai_dollar_pc3": "PC3: Dollar",
        "rai_euro_area_risk_pc4": "PC4: Euro Area Risk",
    }
    marquee_live_summary: Dict[str, Any] = {
        "available": False,
        "source": dataset.source_meta.get("marquee_live_source", "unavailable"),
        "message": "Set GS_MARQUEE_CLIENT_ID and GS_MARQUEE_CLIENT_SECRET to enable live GS Marquee calibration overlay.",
    }
    ml_df = dataset.marquee_live
    if ml_df is not None and not ml_df.empty:
        report_idx = model.canonical_fixed.loc[
            model.canonical_fixed.index >= pd.Timestamp(REPORT_START_DATE)
        ].index
        common_live = ml_df.index.intersection(report_idx).sort_values()
        if len(common_live) >= 20:
            live_rows: List[Dict[str, Any]] = []
            live_series: Dict[str, List[Optional[float]]] = {}
            for metric in CANONICAL_METRICS:
                if metric not in ml_df.columns or metric not in model.canonical_fixed.columns:
                    continue
                gs_full = pd.to_numeric(ml_df.loc[common_live, metric], errors="coerce")
                rc_full = pd.to_numeric(model.canonical_fixed.loc[common_live, metric], errors="coerce")
                both = pd.concat([gs_full.rename("gs"), rc_full.rename("recon")], axis=1).dropna()
                if len(both) < 20:
                    continue
                diff_full = both["recon"] - both["gs"]
                full_corr = (
                    float(both["gs"].corr(both["recon"]))
                    if both["gs"].std() > 0 and both["recon"].std() > 0
                    else None
                )
                full_mae = float(np.mean(np.abs(diff_full)))
                full_rmse = float(np.sqrt(np.mean(diff_full.pow(2))))
                full_bias = float(np.mean(diff_full))

                both_1y = both.iloc[-252:]
                diff_1y = both_1y["recon"] - both_1y["gs"]
                corr_1y = (
                    float(both_1y["gs"].corr(both_1y["recon"]))
                    if len(both_1y) >= 10 and both_1y["gs"].std() > 0 and both_1y["recon"].std() > 0
                    else None
                )
                mae_1y = float(np.mean(np.abs(diff_1y)))
                d_gs_1y = both_1y["gs"].diff().dropna()
                d_rc_1y = both_1y["recon"].diff().dropna()
                dir_1y = (
                    float(100.0 * np.mean(np.sign(d_gs_1y) == np.sign(d_rc_1y)))
                    if len(d_gs_1y) > 0
                    else None
                )

                gs_latest = float(both["gs"].iloc[-1])
                rc_latest = float(both["recon"].iloc[-1])
                live_rows.append(
                    {
                        "metric": metric,
                        "label": metric_labels.get(metric, metric),
                        "n_days": int(len(both)),
                        "first_date": both.index[0].strftime("%Y-%m-%d"),
                        "last_date": both.index[-1].strftime("%Y-%m-%d"),
                        "gs_latest": _clean_float(gs_latest, 4),
                        "recon_latest": _clean_float(rc_latest, 4),
                        "latest_diff": _clean_float(rc_latest - gs_latest, 4),
                        "full_corr": _clean_float(full_corr, 4),
                        "full_mae": _clean_float(full_mae, 4),
                        "full_rmse": _clean_float(full_rmse, 4),
                        "full_bias": _clean_float(full_bias, 4),
                        "corr_1y": _clean_float(corr_1y, 4),
                        "mae_1y": _clean_float(mae_1y, 4),
                        "direction_match_1y_pct": _clean_float(dir_1y, 1),
                    }
                )
                aligned_gs = pd.to_numeric(ml_df[metric], errors="coerce").reindex(report_idx)
                live_series[metric] = _series_to_list(aligned_gs, 3)

            if live_rows:
                hl_live = next((r for r in live_rows if r["metric"] == "rai_headline"), None)
                fc_valid = [r["full_corr"] for r in live_rows if r["full_corr"] is not None]
                c1_valid = [r["corr_1y"] for r in live_rows if r["corr_1y"] is not None]
                m1_valid = [r["mae_1y"] for r in live_rows if r["mae_1y"] is not None]

                # 252D rolling correlation for headline RAI aligned to report_idx
                rolling_hl_corr: List[Optional[float]] = []
                if "rai_headline" in ml_df.columns and "rai_headline" in model.canonical_fixed.columns:
                    gs_hl_a = pd.to_numeric(ml_df["rai_headline"], errors="coerce").reindex(report_idx)
                    rc_hl_a = pd.to_numeric(model.canonical_fixed["rai_headline"], errors="coerce").reindex(report_idx)
                    rcorr = gs_hl_a.rolling(252, min_periods=126).corr(rc_hl_a)
                    rolling_hl_corr = _series_to_list(rcorr, 3)

                marquee_live_summary = {
                    "available": True,
                    "source": dataset.source_meta.get("marquee_live_source", "live_api"),
                    "as_of_date": common_live[-1].strftime("%Y-%m-%d"),
                    "window_start": common_live[0].strftime("%Y-%m-%d"),
                    "window_end": common_live[-1].strftime("%Y-%m-%d"),
                    "n_days": int(len(common_live)),
                    "n_metrics": len(live_rows),
                    "headline_corr_full": hl_live["full_corr"] if hl_live else None,
                    "headline_corr_1y": hl_live["corr_1y"] if hl_live else None,
                    "headline_mae_full": hl_live["full_mae"] if hl_live else None,
                    "headline_mae_1y": hl_live["mae_1y"] if hl_live else None,
                    "headline_latest_gs": hl_live["gs_latest"] if hl_live else None,
                    "headline_latest_recon": hl_live["recon_latest"] if hl_live else None,
                    "headline_latest_diff": hl_live["latest_diff"] if hl_live else None,
                    "avg_corr_full": _clean_float(np.mean(fc_valid), 4) if fc_valid else None,
                    "avg_corr_1y": _clean_float(np.mean(c1_valid), 4) if c1_valid else None,
                    "avg_mae_1y": _clean_float(np.mean(m1_valid), 4) if m1_valid else None,
                    "metrics": live_rows,
                    "series": live_series,
                    "headline_rolling_corr_1y": rolling_hl_corr,
                }

    hl_corr_str = f"{rai_sample_summary['headline_corr']:.2f}" if rai_sample_summary["headline_corr"] is not None else "N/A"
    hl_mae_str = f"{rai_sample_summary['headline_mae']:.2f}" if rai_sample_summary["headline_mae"] is not None else "N/A"
    pc1_std_gs = next((c["gs"]["stddev"] for c in marquee_comp if c["id"] == "rai_global_growth_pc1"), None)
    pc1_std_fx = next((c["fixed"]["stddev"] for c in marquee_comp if c["id"] == "rai_global_growth_pc1"), None)
    live_note = ""
    if marquee_live_summary.get("available"):
        live_note = (
            f" Live Marquee overlay ({marquee_live_summary['window_start']}..{marquee_live_summary['as_of_date']}): "
            f"Headline full r={marquee_live_summary['headline_corr_full']}, 1Y r={marquee_live_summary['headline_corr_1y']}, "
            f"latest drift={marquee_live_summary['headline_latest_diff']:+.3f}."
        )
    note = (
        f"Reconstructed from 100% free public daily feeds (27 GS Paper No. 33 components, strict zero-look-ahead 252D z-scores). "
        f"Vs RAI_SAMPLE.xls (Dec 2021): Headline r={hl_corr_str}, MAE={hl_mae_str}; "
        f"vs Marquee 5Y PC1 StdDev: {pc1_std_fx} vs GS {pc1_std_gs}.{live_note}"
    )

    return {
        "rai_sample": rai_sample_summary,
        "marquee_5y": {
            "window": marquee_window,
            "series": marquee_comp,
        },
        "marquee_live": marquee_live_summary,
        "fred_oas_validation": oas_val,
        "calibration_note": note,
    }


# ---------------------------------------------------------------------------
# 2. Cross-Asset Multi-Factor Regressions (Weekly returns on dPC1..dPC4)
# ---------------------------------------------------------------------------
def _ols_with_tstats(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    """OLS regression with intercept: returns (betas[4], t_stats[4], r2_total, partial_r2[4])."""
    n, k = X.shape
    if n <= k + 2:
        return np.full(k, np.nan), np.full(k, np.nan), float("nan"), np.full(k, np.nan)
    Xd = np.column_stack([np.ones(n), X])
    coef, *_ = np.linalg.lstsq(Xd, y, rcond=None)
    y_hat = Xd @ coef
    resid = y - y_hat
    ss_res = float(np.sum(resid ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0

    dof = max(n - (k + 1), 1)
    s2 = ss_res / dof
    cov = s2 * np.linalg.pinv(Xd.T @ Xd)
    se = np.sqrt(np.maximum(np.diag(cov), 1e-18))
    t_stats = coef[1:] / se[1:]

    # Incremental / semi-partial R2 (drop-one-factor delta R2, scaled cleanly)
    partial_r2 = np.zeros(k, dtype=float)
    for j in range(k):
        keep = [0] + [1 + m for m in range(k) if m != j]
        Xr = Xd[:, keep]
        cr, *_ = np.linalg.lstsq(Xr, y, rcond=None)
        ss_r = float(np.sum((y - Xr @ cr) ** 2))
        partial_r2[j] = max(0.0, (ss_r - ss_res) / ss_tot) if ss_tot > 1e-12 else 0.0

    return coef[1:], t_stats, float(np.clip(r2, 0.0, 1.0)), partial_r2


def compute_cross_asset_regressions(
    dataset: RAIDataset,
    model: RAIModelOutput,
) -> Dict[str, Any]:
    """Weekly cross-asset regressions on Fixed Exhibit 45 PC1-PC4 weekly changes."""
    pcs_w = model.fixed_pcs.loc[model.fixed_pcs.index >= pd.Timestamp(REPORT_START_DATE)].resample("W-FRI").last()
    d_pcs_w = pcs_w.diff()
    prices_w = dataset.cross_asset_prices.loc[dataset.cross_asset_prices.index >= pd.Timestamp(REPORT_START_DATE)].resample("W-FRI").last()
    rets_w = np.log(prices_w / prices_w.shift(1)) * 100.0  # weekly log return in %

    end_dt = pcs_w.index[-1]
    lookback_starts = {
        "1M": end_dt - pd.DateOffset(months=1),
        "3M": end_dt - pd.DateOffset(months=3),
        "YTD": pd.Timestamp(year=end_dt.year, month=1, day=1),
        "1Y": end_dt - pd.DateOffset(years=1),
    }

    assets_out: List[Dict[str, Any]] = []
    for spec in CROSS_ASSET_SPECS:
        tkr = spec["ticker"]
        if tkr not in rets_w.columns:
            continue
        joined = pd.concat([rets_w[tkr].rename("y"), d_pcs_w], axis=1).dropna()
        if len(joined) < 60:
            continue

        X_full = joined[list(PC_COLUMNS)].to_numpy(dtype=float)
        y_full = joined["y"].to_numpy(dtype=float)
        betas_full, t_full, r2_full, _ = _ols_with_tstats(X_full, y_full)

        # Latest 1Y (52 weeks) rolling betas and partial R2
        j1y = joined.tail(52)
        betas_1y, t_1y, r2_1y, pr2_1y = _ols_with_tstats(
            j1y[list(PC_COLUMNS)].to_numpy(dtype=float),
            j1y["y"].to_numpy(dtype=float),
        )

        # Actual vs PC-fitted cumulative return decomposition across 1M, 3M, YTD, 1Y
        # Uses latest 1Y factor betas (or full-sample if <26 obs) applied to cumulative dPC over lookback
        b_use = betas_1y if not np.any(np.isnan(betas_1y)) else betas_full
        lb_dict: Dict[str, Any] = {}
        for lb_name, lb_start in lookback_starts.items():
            sub_lb = joined.loc[joined.index >= lb_start]
            if sub_lb.empty:
                lb_dict[lb_name] = None
                continue
            actual_pct = float(sub_lb["y"].sum())
            dpc_sum = sub_lb[list(PC_COLUMNS)].sum().to_numpy(dtype=float)
            contribs = b_use * dpc_sum
            fitted_pct = float(np.sum(contribs))
            lb_dict[lb_name] = {
                "actual_pct": _clean_float(actual_pct, 2),
                "fitted_pct": _clean_float(fitted_pct, 2),
                "residual_pct": _clean_float(actual_pct - fitted_pct, 2),
                "contribs": [_clean_float(c, 2) for c in contribs],
            }

        assets_out.append(
            {
                "ticker": tkr,
                "name": spec["name"],
                "group": spec["group"],
                "n_weeks": int(len(joined)),
                "r2_total": _clean_float(100.0 * r2_full, 1),
                "r2_1y": _clean_float(100.0 * r2_1y, 1),
                "betas_full": [_clean_float(b, 3) for b in betas_full],
                "t_stats": [_clean_float(t, 2) for t in t_full],
                "betas_1y": [_clean_float(b, 3) for b in betas_1y],
                "t_stats_1y": [_clean_float(t, 2) for t in t_1y],
                "partial_r2_1y": [_clean_float(100.0 * p, 1) for p in pr2_1y],
                "lookbacks": lb_dict,
            }
        )

    # 1Y (52-week) rolling beta histories for bellwether assets (Gold, US 10Y, US 30Y, S&P 500, EM, US HY)
    bellwethers = ("GLD", "IEF", "TLT", "SPY", "EEM", "HYG")
    rolling_betas: Dict[str, Any] = {}
    for tkr in bellwethers:
        if tkr not in rets_w.columns:
            continue
        joined = pd.concat([rets_w[tkr].rename("y"), d_pcs_w], axis=1).dropna()
        if len(joined) < 60:
            continue
        dates_b: List[str] = []
        b_hist: List[List[Optional[float]]] = [[], [], [], []]
        r2_hist: List[Optional[float]] = []
        X_all = joined[list(PC_COLUMNS)].to_numpy(dtype=float)
        y_all = joined["y"].to_numpy(dtype=float)
        idx_all = joined.index
        for end_i in range(52, len(joined) + 1):
            b_w, _, r2_w, _ = _ols_with_tstats(X_all[end_i - 52 : end_i], y_all[end_i - 52 : end_i])
            dates_b.append(idx_all[end_i - 1].strftime("%Y-%m-%d"))
            for k in range(4):
                b_hist[k].append(_clean_float(b_w[k], 3))
            r2_hist.append(_clean_float(100.0 * r2_w, 1))
        rolling_betas[tkr] = {
            "dates": dates_b,
            "pc1": b_hist[0],
            "pc2": b_hist[1],
            "pc3": b_hist[2],
            "pc4": b_hist[3],
            "r2_1y": r2_hist,
        }

    return {
        "assets": assets_out,
        "rolling_betas_1y": rolling_betas,
    }


# ---------------------------------------------------------------------------
# 3. Contrarian S&P 500 Forward-Return Matrix (GS Paper No. 33 Exhibit 8)
# ---------------------------------------------------------------------------
def compute_contrarian_study(
    dataset: RAIDataset,
    model: RAIModelOutput,
) -> Dict[str, Any]:
    """Strictly causal conditional S&P 500 forward returns & hit ratios across Headline RAI buckets."""
    spx_col = "^GSPC" if "^GSPC" in dataset.cross_asset_prices.columns else "SPY"
    spx = dataset.cross_asset_prices[spx_col]
    hl = model.headline

    df = pd.DataFrame({"rai": hl, "spx": spx}).loc[hl.index >= pd.Timestamp(REPORT_START_DATE)].dropna()
    horizons = {"1m": 21, "3m": 63, "6m": 126, "1y": 252}
    for h_key, h_days in horizons.items():
        df[f"fwd_{h_key}"] = (df["spx"].shift(-h_days) / df["spx"] - 1.0) * 100.0

    def _bucket_stats(sub: pd.DataFrame, label: str, threshold: Optional[float] = None) -> Dict[str, Any]:
        out: Dict[str, Any] = {"bucket": label, "threshold": threshold, "n": int(len(sub))}
        for h_key in horizons:
            s = sub[f"fwd_{h_key}"].dropna()
            out[f"fwd_{h_key}_avg"] = _clean_float(s.mean(), 2) if not s.empty else None
            out[f"fwd_{h_key}_med"] = _clean_float(s.median(), 2) if not s.empty else None
            out[f"fwd_{h_key}_hit"] = _clean_float(100.0 * (s > 0).mean(), 1) if not s.empty else None
            out[f"n_{h_key}"] = int(len(s))
        return out

    unconditional = _bucket_stats(df, "All Days (Unconditional)", None)

    above_thresholds = [1.20, 1.00, 0.80, 0.50, 0.25, 0.00]
    above_buckets = [
        _bucket_stats(df.loc[df["rai"] >= thr], f"RAI >= {thr:+.2f}", thr)
        for thr in above_thresholds
    ]

    below_thresholds = [0.00, -0.25, -0.50, -0.80, -1.00, -1.50, -2.00]
    below_buckets = [
        _bucket_stats(df.loc[df["rai"] <= thr], f"RAI <= {thr:+.2f}", thr)
        for thr in below_thresholds
    ]

    # Current regime contrarian context (matching Kiva's email_weekly.html contrarian_context contract)
    latest_rai = float(df["rai"].iloc[-1]) if not df.empty else 0.0
    if latest_rai >= 1.00:
        cur_sub = df.loc[df["rai"] >= 1.00]
        cur_label = "RAI >= +1.00 (Stretched Risk-On)"
    elif latest_rai >= 0.50:
        cur_sub = df.loc[df["rai"] >= 0.50]
        cur_label = "RAI >= +0.50 (Constructive Risk-On)"
    elif latest_rai > -0.50:
        cur_sub = df.loc[(df["rai"] > -0.50) & (df["rai"] < 0.50)]
        cur_label = "-0.50 < RAI < +0.50 (Neutral)"
    elif latest_rai > -1.00:
        cur_sub = df.loc[df["rai"] <= -0.50]
        cur_label = "RAI <= -0.50 (Cautious Risk-Off)"
    elif latest_rai > -1.50:
        cur_sub = df.loc[df["rai"] <= -1.00]
        cur_label = "RAI <= -1.00 (Elevated Risk-Off)"
    else:
        cur_sub = df.loc[df["rai"] <= -1.50]
        cur_label = "RAI <= -1.50 (Deep Capitulation)"

    cur_stats = _bucket_stats(cur_sub, cur_label, None)
    current_context = {
        "bucket": cur_label,
        "n": cur_stats["n_1y"],
        "spx_1m_avg": cur_stats["fwd_1m_avg"],
        "spx_3m_avg": cur_stats["fwd_3m_avg"],
        "spx_6m_avg": cur_stats["fwd_6m_avg"],
        "spx_1y_avg": cur_stats["fwd_1y_avg"],
        "spx_1y_hit": cur_stats["fwd_1y_hit"],
    }

    # Weekly sampled scatter points for 12M forward return vs Headline RAI
    w_df = df.resample("W-FRI").last().dropna(subset=["rai", "fwd_1y"])
    scatter_12m = [
        {
            "date": dt.strftime("%Y-%m-%d"),
            "rai": _clean_float(row["rai"], 3),
            "fwd_12m_pct": _clean_float(row["fwd_1y"], 2),
        }
        for dt, row in w_df.iterrows()
    ]

    return {
        "benchmark_ticker": spx_col,
        "unconditional": unconditional,
        "above_buckets": above_buckets,
        "below_buckets": below_buckets,
        "current_context": current_context,
        "scatter_12m": scatter_12m,
    }


# ---------------------------------------------------------------------------
# 4. Build & Serialize dashboard_payload.json and gs_rai_daily.csv
# ---------------------------------------------------------------------------
def _load_alert_history(path: Path = ALERT_HISTORY_PATH) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []
    except Exception:
        return []


def build_and_save_payload(
    dataset: RAIDataset,
    model: RAIModelOutput,
    payload_path: Path = DASHBOARD_PAYLOAD_PATH,
    csv_path: Path = DAILY_CSV_PATH,
    alert_history_path: Path = ALERT_HISTORY_PATH,
) -> Dict[str, Any]:
    """Assemble full dashboard_payload.json and save both JSON payload and daily CSV."""
    report_mask = model.canonical_fixed.index >= pd.Timestamp(REPORT_START_DATE)
    idx = model.canonical_fixed.index[report_mask]
    dates = [d.strftime("%Y-%m-%d") for d in idx]

    fixed_pcs_r = model.fixed_pcs.loc[idx]
    emp_pcs_r = model.empirical_pcs.loc[idx]
    sub_r = model.subindices.loc[idx]
    hl_r = model.headline.loc[idx]
    mom_r = model.momentum.loc[idx]
    corr_r = model.cross_asset_corr_1m.loc[idx]
    comp_z_r = model.components_z.loc[idx]
    comp_raw_r = dataset.components_raw.loc[idx]

    as_of_date = dates[-1] if dates else None
    now_utc = datetime.now(timezone.utc)
    now_hkt = now_utc.astimezone(ZoneInfo(DEFAULT_TIMEZONE))

    def _delta(s: pd.Series, lag: int) -> Optional[float]:
        clean = s.dropna()
        if len(clean) <= lag:
            return None
        return _clean_float(float(clean.iloc[-1] - clean.iloc[-(lag + 1)]), 4)

    # Headline summary
    hl_val = _clean_float(hl_r.dropna().iloc[-1], 4) if not hl_r.dropna().empty else None
    hl_stats_5y = _window_stats(hl_r)
    hl_all = hl_r.dropna().to_numpy(dtype=float)
    hl_pct_all = _clean_float(100.0 * float(np.mean(hl_all <= hl_val)), 1) if (hl_val is not None and len(hl_all)) else None
    reg_label, reg_tone = _classify_headline_regime(hl_val)

    mom_val = _clean_float(mom_r.dropna().iloc[-1], 4) if not mom_r.dropna().empty else None
    corr_val = _clean_float(corr_r.dropna().iloc[-1], 4) if not corr_r.dropna().empty else None

    headline_latest = {
        "value": hl_val,
        "prev_1d": _clean_float(hl_r.dropna().iloc[-2], 4) if len(hl_r.dropna()) >= 2 else None,
        "dod_delta": _delta(hl_r, 1),
        "wow_delta": _delta(hl_r, 5),
        "mom_delta": _delta(hl_r, 21),
        "momentum": mom_val,
        "momentum_wow": _delta(mom_r, 5),
        "regime_label": reg_label,
        "regime_tone": reg_tone,
        "percentile_5y": hl_stats_5y["percentile"],
        "zscore_5y": hl_stats_5y["zscore"],
        "percentile_all": hl_pct_all,
    }

    # PCs summary
    emp_r2_list = model.empirical_pca_info.get("r2_pct", [None, None, None, None])
    pcs_latest: List[Dict[str, Any]] = []
    for k, meta in enumerate(PC_META):
        pc_id = str(meta["id"])
        fx_s = fixed_pcs_r[pc_id]
        em_s = emp_pcs_r[pc_id]
        fx_w = _window_stats(fx_s)
        em_w = _window_stats(em_s)
        val_fx = fx_w["last"]
        interp = str(meta["positive_desc"]) if (val_fx is not None and val_fx >= 0) else str(meta["negative_desc"])
        pcs_latest.append(
            {
                "id": pc_id,
                "code": meta["code"],
                "name": meta["name"],
                "color": meta["color"],
                "exhibit45_r2_pct": meta["exhibit45_r2_pct"],
                "empirical_r2_pct": emp_r2_list[k] if isinstance(emp_r2_list, list) and k < len(emp_r2_list) else None,
                "value": val_fx,
                "dod_delta": _delta(fx_s, 1),
                "wow_delta": _delta(fx_s, 5),
                "mom_delta": _delta(fx_s, 21),
                "low_5y": fx_w["low"],
                "high_5y": fx_w["high"],
                "first_5y": fx_w["first"],
                "median_5y": fx_w["median"],
                "avg_5y": fx_w["avg"],
                "stddev_5y": fx_w["stddev"],
                "zscore_5y": fx_w["zscore"],
                "percentile_5y": fx_w["percentile"],
                "empirical_value": em_w["last"],
                "empirical_wow_delta": _delta(em_s, 5),
                "empirical_zscore_5y": em_w["zscore"],
                "empirical_percentile_5y": em_w["percentile"],
                "interpretation": interp,
            }
        )

    # Subindices summary
    subindices_latest: List[Dict[str, Any]] = []
    for sub_id in SUBINDEX_COLUMNS:
        sm = SUBINDEX_META[sub_id]
        s_ser = sub_r[sub_id]
        sw = _window_stats(s_ser)
        cnt = sum(1 for c in COMPONENT_SPECS if c.subindex == sub_id)
        subindices_latest.append(
            {
                "id": sub_id,
                "name": sm["label"],
                "short": sm["short"],
                "color": sm["color"],
                "count": cnt,
                "value": sw["last"],
                "dod_delta": _delta(s_ser, 1),
                "wow_delta": _delta(s_ser, 5),
                "mom_delta": _delta(s_ser, 21),
                "zscore_5y": sw["zscore"],
                "percentile_5y": sw["percentile"],
            }
        )

    macro_regime = _summarize_macro_regime(hl_val, pcs_latest, corr_val)
    macro_regime["cross_asset_corr_wow"] = _delta(corr_r, 5)

    # Component table (27 rows)
    components_out: List[Dict[str, Any]] = []
    for spec in COMPONENT_SPECS:
        k = spec.key
        cz = comp_z_r[k]
        cr = comp_raw_r[k]
        cw = _window_stats(cz)
        lz = cw["last"]
        lr = _clean_float(cr.dropna().iloc[-1], 4) if not cr.dropna().empty else None
        fx_l = [float(model.fixed_loadings.loc[k, pc_c]) for pc_c in PC_COLUMNS]
        em_l = [float(model.empirical_loadings.loc[k, pc_c]) for pc_c in PC_COLUMNS]
        contribs = [_clean_float(v * lz, 4) if lz is not None else None for v in fx_l]
        cmeta = dataset.component_meta.get(k, {})
        components_out.append(
            {
                "key": k,
                "name": spec.name,
                "subindex": spec.subindex,
                "asset_class": spec.asset_class,
                "sign": spec.sign,
                "proxy_type": cmeta.get("proxy_type", spec.proxy_type),
                "source": cmeta.get("source", spec.source_desc),
                "ticker_desc": cmeta.get("ticker_desc", spec.ticker_desc),
                "first_date": cmeta.get("first_date"),
                "latest_date": cmeta.get("latest_date"),
                "coverage_pct": cmeta.get("coverage_pct"),
                "missing_days": cmeta.get("missing_days"),
                "latest_raw": lr,
                "latest_z": lz,
                "dod_delta": _delta(cz, 1),
                "wow_delta": _delta(cz, 5),
                "mom_delta": _delta(cz, 21),
                "percentile_5y": cw["percentile"],
                "fixed_loadings": [_clean_float(v, 4) for v in fx_l],
                "empirical_loadings": [_clean_float(v, 4) for v in em_l],
                "pc_contributions": contribs,
            }
        )

    # Top 6 weekly movers
    movers_sorted = sorted(
        [c for c in components_out if c["wow_delta"] is not None],
        key=lambda c: abs(float(c["wow_delta"])),
        reverse=True,
    )
    top_movers = [
        {
            "key": c["key"],
            "name": c["name"],
            "subindex": c["asset_class"],
            "zscore": c["latest_z"],
            "wow_delta": c["wow_delta"],
            "mom_delta": c["mom_delta"],
        }
        for c in movers_sorted[:6]
    ]

    # Calibration, cross-asset regression, contrarian S&P 500 study
    calibration = compute_calibration_audit(dataset, model)
    cross_asset = compute_cross_asset_regressions(dataset, model)
    contrarian = compute_contrarian_study(dataset, model)
    alert_history = _load_alert_history(alert_history_path)

    # Filter macro events to reporting span
    macro_events = [
        ev for ev in MACRO_EVENTS if dates and dates[0] <= ev["date"] <= dates[-1]
    ]

    payload: Dict[str, Any] = {
        "meta": {
            "project": "Project Christian Risk Appetite Indicator",
            "methodology": "Goldman Sachs Global Strategy Paper No. 33 (Disentangling Risk Appetite, Apr 2019)",
            "as_of_date": as_of_date,
            "report_start": dates[0] if dates else None,
            "report_end": dates[-1] if dates else None,
            "generated_at_utc": now_utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "generated_at_hkt": now_hkt.strftime("%Y-%m-%d %H:%M:%S %Z"),
            "n_days": len(dates),
            "n_components": len(COMPONENT_SPECS),
            "dashboard_url": DEFAULT_DASHBOARD_URL,
            "data_sources": dataset.source_meta,
            "empirical_pca_info": model.empirical_pca_info,
        },
        "dates": dates,
        "series": {
            "fixed_pcs": {pc_id: _series_to_list(fixed_pcs_r[pc_id], 4) for pc_id in PC_COLUMNS},
            "empirical_pcs": {pc_id: _series_to_list(emp_pcs_r[pc_id], 4) for pc_id in PC_COLUMNS},
            "headline": {
                "rai_headline": _series_to_list(hl_r, 4),
                "rai_momentum": _series_to_list(mom_r, 4),
                "cross_asset_corr_1m": _series_to_list(corr_r, 4),
            },
            "subindices": {sub_id: _series_to_list(sub_r[sub_id], 4) for sub_id in SUBINDEX_COLUMNS},
        },
        "latest": {
            "as_of_date": as_of_date,
            "headline": headline_latest,
            "macro_regime": macro_regime,
            "pcs": pcs_latest,
            "subindices": subindices_latest,
            "top_movers": top_movers,
        },
        "components": components_out,
        "macro_events": macro_events,
        "cross_asset": cross_asset,
        "contrarian_study": contrarian,
        "calibration": calibration,
        "alert_history": alert_history,
    }

    clean_payload = _sanitize_json(payload)
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    payload_path.write_text(
        json.dumps(clean_payload, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )

    # Save daily canonical CSV (11 fixed metrics + 4 empirical PCs + 1M cross-asset corr)
    csv_df = pd.concat(
        [
            model.canonical_fixed.loc[idx],
            emp_pcs_r.add_suffix("_emp"),
            corr_r.rename("cross_asset_corr_1m"),
        ],
        axis=1,
    )
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_df.round(5).to_csv(csv_path, index_label="date")

    return clean_payload
