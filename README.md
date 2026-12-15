# Goldman Sachs Risk Appetite Indicator (GS RAI) — Project Christian

A quantitative, strictly causal reconstruction of Goldman Sachs Global Investment Research's **Global Risk Appetite Indicator (`GSRAII`)**, **RAI Momentum (`GSRAIM`)**, **5 Asset-Class Subindices**, and **4 Macro Principal Components** (*Global Growth, Monetary Policy, Dollar, Euro Area Risk*) built from **100% free public daily market data** (`2010–present`), with an interactive 5-tab Marquee-style HTML dashboard, automated HKT email briefings/alerts, and GitHub Pages deployment.

## Overview & 5-Agent Architecture

Reconstructed directly from Goldman Sachs **Global Strategy Paper No. 33** (*"Disentangling Risk Appetite: Drivers of mini-cycles and asset allocation implications"*, Christian Mueller-Glissmann, Alessio Rizzi, Ian Wright & Peter Oppenheimer, April 4, 2019) and calibrated against official Marquee `RAI_SAMPLE.xls` ground truth (`Dec 1–10, 2021`) and 5-year Marquee benchmark statistics (`Dec 14, 2021 – Dec 10, 2026`).

Built by the 5-agent engineering & research team:

| Agent | Role | Core Deliverables |
|---|---|---|
| **RX** | Project Manager | Quantitative spec, repository & workflow architecture, integration, GitHub Pages release |
| **Kuuga** | Data Analysis | 27-component public data loader (FRED, Yahoo Finance, CBOE, STOXX, Bundesbank, ECB + optional `gs_quant` hook), strictly causal RAI & Fixed/Empirical PCA engine, cross-asset regression & contrarian S&P 500 study, CLI (`gs-rai`), GitHub Actions, `pytest` suite |
| **Kiva** | Art Design | *"Marquee Institutional Macro Terminal"* visual design system (`design_spec.md`), Light/Dark token bootstrap, and inline-CSS Jinja2 email templates (`email_weekly.html`, `email_alert.html`) |
| **Agito** | Data Visualization | Self-contained 5-tab interactive HTML dashboard (`dist/gs_rai_dashboard.html` & `dist/index.html`) with bespoke inline SVG charts, Marquee `Show/Hide Statistics` table, and Fixed vs. Empirical PCA toggle |
| **Ex-Aid** | Checker / Review | Independent numerical calibration audit (`RAI_SAMPLE.xls` & Marquee 5Y stats), zero-look-ahead causality verification (`1e-12`), CSP/JS/HTML & browser visual QA |

---

## Methodology & 27 Cross-Asset Components

Every component is standardized via a strictly causal **1-year (`252`-trading-day) rolling z-score** (`min_periods=126`, `ddof=1`), oriented so **`+` = Risk-On**:

- **Headline RAI (`rai_headline` / `GSRAII`)**: Equal-weighted average across all 27 available component z-scores.
- **RAI Momentum (`rai_momentum` / `GSRAIM`)**: 252-day rolling z-score of 63-day (3-month) component changes.
- **5 Asset-Class Subindices**:
  - **Credit (7)**: EUR HY vs. IG, US HY vs. IG, EUR IG, US IG, Spain sovereign spread, Italy sovereign spread, EM USD credit
  - **Equities (6)**: EM vs. DM, Cyclicals vs. Defensives, Small vs. Large, Financials vs. Staples, S&P 500 vs. Low Vol, MSCI World ERP
  - **Equity Volatility (5)**: VIX, VSTOXX, S&P 500 SKEW, S&P 500 Put/Call (5D), Europe Put/Call (5D)
  - **Bonds (4)**: US 30Y yield, German 30Y yield, US 10Y yield, German 10Y yield
  - **FX & Gold (5)**: JPY/AUD (`AUD/JPY`), CHF/GBP (`GBP/CHF`), EUR/USD, Gold, USD Trade-Weighted Index
- **4 Principal Components**:
  - **Default (Zero-Look-Ahead)**: Projection onto exact unit-norm **GS Exhibit 45 eigenvectors**:
    1. `PC1: Global growth` (`rai_global_growth_pc1`)
    2. `PC2: Monetary policy` (`rai_monetary_policy_pc2`)
    3. `PC3: Dollar` (`rai_dollar_pc3`)
    4. `PC4: Euro area risk` (`rai_euro_area_risk_pc4`)
  - **Comparison Mode**: Empirical SVD PCA fitted on the reconstructed 27-component panel (`66.0%` cumulative $R^2$, matching GS Paper's `64–65%`), Procrustes/sign-aligned to Exhibit 45, toggleable live in Tab 1.

### Calibration Benchmarks

- **vs. `RAI_SAMPLE.xls` (`2021-12-01` – `2021-12-10`, all 11 canonical GS metrics)**:
  - `rai_headline`: **`r = 0.972`**, **`MAE = 0.059`**, **100%** daily direction & sign match
  - `rai_global_growth_pc1`: **`r = 0.988`**, **`MAE = 0.177`**, **100%** daily direction & sign match
  - `rai_momentum`: **`r = 0.954`**, **`MAE = 0.046`**
  - `rai_monetary_policy_pc2`: **`r = 0.961`** | `rai_volatility`: **`r = 0.957`**
- **vs. GS Marquee 5Y Stats (`2021-12-14` – `2026-12-10`)**:
  - `PC1 Global growth`: GS `Std 3.267, Z -2.24, Pct 2.6%` vs. Reconstructed `Std 3.180, Z -2.12, Pct 4.1%`
  - `PC2 Monetary policy`: GS `Std 2.973, Z -1.00, Pct 19.6%` vs. Reconstructed `Std 2.548, Z -0.71, Pct 24.8%`
  - `PC3 Dollar`: GS `Std 1.790, Z -1.72, Pct 5.1%` vs. Reconstructed `Std 1.750, Z -1.92, Pct 3.0%`
  - `PC4 Euro area risk`: GS `Std 1.464, Z -0.98, Pct 14.3%` vs. Reconstructed `Std 1.493, Z -0.94, Pct 15.7%`

---

## 5-Tab Interactive Dashboard

1. **Principal Components (Marquee Reconstruction)**: Multi-line PC1–PC4 SVG chart with `1M`–`ALL` relative date bar, `GS Exhibit 45 Fixed` vs. `Empirical PCA` toggle, macro event annotations, clickable legend filters, and dynamic `Show / Hide Statistics` table (`Low`, `High`, `First`, `Last`, `Median`, `Avg`, `StdDev`, `Zscore`, `Percentile`).
2. **Headline RAI, Momentum & Asset-Class Subindices**: `GSRAII` + `GSRAIM` dual chart with contrarian threshold bands (`+1.0`, `-1.5`, `-2.0`), 5 asset-class subindex overlay, and 1-month average pairwise cross-asset correlation (`Exhibit 20`).
3. **27-Component Factor Decomposition & $R^2$**: Stacked cumulative $R^2$ chart (`Exhibit 21`) and filterable/sortable 27-component heatmap matrix (`Exhibit 45`).
4. **Cross-Asset Betas & Contrarian Signals**: `PC1 vs PC2` and `PC1 vs PC3` t-stat quadrant maps (`Exhibits 41–42`), Actual vs. Fitted return scatter (`1M`/`3M`/`YTD`/`1Y`, `Exhibits 30–32`), 1Y rolling factor betas (`GLD`, `IEF`, `TLT`, `SPY`, `EEM`, `HYG`), and S&P 500 conditional forward-return matrix & 12M scatter (`Exhibits 7–8`).
5. **Calibration & Data Audit**: Ground-truth scorecards (`Marquee 5Y`, `RAI_SAMPLE.xls`, `FRED ICE BofA OAS`), Empirical PCA diagnostics, 27-component provenance table, and persisted alert log.

---

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install --no-build-isolation --no-deps -e .

# 1. Refresh all free public feeds, compute RAI & PCA, build payload + HTML dashboard
gs-rai -v run --refresh

# 2. Rebuild standalone HTML dashboard + dashboard_payload.json from cached payload
gs-rai dashboard

# 3. Serve locally with live POST /api/refresh endpoint (auto-detected by `↻ Refresh Data`)
gs-rai serve --port 8765

# 4. Print numerical calibration audit vs RAI_SAMPLE.xls and Marquee 5Y stats
gs-rai audit

# 5. Preview automated Weekly Briefing & Extreme Alert HTML emails locally (never sends)
gs-rai weekly --mode dry-run
gs-rai alert --mode dry-run --force

# 6. Run full pytest & zero-look-ahead causality test suite
pytest -v
```

---

## On-Demand Manual Refresh (`↻ Refresh Data`)

Click **`↻ Refresh Data`** in the top dashboard header anytime to trigger an update without waiting for the scheduled HKT runs:
1. **One-Click Cloud Refresh (GitHub Actions)**: Save a fine-grained GitHub PAT (`Actions: Read and write` scoped only to `msmwong/gs-risk-appetite-indicator`) once in your browser, optionally check alert or weekly briefing email dispatch, and click **Trigger Live Cloud Refresh Now** — the page dispatches GitHub Actions, polls live run progress, and hot-reloads `dashboard_payload.json` directly into all 5 tabs.
2. **Pull Latest Published Data (Zero-Token)**: Fetches the latest `dashboard_payload.json` from GitHub Pages (works even from an emailed offline HTML copy) and re-renders all charts in place.
3. **Local Server Live Refresh (`gs-rai serve`)**: Automatically detected when running locally (`POST /api/refresh`).
4. **GitHub Actions UI**: One-click link to trigger `daily_rai.yml` directly on GitHub without a token.

---

## Automated HKT Briefings, Alerts & GitHub Pages

- **Daily Weekday Refresh & Extreme Alerts** (`.github/workflows/daily_rai.yml`): Runs **Mon–Fri 06:00 AM HKT** (`0 22 * * 1-5` UTC), refreshes all feeds, rebuilds and deploys `dist/` to GitHub Pages, and dispatches SHA-256 deduplicated alerts only when an extreme condition triggers (`Headline RAI ≥ +1.00 / ≤ -1.50 / ≤ -2.00`, `|PC1–PC4 5Y Z| ≥ 2.0σ`, `|RAI Momentum| ≥ 1.50`, or `1M Cross-Asset Corr ≥ 0.65`).
- **Weekly Executive Briefing** (`.github/workflows/weekly_briefing.yml`): Runs **Monday 07:30 AM HKT** (`30 23 * * 0` UTC).
- **SMTP Secrets** (Repository Settings → Secrets → Actions): `SMTP_HOST`, `SMTP_PORT` (`587`), `SMTP_USER`, `SMTP_PASS` (or `GMAIL_APP_PASSWORD`), `ALERT_TO_EMAIL`. Automatically falls back to `--mode dry-run` when secrets are unset.
- **Live Hosted Dashboard**: [https://msmwong.github.io/gs-risk-appetite-indicator/](https://msmwong.github.io/gs-risk-appetite-indicator/)

---

*Disclaimer: Independent quantitative research & educational software built exclusively from public datasets — not affiliated with Goldman Sachs and not investment advice.*
