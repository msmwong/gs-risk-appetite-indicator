"""Configuration, component specifications, Exhibit 45 PCA loadings, and paths for GS RAI."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
PACKAGE_DIR = Path(__file__).resolve().parent
SRC_DIR = PACKAGE_DIR.parent
PROJECT_ROOT = SRC_DIR.parent

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
REFERENCE_DIR = DATA_DIR / "reference"
STATE_DIR = DATA_DIR / "state"
DIST_DIR = PROJECT_ROOT / "dist"
TEMPLATES_DIR = PACKAGE_DIR / "templates"

RAI_SAMPLE_XLS_PATH = REFERENCE_DIR / "RAI_SAMPLE.xls"
MARQUEE_5Y_BENCHMARK_PATH = REFERENCE_DIR / "marquee_5y_benchmark.json"
MARQUEE_LIVE_CACHE_PATH = RAW_DIR / "marquee_rai_live.csv"
MARQUEE_AUTH_URL = "https://idfs.gs.com/as/token.oauth2"
MARQUEE_RAI_QUERY_URL = "https://api.gs.com/v1/data/RAI/query"

DASHBOARD_PAYLOAD_PATH = PROCESSED_DIR / "dashboard_payload.json"
DAILY_CSV_PATH = PROCESSED_DIR / "gs_rai_daily.csv"
DASHBOARD_HTML_PATH = DIST_DIR / "gs_rai_dashboard.html"
DASHBOARD_INDEX_PATH = DIST_DIR / "index.html"

RAI_STATE_PATH = STATE_DIR / "rai_state.json"
ALERT_HISTORY_PATH = STATE_DIR / "alert_history.json"
WEEKLY_PREVIEW_PATH = PROCESSED_DIR / "latest_weekly_preview.html"
ALERT_PREVIEW_PATH = PROCESSED_DIR / "latest_alert_preview.html"

# ---------------------------------------------------------------------------
# Operational settings
# ---------------------------------------------------------------------------
DATA_FETCH_START = "2009-01-01"
REPORT_START_DATE = "2010-01-01"
DEFAULT_TIMEZONE = "Asia/Hong_Kong"
DEFAULT_RECIPIENT_EMAIL = "msmwong@gmail.com"
DEFAULT_DASHBOARD_URL = "https://msmwong.github.io/gs-risk-appetite-indicator/"

# Rolling model parameters (strictly causal)
ROLLING_Z_WINDOW = 252
ROLLING_Z_MIN_PERIODS = 126
MOMENTUM_CHANGE_DAYS = 63
MOMENTUM_Z_WINDOW = 252
MAX_FFILL_DAYS = 5
CROSS_ASSET_CORR_WINDOW_DAYS = 21
MONTHLY_PUBLICATION_LAG_DAYS = 35

# Alert thresholds
ALERT_HEADLINE_HIGH = 1.00
ALERT_HEADLINE_LOW_WARN = -1.50
ALERT_HEADLINE_LOW_CRIT = -2.00
ALERT_PC_ZSCORE_5Y = 2.00
ALERT_MOMENTUM_ABS = 1.50
ALERT_CORR_1M_HIGH = 0.65

# ---------------------------------------------------------------------------
# Canonical GS Marquee 11 metric names
# ---------------------------------------------------------------------------
CANONICAL_METRICS: Tuple[str, ...] = (
    "rai_headline",
    "rai_momentum",
    "rai_equities",
    "rai_volatility",
    "rai_credit",
    "rai_bonds",
    "rai_fx_gold",
    "rai_global_growth_pc1",
    "rai_monetary_policy_pc2",
    "rai_dollar_pc3",
    "rai_euro_area_risk_pc4",
)

SUBINDEX_META: Dict[str, Dict[str, str]] = {
    "rai_credit": {"label": "Credit", "short": "Credit", "color": "#0E3B66"},
    "rai_equities": {"label": "Equity", "short": "Equity", "color": "#1E6B52"},
    "rai_volatility": {"label": "Equity volatility", "short": "Volatility", "color": "#B91C1C"},
    "rai_bonds": {"label": "Bonds", "short": "Bonds", "color": "#8ABAE0"},
    "rai_fx_gold": {"label": "FX & Gold", "short": "FX & Gold", "color": "#EF7D22"},
}

PC_META: List[Dict[str, object]] = [
    {
        "id": "rai_global_growth_pc1",
        "code": "PC1",
        "name": "Global growth",
        "color": "#0E3B66",
        "exhibit45_r2_pct": 40.0,
        "positive_desc": "Pro-cyclical global growth optimism (equities & yields higher, spreads & vol tighter)",
        "negative_desc": "Global growth scare / risk-off repricing (credit wider, vol higher, cyclicals lagging)",
    },
    {
        "id": "rai_monetary_policy_pc2",
        "code": "PC2",
        "name": "Monetary policy",
        "color": "#8ABAE0",
        "exhibit45_r2_pct": 15.0,
        "positive_desc": "Dovish monetary policy impulse (bond yields lower while credit & vol remain supported)",
        "negative_desc": "Hawkish / rate-shock tightening impulse (bond yields rising faster than credit/vol comfort)",
    },
    {
        "id": "rai_dollar_pc3",
        "code": "PC3",
        "name": "Dollar",
        "color": "#EF7D22",
        "exhibit45_r2_pct": 10.0,
        "positive_desc": "Weaker US Dollar impulse (EM equities, EUR/USD, and gold bid vs broad USD)",
        "negative_desc": "Stronger US Dollar tightening impulse (broad USD strength pressuring EM, EUR, and gold)",
    },
    {
        "id": "rai_euro_area_risk_pc4",
        "code": "PC4",
        "name": "Euro area risk",
        "color": "#8C96A5",
        "exhibit45_r2_pct": 7.0,
        "positive_desc": "Benign Euro area sovereign risk (Italy BTP & Spain Bonos spreads tightening vs Bunds)",
        "negative_desc": "Elevated Euro area sovereign stress (peripheral spreads widening vs German Bunds)",
    },
]

# ---------------------------------------------------------------------------
# 27 Components (GS Global Strategy Paper No. 33, Exhibit 45, p. 25)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ComponentSpec:
    """Specification for one of the 27 GS Paper No. 33 RAI components."""

    key: str
    name: str
    subindex: str              # canonical subindex key (rai_credit, etc.)
    asset_class: str           # Credit, Equity, Equity volatility, Bonds, FX & Gold
    sign: int                  # +1 if higher raw value = risk-on, -1 if lower raw value = risk-on
    raw_loadings: Tuple[float, float, float, float]  # Exhibit 45 (PC1, PC2, PC3, PC4)
    proxy_type: str            # "Exact" | "ETF Proxy" | "Constructed Proxy"
    source_desc: str           # Human-readable data provenance
    ticker_desc: str           # Exact formula / ticker summary


COMPONENT_SPECS: Tuple[ComponentSpec, ...] = (
    # --- Credit (7) ---
    ComponentSpec(
        key="eur_hy_ig",
        name="EUR HY vs. IG",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.26, 0.11, 0.05, 0.08),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance clean-price (ex-carry) iShares EUR HY vs EUR IG Corp ETFs",
        ticker_desc="-ln(Close(IHYG.L) / Close(IEAC.L))",
    ),
    ComponentSpec(
        key="us_hy_ig",
        name="US HY vs. IG",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.28, 0.03, -0.03, -0.03),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance clean-price (ex-carry) duration-hedged iShares HYG vs IEI",
        ticker_desc="-ln(Close(HYG) / Close(IEI)) [validated vs FRED BAMLH0A0HYM2-BAMLC0A0CM]",
    ),
    ComponentSpec(
        key="eur_ig",
        name="EUR IG",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.23, 0.23, -0.17, 0.14),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance clean-price (ex-carry) iShares EUR IG Corp vs EUR Govt blend",
        ticker_desc="-ln(Close(IEAC.L) / (Close(IBTS.L)^0.5 * Close(IBGM.L)^0.5))",
    ),
    ComponentSpec(
        key="us_ig",
        name="US IG",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.24, 0.21, -0.12, 0.05),
        proxy_type="Constructed Proxy",
        source_desc="FRED daily Moody's Baa Corporate Yield minus US 30Y Treasury (maturity-matched)",
        ticker_desc="DBAA - DGS30 [validated vs FRED BAMLC0A0CM]",
    ),
    ComponentSpec(
        key="spain_sov",
        name="Spain sov. spread",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.15, 0.09, -0.15, 0.44),
        proxy_type="Constructed Proxy",
        source_desc="ECB daily Euro Area All-vs-AAA 10Y spread + causal OECD Spain-DE anchor",
        ticker_desc="0.65*(ECB_ALL_10Y - ECB_AAA_10Y) + 0.35*OECD(ES-DE 10Y, +35d lag)",
    ),
    ComponentSpec(
        key="italy_sov",
        name="Italy sov. spread",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.14, 0.14, -0.13, 0.54),
        proxy_type="Constructed Proxy",
        source_desc="ECB daily Euro Area All-vs-AAA 10Y spread + causal OECD Italy-DE anchor",
        ticker_desc="0.65*(ECB_ALL_10Y - ECB_AAA_10Y) + 0.35*OECD(IT-DE 10Y, +35d lag)",
    ),
    ComponentSpec(
        key="em_usd_credit",
        name="EM USD credit",
        subindex="rai_credit",
        asset_class="Credit",
        sign=-1,
        raw_loadings=(0.26, 0.18, 0.02, -0.10),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance clean-price (ex-carry) duration-hedged iShares EMB vs IEF",
        ticker_desc="-ln(Close(EMB) / Close(IEF)) [validated vs FRED BAMLEMCBPIOAS]",
    ),
    # --- Equity (6) ---
    ComponentSpec(
        key="em_vs_dm",
        name="EM vs. DM equity",
        subindex="rai_equities",
        asset_class="Equity",
        sign=+1,
        raw_loadings=(0.15, 0.14, 0.37, -0.09),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance (iShares MSCI EM vs Developed composite SPY/EFA)",
        ticker_desc="ln(EEM / (SPY^0.65 * EFA^0.35))",
    ),
    ComponentSpec(
        key="cyc_vs_def",
        name="Cyclicals vs. Defensives",
        subindex="rai_equities",
        asset_class="Equity",
        sign=+1,
        raw_loadings=(0.23, -0.06, 0.18, -0.31),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance (SPDR US Cyclicals vs Defensives equal-weighted baskets)",
        ticker_desc="ln((XLY*XLI*XLB*XLK)^0.25 / (XLP*XLU*XLV)^(1/3))",
    ),
    ComponentSpec(
        key="small_vs_large",
        name="Small vs. Large",
        subindex="rai_equities",
        asset_class="Equity",
        sign=+1,
        raw_loadings=(0.17, 0.02, -0.04, -0.16),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance (Russell 2000 vs S&P 500)",
        ticker_desc="ln(IWM / SPY)",
    ),
    ComponentSpec(
        key="fin_vs_staples",
        name="Financials vs. Staples",
        subindex="rai_equities",
        asset_class="Equity",
        sign=+1,
        raw_loadings=(0.25, -0.03, -0.13, -0.14),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance (SPDR Financials vs Consumer Staples)",
        ticker_desc="ln(XLF / XLP)",
    ),
    ComponentSpec(
        key="spx_vs_lowvol",
        name="S&P 500 vs. low vol stocks",
        subindex="rai_equities",
        asset_class="Equity",
        sign=+1,
        raw_loadings=(0.21, -0.12, 0.00, -0.15),
        proxy_type="ETF Proxy",
        source_desc="Yahoo Finance (S&P 500 vs Invesco S&P 500 Low Volatility ETF)",
        ticker_desc="ln(SPY / SPLV)",
    ),
    ComponentSpec(
        key="msci_world_erp",
        name="MSCI World ERP",
        subindex="rai_equities",
        asset_class="Equity",
        sign=-1,
        raw_loadings=(0.26, -0.27, -0.05, -0.04),
        proxy_type="Constructed Proxy",
        source_desc="Causal DM Earnings-Yield proxy minus G2 10Y sovereign yield",
        ticker_desc="5.5 * (DM_756d_MA / DM_price) - 0.5*(DGS10 + DE_10Y)",
    ),
    # --- Equity volatility (5) ---
    ComponentSpec(
        key="vix",
        name="VIX",
        subindex="rai_volatility",
        asset_class="Equity volatility",
        sign=-1,
        raw_loadings=(0.20, 0.23, -0.17, -0.21),
        proxy_type="Exact",
        source_desc="CBOE official daily VIX CSV (fallback Yahoo ^VIX)",
        ticker_desc="CBOE VIX Close",
    ),
    ComponentSpec(
        key="vstoxx",
        name="VSTOXX",
        subindex="rai_volatility",
        asset_class="Equity volatility",
        sign=-1,
        raw_loadings=(0.20, 0.21, -0.17, -0.17),
        proxy_type="Exact",
        source_desc="STOXX official daily V2TX historical feed",
        ticker_desc="STOXX V2TX (h_v2tx.txt)",
    ),
    ComponentSpec(
        key="spx_skew",
        name="S&P 500 skew index",
        subindex="rai_volatility",
        asset_class="Equity volatility",
        sign=-1,
        raw_loadings=(-0.07, 0.00, 0.15, 0.00),
        proxy_type="Exact",
        source_desc="CBOE official daily SKEW CSV (fallback Yahoo ^SKEW)",
        ticker_desc="CBOE SKEW Index",
    ),
    ComponentSpec(
        key="spx_put_call",
        name="S&P 500 put/call ratio (5D avg)",
        subindex="rai_volatility",
        asset_class="Equity volatility",
        sign=-1,
        raw_loadings=(0.16, 0.13, -0.11, -0.22),
        proxy_type="Constructed Proxy",
        source_desc="CBOE official daily VIX / VIX3M near-term panic ratio (5D MA)",
        ticker_desc="5D MA of (CBOE VIX / CBOE VIX3M)",
    ),
    ComponentSpec(
        key="eur_put_call",
        name="Europe put/call ratio (5D avg)",
        subindex="rai_volatility",
        asset_class="Equity volatility",
        sign=-1,
        raw_loadings=(0.03, 0.07, -0.12, -0.08),
        proxy_type="Constructed Proxy",
        source_desc="STOXX VSTOXX minus 20D EURO STOXX 50 realized vol hedging premium (5D MA)",
        ticker_desc="5D MA of (VSTOXX - 20D Realized Vol of ^STOXX50E)",
    ),
    # --- Bonds (4) ---
    ComponentSpec(
        key="us_30y",
        name="US 30-yr bonds (yield)",
        subindex="rai_bonds",
        asset_class="Bonds",
        sign=+1,
        raw_loadings=(0.20, -0.37, -0.04, 0.02),
        proxy_type="Exact",
        source_desc="FRED daily US 30-Year Constant Maturity Treasury Yield",
        ticker_desc="FRED DGS30 [fallback: Yahoo ^TYX]",
    ),
    ComponentSpec(
        key="de_30y",
        name="German 30-yr bond (yield)",
        subindex="rai_bonds",
        asset_class="Bonds",
        sign=+1,
        raw_loadings=(0.16, -0.37, 0.12, 0.15),
        proxy_type="Exact",
        source_desc="Deutsche Bundesbank daily 30-Year German Bund Yield",
        ticker_desc="Bundesbank BBSIS R30XX [fallback: ECB AAA 30Y]",
    ),
    ComponentSpec(
        key="us_10y",
        name="US 10-yr bond (yield)",
        subindex="rai_bonds",
        asset_class="Bonds",
        sign=+1,
        raw_loadings=(0.22, -0.34, -0.09, -0.02),
        proxy_type="Exact",
        source_desc="FRED daily US 10-Year Constant Maturity Treasury Yield",
        ticker_desc="FRED DGS10 [fallback: Yahoo ^TNX]",
    ),
    ComponentSpec(
        key="de_10y",
        name="German 10-yr bond (yield)",
        subindex="rai_bonds",
        asset_class="Bonds",
        sign=+1,
        raw_loadings=(0.19, -0.39, 0.10, 0.08),
        proxy_type="Exact",
        source_desc="Deutsche Bundesbank daily 10-Year German Bund Yield",
        ticker_desc="Bundesbank BBSIS R10XX [fallback: ECB AAA 10Y]",
    ),
    # --- FX & Gold (5) ---
    ComponentSpec(
        key="jpy_aud",
        name="JPY/AUD",
        subindex="rai_fx_gold",
        asset_class="FX & Gold",
        sign=+1,
        raw_loadings=(0.20, 0.13, 0.07, 0.17),
        proxy_type="Exact",
        source_desc="Yahoo Finance daily AUD/JPY spot FX (oriented risk-on)",
        ticker_desc="AUDJPY=X",
    ),
    ComponentSpec(
        key="chf_gbp",
        name="CHF/GBP",
        subindex="rai_fx_gold",
        asset_class="FX & Gold",
        sign=+1,
        raw_loadings=(0.11, -0.10, -0.14, 0.11),
        proxy_type="Exact",
        source_desc="Yahoo Finance daily GBP/CHF spot FX (oriented risk-on)",
        ticker_desc="GBPCHF=X",
    ),
    ComponentSpec(
        key="eur_usd",
        name="EUR/USD",
        subindex="rai_fx_gold",
        asset_class="FX & Gold",
        sign=-1,
        raw_loadings=(-0.13, -0.05, -0.37, -0.30),
        proxy_type="Exact",
        source_desc="Yahoo Finance daily EUR/USD spot FX (oriented -EUR/USD per Ex. 45)",
        ticker_desc="EURUSD=X",
    ),
    ComponentSpec(
        key="gold",
        name="Gold",
        subindex="rai_fx_gold",
        asset_class="FX & Gold",
        sign=-1,
        raw_loadings=(-0.07, -0.15, -0.47, 0.09),
        proxy_type="Exact",
        source_desc="Yahoo Finance daily COMEX Gold Front-Month Futures (fallback GLD)",
        ticker_desc="GC=F [fallback: GLD]",
    ),
    ComponentSpec(
        key="usd_twi",
        name="USD TWI",
        subindex="rai_fx_gold",
        asset_class="FX & Gold",
        sign=-1,
        raw_loadings=(0.16, 0.11, 0.44, 0.08),
        proxy_type="Exact",
        source_desc="FRED Broad Trade-Weighted USD Index (tail-extended with Yahoo DXY)",
        ticker_desc="FRED DTWEXBGS + DX-Y.NYB tail link",
    ),
)

COMPONENT_BY_KEY: Dict[str, ComponentSpec] = {c.key: c for c in COMPONENT_SPECS}
COMPONENT_KEYS: Tuple[str, ...] = tuple(c.key for c in COMPONENT_SPECS)


def get_exhibit45_loadings_matrix(normalize: bool = True) -> np.ndarray:
    """Return (27, 4) Exhibit 45 eigenvector matrix, normalized to exact L2 unit norm per column."""
    mat = np.array([c.raw_loadings for c in COMPONENT_SPECS], dtype=float)
    if normalize:
        norms = np.linalg.norm(mat, axis=0, keepdims=True)
        mat = mat / norms
    return mat


# ---------------------------------------------------------------------------
# Public data endpoints
# ---------------------------------------------------------------------------
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"

FRED_DAILY_SERIES: Tuple[str, ...] = (
    "DGS10",
    "DGS30",
    "DBAA",
    "DAAA",
    "DTWEXBGS",
    "BAMLH0A0HYM2",
    "BAMLC0A0CM",
    "BAMLHE00EHYIOAS",
    "BAMLEMCBPIOAS",
)

FRED_MONTHLY_SERIES: Tuple[str, ...] = (
    "IRLTLT01DEM156N",
    "IRLTLT01ITM156N",
    "IRLTLT01ESM156N",
)

CBOE_URLS: Dict[str, str] = {
    "VIX": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
    "SKEW": "https://cdn.cboe.com/api/global/us_indices/daily_prices/SKEW_History.csv",
    "VIX3M": "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv",
}

STOXX_V2TX_URL = "https://www.stoxx.com/document/Indices/Current/HistoricalData/h_v2tx.txt"

BUNDESBANK_URLS: Dict[str, str] = {
    "DE_10Y": "https://api.statistiken.bundesbank.de/rest/download/BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A?format=csv&lang=en",
    "DE_30Y": "https://api.statistiken.bundesbank.de/rest/download/BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.R30XX.R.A.A._Z._Z.A?format=csv&lang=en",
}

ECB_YC_URLS: Dict[str, str] = {
    "ECB_AAA_10Y": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?format=csvdata&startPeriod=2009-01-01",
    "ECB_AAA_30Y": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_30Y?format=csvdata&startPeriod=2009-01-01",
    "ECB_ALL_10Y": "https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_C.SV_C_YM.SR_10Y?format=csvdata&startPeriod=2009-01-01",
}

# Yahoo Finance universe: component tickers + cross-asset regression universe
YAHOO_COMPONENT_TICKERS: Tuple[str, ...] = (
    "SPY",
    "^GSPC",
    "EEM",
    "EFA",
    "ACWI",
    "XLY",
    "XLI",
    "XLB",
    "XLK",
    "XLF",
    "XLP",
    "XLU",
    "XLV",
    "IWM",
    "SPLV",
    "HYG",
    "LQD",
    "IEF",
    "IEI",
    "EMB",
    "IEAC.L",
    "IHYG.L",
    "IBTS.L",
    "IBGM.L",
    "^VIX",
    "^SKEW",
    "^VIX3M",
    "^STOXX50E",
    "^TNX",
    "^TYX",
    "AUDJPY=X",
    "GBPCHF=X",
    "EURUSD=X",
    "GC=F",
    "GLD",
    "DX-Y.NYB",
    "EWG",
    "EWI",
    "EWP",
)

CROSS_ASSET_SPECS: Tuple[Dict[str, str], ...] = (
    {"ticker": "SPY", "name": "S&P 500 (US Equities)", "group": "Equities"},
    {"ticker": "IWM", "name": "Russell 2000 (US Small Cap)", "group": "Equities"},
    {"ticker": "EFA", "name": "MSCI EAFE (DM ex-US)", "group": "Equities"},
    {"ticker": "EEM", "name": "MSCI Emerging Markets", "group": "Equities"},
    {"ticker": "EWJ", "name": "MSCI Japan", "group": "Equities"},
    {"ticker": "EWG", "name": "MSCI Germany", "group": "Equities"},
    {"ticker": "EWI", "name": "MSCI Italy", "group": "Equities"},
    {"ticker": "EWP", "name": "MSCI Spain", "group": "Equities"},
    {"ticker": "XLF", "name": "US Financials", "group": "Sectors"},
    {"ticker": "XLY", "name": "US Consumer Discretionary", "group": "Sectors"},
    {"ticker": "XLP", "name": "US Consumer Staples", "group": "Sectors"},
    {"ticker": "XLU", "name": "US Utilities", "group": "Sectors"},
    {"ticker": "HYG", "name": "US High Yield Credit", "group": "Credit"},
    {"ticker": "LQD", "name": "US Investment Grade Credit", "group": "Credit"},
    {"ticker": "EMB", "name": "EM USD Sovereign Bonds", "group": "Credit"},
    {"ticker": "IEF", "name": "US 7-10Y Treasuries", "group": "Rates"},
    {"ticker": "TLT", "name": "US 20+Y Treasuries", "group": "Rates"},
    {"ticker": "GLD", "name": "Gold Spot Proxy", "group": "Commodities"},
    {"ticker": "HG=F", "name": "Copper Futures", "group": "Commodities"},
    {"ticker": "CL=F", "name": "WTI Crude Oil", "group": "Commodities"},
    {"ticker": "UUP", "name": "US Dollar Index (DXY ETF)", "group": "FX"},
    {"ticker": "FXE", "name": "Euro (EUR/USD ETF)", "group": "FX"},
    {"ticker": "FXY", "name": "Japanese Yen (JPY/USD ETF)", "group": "FX"},
)

ALL_YAHOO_TICKERS: Tuple[str, ...] = tuple(
    dict.fromkeys(list(YAHOO_COMPONENT_TICKERS) + [a["ticker"] for a in CROSS_ASSET_SPECS])
)

# Macro historical events for chart annotations
MACRO_EVENTS: Tuple[Dict[str, str], ...] = (
    {"date": "2011-08-08", "label": "US Downgrade & Euro Crisis", "tone": "bearish"},
    {"date": "2012-07-26", "label": "Draghi 'Whatever It Takes'", "tone": "bullish"},
    {"date": "2015-08-24", "label": "China RMB Deval Shock", "tone": "bearish"},
    {"date": "2018-02-05", "label": "Volmageddon", "tone": "bearish"},
    {"date": "2018-12-24", "label": "Q4 2018 Fed Tightening Low", "tone": "bearish"},
    {"date": "2020-03-23", "label": "COVID-19 Liquidity Trough", "tone": "bearish"},
    {"date": "2021-12-03", "label": "Omicron / Fed Pivot", "tone": "caution"},
    {"date": "2022-06-16", "label": "2022 Rate Shock / 75bps Hike", "tone": "bearish"},
    {"date": "2023-03-13", "label": "SVB Regional Bank Stress", "tone": "bearish"},
    {"date": "2024-08-05", "label": "JPY Carry Unwind Shock", "tone": "bearish"},
    {"date": "2025-04-08", "label": "Global Tariff / Growth Shock", "tone": "bearish"},
)
