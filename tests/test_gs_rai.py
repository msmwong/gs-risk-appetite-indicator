"""Comprehensive unit, zero-look-ahead causality, calibration, alert, and email tests for GS RAI."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd
import pytest

from gs_rai.alerts import (
    detect_rai_triggers,
    dispatch_email,
    render_alert_email,
    render_weekly_email,
)
from gs_rai.analytics import (
    build_and_save_payload,
    load_rai_sample_reference,
)
from gs_rai.config import (
    CANONICAL_METRICS,
    COMPONENT_KEYS,
    COMPONENT_SPECS,
    DASHBOARD_PAYLOAD_PATH,
    MARQUEE_5Y_BENCHMARK_PATH,
    RAI_SAMPLE_XLS_PATH,
    TEMPLATES_DIR,
    get_exhibit45_loadings_matrix,
)
from gs_rai.data_loader import RAIDataset, load_all_rai_data, load_gs_quant_rai
from gs_rai.models import PC_COLUMNS, SUBINDEX_COLUMNS, compute_gs_rai


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def cached_dataset() -> RAIDataset:
    return load_all_rai_data(refresh=False)


@pytest.fixture(scope="module")
def cached_model(cached_dataset: RAIDataset):
    return compute_gs_rai(cached_dataset)


@pytest.fixture(scope="module")
def cached_payload(cached_dataset: RAIDataset, cached_model, tmp_path_factory) -> Dict[str, Any]:
    tmp_dir = tmp_path_factory.mktemp("payload")
    return build_and_save_payload(
        cached_dataset,
        cached_model,
        payload_path=tmp_dir / "dashboard_payload.json",
        csv_path=tmp_dir / "gs_rai_daily.csv",
        alert_history_path=tmp_dir / "alert_history.json",
    )


def _synthetic_dataset(n_days: int = 600, seed: int = 42) -> RAIDataset:
    rng = np.random.default_rng(seed)
    cal = pd.bdate_range("2020-01-02", periods=n_days)
    common = np.cumsum(rng.normal(0.0, 0.05, size=n_days))
    data = {}
    for i, spec in enumerate(COMPONENT_SPECS):
        noise = np.cumsum(rng.normal(0.0, 0.08, size=n_days))
        data[spec.key] = spec.sign * (0.6 * common) + noise + (10.0 + i)
    raw_df = pd.DataFrame(data, index=cal)
    spx = pd.Series(3000.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, size=n_days))), index=cal)
    cross_df = pd.DataFrame({"^GSPC": spx, "SPY": spx / 10.0, "GLD": spx / 15.0, "IEF": spx / 30.0}, index=cal)
    return RAIDataset(
        calendar=cal,
        components_raw=raw_df,
        cross_asset_prices=cross_df,
        fred_validation_oas=pd.DataFrame(index=cal),
        component_meta={},
        source_meta={"synthetic": True},
    )


# ---------------------------------------------------------------------------
# 1. Specification & Exhibit 45 Eigenvector Integrity
# ---------------------------------------------------------------------------
def test_exhibit45_component_counts_and_unit_norms() -> None:
    assert len(COMPONENT_SPECS) == 27
    assert len(set(COMPONENT_KEYS)) == 27

    counts = {sub: sum(1 for c in COMPONENT_SPECS if c.subindex == sub) for sub in SUBINDEX_COLUMNS}
    assert counts == {
        "rai_credit": 7,
        "rai_equities": 6,
        "rai_volatility": 5,
        "rai_bonds": 4,
        "rai_fx_gold": 5,
    }

    mat_unit = get_exhibit45_loadings_matrix(normalize=True)
    assert mat_unit.shape == (27, 4)
    norms = np.linalg.norm(mat_unit, axis=0)
    np.testing.assert_allclose(norms, np.ones(4), atol=1e-12)

    # Verify all signs are strictly +1 or -1
    for spec in COMPONENT_SPECS:
        assert spec.sign in (-1, 1)


def test_gs_quant_adapter_returns_none_without_credentials(monkeypatch) -> None:
    monkeypatch.delenv("GS_CLIENT_ID", raising=False)
    monkeypatch.delenv("GS_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GS_MARQUEE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GS_MARQUEE_CLIENT_SECRET", raising=False)
    assert load_gs_quant_rai() is None


# ---------------------------------------------------------------------------
# 2. Strict Zero-Look-Ahead Causality (End-Truncation Invariance <= 1e-12)
# ---------------------------------------------------------------------------
def test_strict_causality_end_truncation_synthetic() -> None:
    ds_full = _synthetic_dataset(n_days=650, seed=7)
    m_full = compute_gs_rai(ds_full)

    cutoff = ds_full.calendar[450]
    ds_trunc = RAIDataset(
        calendar=ds_full.calendar[ds_full.calendar <= cutoff],
        components_raw=ds_full.components_raw.loc[:cutoff].copy(),
        cross_asset_prices=ds_full.cross_asset_prices.loc[:cutoff].copy(),
        fred_validation_oas=ds_full.fred_validation_oas.loc[:cutoff].copy(),
        component_meta={},
        source_meta={},
    )
    m_trunc = compute_gs_rai(ds_trunc)

    # Every causal output at t <= cutoff must match full-sample run to machine precision (1e-12)
    np.testing.assert_allclose(
        m_full.components_z.loc[:cutoff].to_numpy(),
        m_trunc.components_z.to_numpy(),
        atol=1e-12,
        equal_nan=True,
    )
    np.testing.assert_allclose(
        m_full.canonical_fixed.loc[:cutoff].to_numpy(),
        m_trunc.canonical_fixed.to_numpy(),
        atol=1e-12,
        equal_nan=True,
    )
    np.testing.assert_allclose(
        m_full.cross_asset_corr_1m.loc[:cutoff].to_numpy(),
        m_trunc.cross_asset_corr_1m.to_numpy(),
        atol=1e-12,
        equal_nan=True,
    )


def test_strict_causality_end_truncation_live_data(cached_dataset: RAIDataset, cached_model) -> None:
    cutoff = pd.Timestamp("2023-06-30")
    ds_trunc = RAIDataset(
        calendar=cached_dataset.calendar[cached_dataset.calendar <= cutoff],
        components_raw=cached_dataset.components_raw.loc[:cutoff].copy(),
        cross_asset_prices=cached_dataset.cross_asset_prices.loc[:cutoff].copy(),
        fred_validation_oas=cached_dataset.fred_validation_oas.loc[:cutoff].copy(),
        component_meta=cached_dataset.component_meta,
        source_meta=cached_dataset.source_meta,
    )
    m_trunc = compute_gs_rai(ds_trunc)

    np.testing.assert_allclose(
        cached_model.components_z.loc[:cutoff].to_numpy(),
        m_trunc.components_z.to_numpy(),
        atol=1e-12,
        equal_nan=True,
    )
    np.testing.assert_allclose(
        cached_model.canonical_fixed.loc[:cutoff].to_numpy(),
        m_trunc.canonical_fixed.to_numpy(),
        atol=1e-12,
        equal_nan=True,
    )
    np.testing.assert_allclose(
        cached_model.cross_asset_corr_1m.loc[:cutoff].to_numpy(),
        m_trunc.cross_asset_corr_1m.to_numpy(),
        atol=1e-12,
        equal_nan=True,
    )


# ---------------------------------------------------------------------------
# 3. RAI_SAMPLE.xls Schema Parity & Calibration Fidelity
# ---------------------------------------------------------------------------
def test_rai_sample_schema_and_calibration(cached_model, cached_payload: Dict[str, Any]) -> None:
    ref = load_rai_sample_reference(RAI_SAMPLE_XLS_PATH)
    assert ref is not None
    assert set(ref.columns) == set(CANONICAL_METRICS)
    assert set(cached_model.canonical_fixed.columns) == set(CANONICAL_METRICS)

    sample = cached_payload["calibration"]["rai_sample"]
    assert sample["n_metrics"] == 11
    assert sample["headline_corr"] is not None and sample["headline_corr"] >= 0.90
    assert sample["headline_mae"] is not None and sample["headline_mae"] <= 0.15

    by_metric = {m["metric"]: m for m in sample["metrics"]}
    assert by_metric["rai_global_growth_pc1"]["corr"] >= 0.95
    assert by_metric["rai_momentum"]["corr"] >= 0.90
    assert by_metric["rai_credit"]["corr"] >= 0.80
    assert by_metric["rai_volatility"]["corr"] >= 0.90


def test_marquee_5y_benchmark_sanity(cached_payload: Dict[str, Any]) -> None:
    assert MARQUEE_5Y_BENCHMARK_PATH.exists()
    m5 = cached_payload["calibration"]["marquee_5y"]["series"]
    assert len(m5) == 4

    by_id = {item["id"]: item for item in m5}
    for pc_id in PC_COLUMNS:
        gs = by_id[pc_id]["gs"]
        fx = by_id[pc_id]["fixed"]
        # Same sign for 5Y z-score at 2026-12-10
        assert np.sign(fx["zscore"]) == np.sign(gs["zscore"])
        # Scale (StdDev) close to GS Marquee
        assert abs(fx["stddev"] - gs["stddev"]) <= 0.60


# ---------------------------------------------------------------------------
# 4. Dashboard Payload Schema & NaN/Inf Hygiene
# ---------------------------------------------------------------------------
def _assert_no_nan_or_inf(obj: Any) -> None:
    if isinstance(obj, float):
        assert not math.isnan(obj) and not math.isinf(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _assert_no_nan_or_inf(v)
    elif isinstance(obj, list):
        for v in obj:
            _assert_no_nan_or_inf(v)


def test_dashboard_payload_schema_and_clean_json(cached_payload: Dict[str, Any]) -> None:
    expected_top_keys = {
        "meta",
        "dates",
        "series",
        "latest",
        "components",
        "macro_events",
        "cross_asset",
        "contrarian_study",
        "calibration",
        "alert_history",
    }
    assert expected_top_keys.issubset(set(cached_payload.keys()))
    _assert_no_nan_or_inf(cached_payload)

    n = len(cached_payload["dates"])
    assert n > 3500
    assert len(cached_payload["components"]) == 27
    assert len(cached_payload["latest"]["pcs"]) == 4
    assert len(cached_payload["latest"]["subindices"]) == 5
    assert len(cached_payload["cross_asset"]["assets"]) >= 18
    assert len(cached_payload["contrarian_study"]["above_buckets"]) >= 5
    assert len(cached_payload["contrarian_study"]["below_buckets"]) >= 6

    # Strict JSON roundtrip with allow_nan=False
    dumped = json.dumps(cached_payload, allow_nan=False)
    assert len(dumped) > 50_000


# ---------------------------------------------------------------------------
# 5. Extreme-Regime Trigger Engine, Deduplication & Email Rendering
# ---------------------------------------------------------------------------
def test_alert_triggers_all_rules(cached_payload: Dict[str, Any]) -> None:
    p = copy.deepcopy(cached_payload)
    # Neutral baseline -> 0 triggers
    p["latest"]["headline"]["value"] = 0.10
    p["latest"]["headline"]["momentum"] = 0.20
    p["latest"]["macro_regime"]["cross_asset_corr_1m"] = 0.30
    for pc in p["latest"]["pcs"]:
        pc["zscore_5y"] = 0.40
    assert detect_rai_triggers(p) == []

    # Capitulation + PC1 extreme + Momentum extreme + Corr spike
    p["latest"]["headline"]["value"] = -2.15
    p["latest"]["headline"]["momentum"] = -1.75
    p["latest"]["macro_regime"]["cross_asset_corr_1m"] = 0.72
    p["latest"]["pcs"][0]["zscore_5y"] = -2.60
    trigs = detect_rai_triggers(p)
    codes = {t["code"] for t in trigs}
    assert {"RAI_CAPITULATION", "PC1_EXTREME", "MOMENTUM_EXTREME", "CORR_SPIKE"}.issubset(codes)
    assert any(t["severity"] == "CRITICAL" for t in trigs)

    # Euphoria threshold
    p["latest"]["headline"]["value"] = 1.15
    trigs_hi = detect_rai_triggers(p)
    assert any(t["code"] == "RAI_EUPHORIA" for t in trigs_hi)


def test_alert_deduplication_and_email_rendering(cached_payload: Dict[str, Any], tmp_path: Path) -> None:
    # Weekly template rendering against Kiva's email_weekly.html
    weekly = render_weekly_email(cached_payload, templates_dir=TEMPLATES_DIR)
    assert weekly.should_send is True
    assert "{{" not in weekly.html and "{%" not in weekly.html
    assert cached_payload["latest"]["as_of_date"] in weekly.html
    assert "Global growth" in weekly.html

    # Alert template rendering against Kiva's email_alert.html
    p = copy.deepcopy(cached_payload)
    p["latest"]["headline"]["value"] = -2.10
    alert = render_alert_email(p, templates_dir=TEMPLATES_DIR)
    assert alert.should_send is True
    assert alert.severity == "CRITICAL"
    assert "{{" not in alert.html and "{%" not in alert.html
    assert "RAI_CAPITULATION" in alert.html

    # Deduplication test: simulate prior SENT record with same fingerprint
    state_path = tmp_path / "rai_state.json"
    hist_path = tmp_path / "alert_history.json"
    prev_path = tmp_path / "preview.html"
    hist_path.write_text(
        json.dumps([{"fingerprint": alert.fingerprint, "status": "SENT"}]),
        encoding="utf-8",
    )

    rec_dup = dispatch_email(
        alert,
        p,
        mode="smtp",
        force=False,
        state_path=state_path,
        history_path=hist_path,
        preview_path=prev_path,
    )
    assert rec_dup["status"] == "SKIPPED_DUPLICATE"

    # Dry-run always writes preview cleanly
    rec_dry = dispatch_email(
        weekly,
        cached_payload,
        mode="dry-run",
        state_path=state_path,
        history_path=hist_path,
        preview_path=tmp_path / "weekly_preview.html",
    )
    assert rec_dry["status"] == "DRY_RUN_SAVED"
    assert (tmp_path / "weekly_preview.html").exists()


# ---------------------------------------------------------------------------
# 6. GS Marquee Live Calibration Overlay
# ---------------------------------------------------------------------------
def test_marquee_rai_parser_and_live_overlay_schema(cached_payload: Dict[str, Any]) -> None:
    from gs_rai.data_loader import parse_marquee_rai_rows

    sample_rows = [
        {"date": "1991-01-01", "metricName": "rai_bonds", "metricValue": -0.8363},
        {"date": "1991-01-01", "metricName": "rai_credit", "metricValue": -2146826246.0},
        {"date": "1991-01-02", "metricName": "rai_bonds", "metricValue": -0.8100},
        {"date": "1991-01-02", "metricName": "rai_credit", "metricValue": -0.4500},
    ]
    piv = parse_marquee_rai_rows(sample_rows)
    assert list(piv.index.strftime("%Y-%m-%d")) == ["1991-01-01", "1991-01-02"]
    assert np.isnan(piv.loc[pd.Timestamp("1991-01-01"), "rai_credit"])
    assert abs(piv.loc[pd.Timestamp("1991-01-02"), "rai_credit"] - (-0.45)) < 1e-9

    ml = cached_payload["calibration"]["marquee_live"]
    assert isinstance(ml, dict)
    assert "available" in ml
    if ml["available"]:
        assert ml["n_metrics"] == 11
        assert ml["headline_corr_full"] is not None and ml["headline_corr_full"] > 0.90
        assert len(ml["series"]["rai_headline"]) == len(cached_payload["dates"])

