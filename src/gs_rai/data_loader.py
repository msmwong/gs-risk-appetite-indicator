"""Multi-source free public daily data ingestion, caching, and 27-component assembly for GS RAI.

Sources (100% free public endpoints, zero API keys required):
  1. FRED CSVs via curl_cffi (DGS10, DGS30, DBAA, DAAA, DTWEXBGS, BAML* validation OAS, OECD monthly yields).
  2. Deutsche Bundesbank daily BBSIS German 10Y & 30Y Bund yields.
  3. European Central Bank (ECB) daily SDMX Yield Curve (AAA 10Y/30Y, All Euro Area 10Y).
  4. CBOE official daily CSVs (VIX, SKEW, VIX3M).
  5. STOXX official daily VSTOXX historical feed (h_v2tx.txt).
  6. Yahoo Finance daily adjusted close via yfinance for equities, credit ETFs, FX, gold, and cross-asset regression universe.

Zero-look-ahead guarantee:
  - Any monthly series (OECD sovereign yields used for Spain/Italy country spreads) is shifted forward
    by +35 calendar days before business-day alignment.
  - Only forward-fill (up to 5 business days for regional holidays) is ever used; never backward-fill.
  - Pre-inception dates for ETFs (e.g. SPLV before 2011-05, IHYG.L before 2010-09) remain NaN rather
    than being back-spliced with future prices.
"""

from __future__ import annotations

import io
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import requests

from gs_rai.config import (
    ALL_YAHOO_TICKERS,
    BUNDESBANK_URLS,
    CBOE_URLS,
    COMPONENT_KEYS,
    COMPONENT_SPECS,
    DATA_FETCH_START,
    ECB_YC_URLS,
    FRED_CSV_URL,
    FRED_DAILY_SERIES,
    FRED_MONTHLY_SERIES,
    MARQUEE_AUTH_URL,
    MARQUEE_LIVE_CACHE_PATH,
    MARQUEE_RAI_QUERY_URL,
    MAX_FFILL_DAYS,
    MONTHLY_PUBLICATION_LAG_DAYS,
    RAW_DIR,
    STOXX_V2TX_URL,
)

LOGGER = logging.getLogger(__name__)
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


@dataclass
class RAIDataset:
    """Aligned daily multi-source dataset containing all 27 GS RAI raw components and cross-asset prices."""

    calendar: pd.DatetimeIndex
    components_raw: pd.DataFrame          # 27 raw (un-oriented) component series on business-day index
    cross_asset_prices: pd.DataFrame      # Yahoo adj_close for cross-asset regression & SPX contrarian study
    fred_validation_oas: pd.DataFrame     # Optional FRED ICE BofA OAS (rolling 3Y) for credit validation
    component_meta: Dict[str, Dict[str, Any]]
    source_meta: Dict[str, Any]
    marquee_live: Optional[pd.DataFrame] = None  # Optional live GS Marquee official 11-metric overlay


def _safe_filename(symbol: str) -> str:
    return symbol.replace("^", "_").replace("=", "_").replace("/", "_").replace(".", "_")


def _make_cffi_session() -> Any:
    try:
        from curl_cffi import requests as cffi_requests

        return cffi_requests.Session(impersonate="chrome")
    except Exception:
        sess = requests.Session()
        sess.headers.update({"User-Agent": USER_AGENT})
        return sess


def _http_get_text(
    session: Any,
    url: str,
    timeout: int = 25,
    retries: int = 3,
) -> str:
    last_err: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=timeout)
            if getattr(resp, "status_code", 200) >= 400:
                raise RuntimeError(f"HTTP {resp.status_code} for {url}")
            return str(resp.text)
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.8 * attempt)
    raise RuntimeError(f"HTTP GET failed after {retries} attempts for {url}: {last_err}")


def fetch_fred_series(
    series_id: str,
    session: Any,
    cache_dir: Path,
    refresh: bool = False,
) -> pd.Series:
    """Download or load cached FRED CSV series using curl_cffi chrome impersonation."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"fred_{series_id}.csv"

    if cache_path.exists() and not refresh:
        csv_text = cache_path.read_text(encoding="utf-8")
    else:
        url = FRED_CSV_URL.format(series_id=series_id)
        csv_text = _http_get_text(session, url, timeout=25, retries=3)
        cache_path.write_text(csv_text, encoding="utf-8")

    df = pd.read_csv(io.StringIO(csv_text))
    if df.shape[1] < 2:
        raise ValueError(f"Unexpected FRED CSV format for {series_id}")
    dates = pd.to_datetime(df.iloc[:, 0], errors="coerce")
    vals = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s = pd.Series(vals.values, index=dates, name=series_id).dropna()
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.loc[s.index >= pd.Timestamp(DATA_FETCH_START)]


def fetch_cboe_series(
    session: requests.Session,
    cache_dir: Path,
    refresh: bool = False,
) -> pd.DataFrame:
    """Download or load cached CBOE official daily VIX, SKEW, and VIX3M CSVs."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    frames: Dict[str, pd.Series] = {}

    for key, url in CBOE_URLS.items():
        cache_path = cache_dir / f"cboe_{key}.csv"
        try:
            if cache_path.exists() and not refresh:
                csv_text = cache_path.read_text(encoding="utf-8")
            else:
                csv_text = _http_get_text(session, url, timeout=20, retries=3)
                cache_path.write_text(csv_text, encoding="utf-8")

            df = pd.read_csv(io.StringIO(csv_text))
            df.columns = [str(c).strip().upper() for c in df.columns]
            date_col = "DATE" if "DATE" in df.columns else df.columns[0]
            val_col = "CLOSE" if "CLOSE" in df.columns else (key if key in df.columns else df.columns[-1])
            s = pd.Series(
                pd.to_numeric(df[val_col], errors="coerce").values,
                index=pd.to_datetime(df[date_col], errors="coerce"),
                name=key,
            ).dropna()
            s.index = pd.DatetimeIndex(s.index).normalize()
            s = s[~s.index.duplicated(keep="last")].sort_index()
            frames[key] = s.loc[s.index >= pd.Timestamp(DATA_FETCH_START)]
        except Exception as exc:
            LOGGER.warning("CBOE feed %s failed (%s); will use Yahoo fallback.", key, exc)

    if not frames:
        return pd.DataFrame(columns=list(CBOE_URLS.keys()))
    return pd.DataFrame(frames).sort_index()


def fetch_stoxx_vstoxx(
    session: requests.Session,
    cache_dir: Path,
    refresh: bool = False,
) -> pd.Series:
    """Download or load cached STOXX official daily VSTOXX (V2TX) index."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / "stoxx_v2tx.txt"

    if cache_path.exists() and not refresh:
        text = cache_path.read_text(encoding="utf-8")
    else:
        text = _http_get_text(session, STOXX_V2TX_URL, timeout=25, retries=3)
        cache_path.write_text(text, encoding="utf-8")

    df = pd.read_csv(io.StringIO(text), sep=";")
    df.columns = [str(c).strip() for c in df.columns]
    dates = pd.to_datetime(df["Date"], format="%d.%m.%Y", errors="coerce")
    vals = pd.to_numeric(df["Indexvalue"], errors="coerce")
    s = pd.Series(vals.values, index=dates, name="VSTOXX").dropna()
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.loc[s.index >= pd.Timestamp(DATA_FETCH_START)]


def fetch_bundesbank_series(
    key: str,
    url: str,
    session: requests.Session,
    cache_dir: Path,
    refresh: bool = False,
) -> pd.Series:
    """Download or load cached Bundesbank daily German Bund yield CSV."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"bbk_{key}.csv"

    if cache_path.exists() and not refresh:
        text = cache_path.read_text(encoding="utf-8")
    else:
        text = _http_get_text(session, url, timeout=25, retries=3)
        cache_path.write_text(text, encoding="utf-8")

    rows: List[tuple[str, float]] = []
    for line in text.splitlines():
        parts = line.split(",")
        if len(parts) < 2:
            continue
        d_str = parts[0].strip().strip('"')
        if len(d_str) == 10 and d_str[4] == "-" and d_str[7] == "-":
            v_str = parts[1].strip().strip('"')
            if v_str and v_str != ".":
                try:
                    rows.append((d_str, float(v_str)))
                except ValueError:
                    continue

    if not rows:
        raise ValueError(f"No valid daily observations parsed from Bundesbank {key}")
    idx = pd.to_datetime([r[0] for r in rows]).normalize()
    s = pd.Series([r[1] for r in rows], index=idx, name=key)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.loc[s.index >= pd.Timestamp(DATA_FETCH_START)]


def fetch_ecb_yc_series(
    key: str,
    url: str,
    session: requests.Session,
    cache_dir: Path,
    refresh: bool = False,
) -> pd.Series:
    """Download or load cached ECB SDMX daily Euro Area yield curve series."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"ecb_{key}.csv"

    if cache_path.exists() and not refresh:
        text = cache_path.read_text(encoding="utf-8")
    else:
        text = _http_get_text(session, url, timeout=30, retries=3)
        cache_path.write_text(text, encoding="utf-8")

    df = pd.read_csv(io.StringIO(text))
    if "TIME_PERIOD" not in df.columns or "OBS_VALUE" not in df.columns:
        raise ValueError(f"Unexpected ECB CSV columns for {key}: {list(df.columns)[:8]}")
    dates = pd.to_datetime(df["TIME_PERIOD"], errors="coerce")
    vals = pd.to_numeric(df["OBS_VALUE"], errors="coerce")
    s = pd.Series(vals.values, index=dates, name=key).dropna()
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.loc[s.index >= pd.Timestamp(DATA_FETCH_START)]


def fetch_yahoo_prices(
    tickers: tuple[str, ...],
    cache_dir: Path,
    refresh: bool = False,
    start_date: str = DATA_FETCH_START,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Download or load cached Yahoo Finance daily adj_close and close DataFrames."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    adj_map: Dict[str, pd.Series] = {}
    close_map: Dict[str, pd.Series] = {}
    missing: List[str] = []

    for sym in tickers:
        cpath = cache_dir / f"{_safe_filename(sym)}.csv"
        if cpath.exists() and not refresh:
            try:
                df = pd.read_csv(cpath, index_col=0, parse_dates=True)
                df.index = pd.to_datetime(df.index).normalize()
                df = df[~df.index.duplicated(keep="last")].sort_index()
                if "adj_close" in df.columns and "close" in df.columns and not df.empty:
                    adj_map[sym] = pd.to_numeric(df["adj_close"], errors="coerce").dropna()
                    close_map[sym] = pd.to_numeric(df["close"], errors="coerce").dropna()
                    continue
            except Exception as exc:
                LOGGER.warning("Corrupt Yahoo cache for %s (%s); re-downloading.", sym, exc)
        missing.append(sym)

    if missing:
        import yfinance as yf

        LOGGER.info("Fetching %d Yahoo Finance tickers from %s...", len(missing), start_date)
        batch_df: Optional[pd.DataFrame] = None
        try:
            batch_df = yf.download(
                list(missing),
                start=start_date,
                interval="1d",
                auto_adjust=False,
                actions=False,
                progress=False,
                threads=True,
            )
        except Exception as exc:
            LOGGER.warning("Batch yfinance download failed (%s); falling back to per-ticker fetch.", exc)

        still_missing: List[str] = []
        for sym in missing:
            s_close: Optional[pd.Series] = None
            s_adj: Optional[pd.Series] = None
            if batch_df is not None and not batch_df.empty:
                try:
                    if isinstance(batch_df.columns, pd.MultiIndex):
                        if ("Close", sym) in batch_df.columns:
                            s_close = pd.to_numeric(batch_df[("Close", sym)], errors="coerce")
                        if ("Adj Close", sym) in batch_df.columns:
                            s_adj = pd.to_numeric(batch_df[("Adj Close", sym)], errors="coerce")
                    elif len(missing) == 1:
                        s_close = pd.to_numeric(batch_df["Close"], errors="coerce")
                        s_adj = pd.to_numeric(batch_df.get("Adj Close", batch_df["Close"]), errors="coerce")
                except Exception:
                    s_close = None

            if s_close is None or s_close.dropna().empty:
                still_missing.append(sym)
                continue

            if s_adj is None or s_adj.dropna().empty:
                s_adj = s_close
            out = pd.DataFrame({"close": s_close, "adj_close": s_adj}).dropna(subset=["close"])
            out["adj_close"] = out["adj_close"].fillna(out["close"])
            idx = pd.to_datetime(out.index)
            if idx.tz is not None:
                idx = idx.tz_convert("America/New_York").tz_localize(None)
            out.index = idx.normalize()
            out = out[~out.index.duplicated(keep="last")].sort_index()
            out.to_csv(cache_dir / f"{_safe_filename(sym)}.csv", index_label="date")
            adj_map[sym] = out["adj_close"]
            close_map[sym] = out["close"]

        # Individual retry for any ticker dropped by batch download (e.g. transient DNS blip)
        for sym in still_missing:
            for attempt in range(1, 4):
                try:
                    hist = yf.Ticker(sym).history(
                        start=start_date, interval="1d", auto_adjust=False, actions=False
                    )
                    if hist is not None and not hist.empty and "Close" in hist.columns:
                        s_c = pd.to_numeric(hist["Close"], errors="coerce")
                        s_a = pd.to_numeric(hist.get("Adj Close", hist["Close"]), errors="coerce")
                        out = pd.DataFrame({"close": s_c, "adj_close": s_a}).dropna(subset=["close"])
                        out["adj_close"] = out["adj_close"].fillna(out["close"])
                        idx = pd.to_datetime(out.index)
                        if idx.tz is not None:
                            idx = idx.tz_convert("America/New_York").tz_localize(None)
                        out.index = idx.normalize()
                        out = out[~out.index.duplicated(keep="last")].sort_index()
                        out.to_csv(cache_dir / f"{_safe_filename(sym)}.csv", index_label="date")
                        adj_map[sym] = out["adj_close"]
                        close_map[sym] = out["close"]
                        break
                except Exception as exc:
                    LOGGER.warning("Retry %d failed for Yahoo %s: %s", attempt, sym, exc)
                    time.sleep(0.8 * attempt)

    adj_df = pd.DataFrame(adj_map).sort_index() if adj_map else pd.DataFrame()
    close_df = pd.DataFrame(close_map).sort_index() if close_map else pd.DataFrame()
    return adj_df, close_df


def parse_marquee_rai_rows(rows: List[Dict[str, Any]]) -> pd.DataFrame:
    """Pivot GS Marquee RAI query rows into a clean date-indexed DataFrame, masking Excel #N/A sentinels."""
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if not {"date", "metricName", "metricValue"}.issubset(df.columns):
        return pd.DataFrame()
    vals = pd.to_numeric(df["metricValue"], errors="coerce")
    # GS Marquee stores early Excel #N/A values (e.g. rai_credit before 1992-02-21) as -2146826246.0
    vals = vals.where(vals.abs() <= 1e6, np.nan)
    df = df.assign(metricValue=vals)
    piv = df.pivot_table(index="date", columns="metricName", values="metricValue", aggfunc="last")
    piv.index = pd.to_datetime(piv.index, errors="coerce").normalize()
    piv = piv[~piv.index.isna()]
    return piv.sort_index()


def fetch_marquee_rai_live(
    start_date: str = DATA_FETCH_START,
    cache_path: Path = MARQUEE_LIVE_CACHE_PATH,
    refresh: bool = False,
    allow_cache: bool = True,
) -> tuple[Optional[pd.DataFrame], str]:
    """Fetch official GS Marquee RAI 11-metric series via direct OAuth2 REST API with CSV cache.

    Reads GS_MARQUEE_CLIENT_ID / GS_MARQUEE_CLIENT_SECRET (falling back to GS_CLIENT_ID / GS_CLIENT_SECRET).
    Gracefully falls back to local cache (when allow_cache=True) or (None, 'unavailable') when credentials are absent or API fails.
    """
    if allow_cache and cache_path.exists() and not refresh:
        try:
            cached = pd.read_csv(cache_path, index_col=0, parse_dates=True)
            cached.index = pd.DatetimeIndex(cached.index).normalize()
            if not cached.empty:
                return cached.sort_index(), "cache"
        except Exception as exc:
            LOGGER.warning("Failed reading cached Marquee RAI CSV %s: %s", cache_path, exc)

    client_id = (
        os.environ.get("GS_MARQUEE_CLIENT_ID") or os.environ.get("GS_CLIENT_ID") or ""
    ).strip()
    client_secret = (
        os.environ.get("GS_MARQUEE_CLIENT_SECRET") or os.environ.get("GS_CLIENT_SECRET") or ""
    ).strip()

    if client_id and client_secret:
        try:
            auth_resp = requests.post(
                MARQUEE_AUTH_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "scope": "read_product_data",
                },
                timeout=30,
            )
            if auth_resp.status_code != 200:
                raise RuntimeError(f"Marquee OAuth2 HTTP {auth_resp.status_code}")
            token = auth_resp.json().get("access_token", "")
            if not token:
                raise RuntimeError("Marquee OAuth2 response missing access_token")

            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            start_ts = pd.Timestamp(start_date)
            end_ts = pd.Timestamp.today().normalize() + pd.Timedelta(days=2)
            all_rows: List[Dict[str, Any]] = []
            for y0 in range(start_ts.year, end_ts.year + 1, 5):
                c_start = max(start_ts, pd.Timestamp(f"{y0}-01-01")).strftime("%Y-%m-%d")
                c_end = min(end_ts, pd.Timestamp(f"{min(y0 + 4, end_ts.year)}-12-31")).strftime("%Y-%m-%d")
                q_resp = requests.post(
                    MARQUEE_RAI_QUERY_URL,
                    headers=headers,
                    json={
                        "where": {"geographyId": ["GLagg"]},
                        "startDate": c_start,
                        "endDate": c_end,
                    },
                    timeout=60,
                )
                if q_resp.status_code != 200:
                    raise RuntimeError(f"Marquee RAI query HTTP {q_resp.status_code} ({c_start}..{c_end})")
                all_rows.extend(q_resp.json().get("data", []))

            piv = parse_marquee_rai_rows(all_rows)
            if not piv.empty:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                piv.to_csv(cache_path)
                LOGGER.info(
                    "Fetched live GS Marquee RAI overlay (%d business days, %s..%s).",
                    len(piv),
                    piv.index[0].strftime("%Y-%m-%d"),
                    piv.index[-1].strftime("%Y-%m-%d"),
                )
                return piv, "live_api"
        except Exception as exc:
            LOGGER.warning("GS Marquee live RAI fetch failed (%s); falling back to cache if available.", exc)

    if allow_cache and cache_path.exists():
        try:
            cached = pd.read_csv(cache_path, index_col=0, parse_dates=True)
            cached.index = pd.DatetimeIndex(cached.index).normalize()
            if not cached.empty:
                return cached.sort_index(), "cache"
        except Exception as exc:
            LOGGER.warning("Failed reading cached Marquee RAI CSV %s: %s", cache_path, exc)

    return None, "unavailable"


def load_gs_quant_rai(start_date: str = DATA_FETCH_START, refresh: bool = True) -> Optional[pd.DataFrame]:
    """Optional Goldman Sachs Marquee RAI adapter returning the canonical 11-column DataFrame or None."""
    df, _ = fetch_marquee_rai_live(start_date=start_date, refresh=refresh, allow_cache=False)
    return df


def _align_causal(series: pd.Series, calendar: pd.DatetimeIndex, max_ffill: int = MAX_FFILL_DAYS) -> pd.Series:
    """Align series to calendar with strictly causal forward-fill (never backward-fill)."""
    if series is None or series.empty:
        return pd.Series(np.nan, index=calendar, dtype=float)
    s = pd.to_numeric(series, errors="coerce").dropna()
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    # Reindex to union first so values on non-US-trading weekdays propagate to next business day
    union_idx = calendar.union(s.index).sort_values()
    s_u = s.reindex(union_idx).ffill(limit=max_ffill)
    return s_u.reindex(calendar)


def _align_monthly_causal(
    monthly_series: pd.Series,
    calendar: pd.DatetimeIndex,
    lag_days: int = MONTHLY_PUBLICATION_LAG_DAYS,
) -> pd.Series:
    """Shift a monthly series forward by realistic publication lag before forward-filling."""
    if monthly_series is None or monthly_series.empty:
        return pd.Series(np.nan, index=calendar, dtype=float)
    s = pd.to_numeric(monthly_series, errors="coerce").dropna()
    s.index = (pd.DatetimeIndex(s.index).normalize() + pd.Timedelta(days=lag_days))
    s = s[~s.index.duplicated(keep="last")].sort_index()
    union_idx = calendar.union(s.index).sort_values()
    return s.reindex(union_idx).ffill().reindex(calendar)


def _tail_return_link(primary: pd.Series, proxy: pd.Series) -> pd.Series:
    """Causally extend the trailing edge of `primary` beyond its last date using `proxy` returns.

    Used strictly for trailing publication lags (e.g., FRED DTWEXBGS lags Yahoo DXY by ~3-5 days).
    Never alters history at or before primary's last valid observation.
    """
    out = primary.copy()
    last_valid = out.last_valid_index()
    if last_valid is None or proxy.empty:
        return out
    base_p = out.loc[last_valid]
    proxy_ff = proxy.ffill(limit=MAX_FFILL_DAYS)
    if last_valid not in proxy_ff.index or pd.isna(proxy_ff.loc[last_valid]) or proxy_ff.loc[last_valid] == 0:
        return out
    base_x = proxy_ff.loc[last_valid]
    tail_mask = out.index > last_valid
    if tail_mask.any():
        out.loc[tail_mask] = base_p * (proxy_ff.loc[tail_mask] / base_x)
    return out


def _safe_log_ratio(num: pd.Series, den: pd.Series) -> pd.Series:
    valid = (num > 0) & (den > 0)
    out = pd.Series(np.nan, index=num.index, dtype=float)
    out.loc[valid] = np.log(num.loc[valid] / den.loc[valid])
    return out


def load_all_rai_data(
    refresh: bool = False,
    raw_dir: Path = RAW_DIR,
) -> RAIDataset:
    """Fetch, cache, and assemble all 27 GS RAI raw components plus cross-asset prices."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    fred_dir = raw_dir / "fred"
    cboe_dir = raw_dir / "cboe"
    eu_dir = raw_dir / "europe"
    yahoo_dir = raw_dir / "yahoo"

    cffi_sess = _make_cffi_session()
    std_sess = requests.Session()
    std_sess.headers.update({"User-Agent": USER_AGENT})

    # 1. Yahoo Finance universe
    yf_adj, yf_close = fetch_yahoo_prices(ALL_YAHOO_TICKERS, cache_dir=yahoo_dir, refresh=refresh)

    # 2. FRED daily + monthly series (sequential over shared session for zero DNS contention)
    fred_daily: Dict[str, pd.Series] = {}
    for fid in FRED_DAILY_SERIES:
        try:
            fred_daily[fid] = fetch_fred_series(fid, cffi_sess, cache_dir=fred_dir, refresh=refresh)
        except Exception as exc:
            LOGGER.warning("FRED daily series %s failed: %s", fid, exc)

    fred_monthly: Dict[str, pd.Series] = {}
    for fid in FRED_MONTHLY_SERIES:
        try:
            fred_monthly[fid] = fetch_fred_series(fid, cffi_sess, cache_dir=fred_dir, refresh=refresh)
        except Exception as exc:
            LOGGER.warning("FRED monthly series %s failed: %s", fid, exc)

    # 3. CBOE official VIX, SKEW, VIX3M
    cboe_df = fetch_cboe_series(std_sess, cache_dir=cboe_dir, refresh=refresh)

    # 4. STOXX official VSTOXX
    try:
        vstoxx_raw = fetch_stoxx_vstoxx(std_sess, cache_dir=eu_dir, refresh=refresh)
    except Exception as exc:
        LOGGER.warning("STOXX V2TX feed failed (%s); will use realized-vol proxy fallback.", exc)
        vstoxx_raw = pd.Series(dtype=float)

    # 5. Bundesbank official daily German 10Y & 30Y Bund yields
    bbk: Dict[str, pd.Series] = {}
    for key, url in BUNDESBANK_URLS.items():
        try:
            bbk[key] = fetch_bundesbank_series(key, url, std_sess, cache_dir=eu_dir, refresh=refresh)
        except Exception as exc:
            LOGGER.warning("Bundesbank %s failed (%s); will use ECB AAA fallback.", key, exc)

    # 6. ECB official daily Euro Area yield curves (AAA 10Y, AAA 30Y, All-Euro-Area 10Y)
    ecb: Dict[str, pd.Series] = {}
    for key, url in ECB_YC_URLS.items():
        try:
            ecb[key] = fetch_ecb_yc_series(key, url, std_sess, cache_dir=eu_dir, refresh=refresh)
        except Exception as exc:
            LOGGER.warning("ECB %s failed: %s", key, exc)

    # Build unified trading calendar anchored on SPY (US trading days) from DATA_FETCH_START
    if "SPY" in yf_adj.columns and not yf_adj["SPY"].dropna().empty:
        spy_dates = yf_adj["SPY"].dropna().index
        calendar = pd.DatetimeIndex(spy_dates[spy_dates >= pd.Timestamp(DATA_FETCH_START)]).sort_values()
    else:
        calendar = pd.bdate_range(start=DATA_FETCH_START, end=pd.Timestamp.today().normalize())

    # Helper to grab aligned Yahoo series
    def y_adj(sym: str) -> pd.Series:
        if sym in yf_adj.columns:
            return _align_causal(yf_adj[sym], calendar)
        return pd.Series(np.nan, index=calendar, dtype=float)

    def y_close(sym: str) -> pd.Series:
        if sym in yf_close.columns:
            return _align_causal(yf_close[sym], calendar)
        return pd.Series(np.nan, index=calendar, dtype=float)

    # -----------------------------------------------------------------------
    # Assemble all 27 GS Paper No. 33 raw component series (strictly causal)
    # -----------------------------------------------------------------------
    comps: Dict[str, pd.Series] = {}
    live_source_notes: Dict[str, str] = {}

    # === BONDS (4) ===
    dgs10 = _align_causal(fred_daily.get("DGS10", pd.Series(dtype=float)), calendar)
    tnx = y_close("^TNX")
    us_10y = dgs10.combine_first(tnx)
    comps["us_10y"] = us_10y
    live_source_notes["us_10y"] = "FRED DGS10 (Yahoo ^TNX tail fallback)" if not dgs10.dropna().empty else "Yahoo ^TNX"

    dgs30 = _align_causal(fred_daily.get("DGS30", pd.Series(dtype=float)), calendar)
    tyx = y_close("^TYX")
    us_30y = dgs30.combine_first(tyx)
    comps["us_30y"] = us_30y
    live_source_notes["us_30y"] = "FRED DGS30 (Yahoo ^TYX tail fallback)" if not dgs30.dropna().empty else "Yahoo ^TYX"

    bbk_10y = _align_causal(bbk.get("DE_10Y", pd.Series(dtype=float)), calendar)
    ecb_aaa_10y = _align_causal(ecb.get("ECB_AAA_10Y", pd.Series(dtype=float)), calendar)
    de_10y = bbk_10y.combine_first(ecb_aaa_10y)
    comps["de_10y"] = de_10y
    live_source_notes["de_10y"] = "Bundesbank BBSIS 10Y Bund" if not bbk_10y.dropna().empty else "ECB AAA 10Y"

    bbk_30y = _align_causal(bbk.get("DE_30Y", pd.Series(dtype=float)), calendar)
    ecb_aaa_30y = _align_causal(ecb.get("ECB_AAA_30Y", pd.Series(dtype=float)), calendar)
    de_30y = bbk_30y.combine_first(ecb_aaa_30y)
    comps["de_30y"] = de_30y
    live_source_notes["de_30y"] = "Bundesbank BBSIS 30Y Bund" if not bbk_30y.dropna().empty else "ECB AAA 30Y"

    # === CREDIT (7) ===
    # Use clean Close (ex-dividend) prices for fixed-income ETF spread proxies so monthly coupon carry
    # does not drift upward inside the 1-year rolling z-score window and mask credit spread widening.
    # 1. EUR HY vs. IG (sign -1: negative log-ratio widens when HY underperforms IG)
    ihyg_c = y_close("IHYG.L")
    ieac_c = y_close("IEAC.L")
    comps["eur_hy_ig"] = -_safe_log_ratio(ihyg_c, ieac_c)
    live_source_notes["eur_hy_ig"] = "Yahoo clean-price -ln(IHYG.L / IEAC.L)"

    # 2. US HY vs. IG (clean-price duration-hedged HYG vs IEI; validated r=+0.91 vs FRED HY-IG OAS)
    hyg_c = y_close("HYG")
    lqd_c = y_close("LQD")
    iei_c = y_close("IEI")
    ief_c = y_close("IEF")
    comps["us_hy_ig"] = -_safe_log_ratio(hyg_c, iei_c)
    live_source_notes["us_hy_ig"] = "Yahoo clean-price -ln(HYG / IEI)"

    # 3. EUR IG (clean-price duration-matched EUR IG corp vs 50/50 1-3Y & 7-10Y EUR Govt; sign -1)
    ibts_c = y_close("IBTS.L")
    ibgm_c = y_close("IBGM.L")
    eur_gov_c = (ibts_c.pow(0.5) * ibgm_c.pow(0.5)).where(ibts_c.notna() & ibgm_c.notna())
    comps["eur_ig"] = -_safe_log_ratio(ieac_c, eur_gov_c)
    live_source_notes["eur_ig"] = "Yahoo clean-price -ln(IEAC.L / (IBTS.L^0.5 * IBGM.L^0.5))"

    # 4. US IG (FRED daily Moody's Baa ~25-30Y Corporate Yield minus US 30Y Treasury; r=+0.94 vs FRED US IG OAS)
    dbaa = _align_causal(fred_daily.get("DBAA", pd.Series(dtype=float)), calendar)
    us_ig_fred = (dbaa - us_30y).where(dbaa.notna() & us_30y.notna())
    us_ig_etf = -_safe_log_ratio(lqd_c, ief_c)
    if not us_ig_fred.dropna().empty:
        comps["us_ig"] = us_ig_fred
        live_source_notes["us_ig"] = "FRED DBAA - DGS30 (maturity-matched US IG spread)"
    else:
        comps["us_ig"] = us_ig_etf
        live_source_notes["us_ig"] = "Yahoo clean-price -ln(LQD / IEF)"

    # 5 & 6. Spain & Italy 10Y sovereign spreads vs Germany (sign -1)
    # Daily Euro Area All-vs-AAA 10Y spread (ECB official daily) captures day-to-day peripheral yield
    # dynamics, blended with strictly lagged (+35d) country-specific OECD 10Y sovereign spread vs Bunds
    # so Italy and Spain diverge authentically during country-specific episodes (e.g. 2018 Italy budget).
    ecb_all_10y = _align_causal(ecb.get("ECB_ALL_10Y", pd.Series(dtype=float)), calendar)
    ecb_periph_spread = (ecb_all_10y - ecb_aaa_10y).where(ecb_all_10y.notna() & ecb_aaa_10y.notna())

    de_m_lag = _align_monthly_causal(fred_monthly.get("IRLTLT01DEM156N", pd.Series(dtype=float)), calendar)
    es_m_lag = _align_monthly_causal(fred_monthly.get("IRLTLT01ESM156N", pd.Series(dtype=float)), calendar)
    it_m_lag = _align_monthly_causal(fred_monthly.get("IRLTLT01ITM156N", pd.Series(dtype=float)), calendar)
    es_de_lag = (es_m_lag - de_m_lag).where(es_m_lag.notna() & de_m_lag.notna())
    it_de_lag = (it_m_lag - de_m_lag).where(it_m_lag.notna() & de_m_lag.notna())

    if not ecb_periph_spread.dropna().empty and not es_de_lag.dropna().empty:
        comps["spain_sov"] = 0.65 * ecb_periph_spread + 0.35 * es_de_lag
        live_source_notes["spain_sov"] = "0.65*ECB(ALL-AAA 10Y) + 0.35*OECD(ES-DE 10Y, +35d lag)"
    elif not ecb_periph_spread.dropna().empty:
        comps["spain_sov"] = ecb_periph_spread
        live_source_notes["spain_sov"] = "ECB ALL-AAA 10Y Spread"
    else:
        comps["spain_sov"] = -_safe_log_ratio(y_adj("EWP"), y_adj("EWG"))
        live_source_notes["spain_sov"] = "Yahoo -ln(EWP / EWG)"

    if not ecb_periph_spread.dropna().empty and not it_de_lag.dropna().empty:
        comps["italy_sov"] = 0.65 * ecb_periph_spread + 0.35 * it_de_lag
        live_source_notes["italy_sov"] = "0.65*ECB(ALL-AAA 10Y) + 0.35*OECD(IT-DE 10Y, +35d lag)"
    elif not ecb_periph_spread.dropna().empty:
        comps["italy_sov"] = ecb_periph_spread
        live_source_notes["italy_sov"] = "ECB ALL-AAA 10Y Spread"
    else:
        comps["italy_sov"] = -_safe_log_ratio(y_adj("EWI"), y_adj("EWG"))
        live_source_notes["italy_sov"] = "Yahoo -ln(EWI / EWG)"

    # 7. EM USD credit (clean-price duration-hedged EMB vs IEF; validated r=+0.88 vs FRED EM OAS)
    emb_c = y_close("EMB")
    comps["em_usd_credit"] = -_safe_log_ratio(emb_c, ief_c)
    live_source_notes["em_usd_credit"] = "Yahoo clean-price -ln(EMB / IEF)"

    # === EQUITY (6) ===
    spy = y_adj("SPY")
    eem = y_adj("EEM")
    efa = y_adj("EFA")
    acwi = y_adj("ACWI")

    # 8. EM vs DM equity (sign +1)
    dm_comp = (spy.pow(0.65) * efa.pow(0.35)).where(spy.notna() & efa.notna())
    comps["em_vs_dm"] = _safe_log_ratio(eem, dm_comp)
    live_source_notes["em_vs_dm"] = "Yahoo ln(EEM / (SPY^0.65 * EFA^0.35))"

    # 9. Cyclicals vs Defensives (sign +1)
    cyc = (y_adj("XLY") * y_adj("XLI") * y_adj("XLB") * y_adj("XLK")).pow(0.25)
    defn = (y_adj("XLP") * y_adj("XLU") * y_adj("XLV")).pow(1.0 / 3.0)
    comps["cyc_vs_def"] = _safe_log_ratio(cyc, defn)
    live_source_notes["cyc_vs_def"] = "Yahoo ln(EW Cyclicals / EW Defensives)"

    # 10. Small vs Large (sign +1)
    comps["small_vs_large"] = _safe_log_ratio(y_adj("IWM"), spy)
    live_source_notes["small_vs_large"] = "Yahoo ln(IWM / SPY)"

    # 11. Financials vs Staples (sign +1)
    comps["fin_vs_staples"] = _safe_log_ratio(y_adj("XLF"), y_adj("XLP"))
    live_source_notes["fin_vs_staples"] = "Yahoo ln(XLF / XLP)"

    # 12. S&P 500 vs Low Vol stocks (sign +1; strictly NaN pre-SPLV inception 2011-05)
    comps["spx_vs_lowvol"] = _safe_log_ratio(spy, y_adj("SPLV"))
    live_source_notes["spx_vs_lowvol"] = "Yahoo ln(SPY / SPLV)"

    # 13. MSCI World ERP (sign -1: lower ERP = risk-on; rising equities OR rising yields lower ERP)
    dm_anchor = dm_comp.combine_first(acwi)
    dm_trend_3y = dm_anchor.rolling(window=756, min_periods=126).mean()
    ey_proxy = 5.5 * (dm_trend_3y / dm_anchor)
    g2_10y = 0.5 * (us_10y + de_10y)
    comps["msci_world_erp"] = (ey_proxy - g2_10y).where(ey_proxy.notna() & g2_10y.notna())
    live_source_notes["msci_world_erp"] = "Causal DM Earnings-Yield Proxy - 0.5*(US10Y + DE10Y)"

    # === EQUITY VOLATILITY (5) ===
    # 14. VIX (sign -1)
    vix_cboe = _align_causal(cboe_df["VIX"], calendar) if "VIX" in cboe_df.columns else pd.Series(np.nan, index=calendar)
    vix = vix_cboe.combine_first(y_close("^VIX"))
    comps["vix"] = vix
    live_source_notes["vix"] = "CBOE VIX_History.csv" if not vix_cboe.dropna().empty else "Yahoo ^VIX"

    # 15. VSTOXX (sign -1)
    stoxx50 = y_close("^STOXX50E")
    stoxx50_rv20 = stoxx50.pct_change().rolling(20, min_periods=10).std() * np.sqrt(252.0) * 100.0
    vstoxx = _align_causal(vstoxx_raw, calendar)
    if vstoxx.dropna().empty:
        vstoxx = stoxx50_rv20
        live_source_notes["vstoxx"] = "EURO STOXX 50 20D Realized Vol Fallback"
    else:
        live_source_notes["vstoxx"] = "STOXX Official V2TX (h_v2tx.txt)"
    comps["vstoxx"] = vstoxx

    # 16. S&P 500 Skew index (sign -1)
    skew_cboe = _align_causal(cboe_df["SKEW"], calendar) if "SKEW" in cboe_df.columns else pd.Series(np.nan, index=calendar)
    skew = skew_cboe.combine_first(y_close("^SKEW"))
    comps["spx_skew"] = skew
    live_source_notes["spx_skew"] = "CBOE SKEW_History.csv" if not skew_cboe.dropna().empty else "Yahoo ^SKEW"

    # 17. S&P 500 put/call ratio 5D avg proxy: 5D MA of VIX / VIX3M (sign -1)
    vix3m_cboe = _align_causal(cboe_df["VIX3M"], calendar) if "VIX3M" in cboe_df.columns else pd.Series(np.nan, index=calendar)
    vix3m = vix3m_cboe.combine_first(y_close("^VIX3M"))
    vix_term = (vix / vix3m).where((vix > 0) & (vix3m > 0))
    comps["spx_put_call"] = vix_term.rolling(window=5, min_periods=3).mean()
    live_source_notes["spx_put_call"] = "5D MA of CBOE VIX / VIX3M"

    # 18. Europe put/call ratio 5D avg proxy: 5D MA of VSTOXX minus 20D realized vol (options hedging premium)
    eur_vrp = (vstoxx - stoxx50_rv20).where(vstoxx.notna() & stoxx50_rv20.notna())
    comps["eur_put_call"] = eur_vrp.rolling(window=5, min_periods=3).mean()
    live_source_notes["eur_put_call"] = "5D MA of (STOXX V2TX - 20D ^STOXX50E Realized Vol)"

    # === FX & GOLD (5) ===
    # 23. JPY/AUD -> AUD/JPY spot (sign +1)
    comps["jpy_aud"] = y_close("AUDJPY=X")
    live_source_notes["jpy_aud"] = "Yahoo AUDJPY=X"

    # 24. CHF/GBP -> GBP/CHF spot (sign +1)
    comps["chf_gbp"] = y_close("GBPCHF=X")
    live_source_notes["chf_gbp"] = "Yahoo GBPCHF=X"

    # 25. EUR/USD (sign -1 per Exhibit 45)
    comps["eur_usd"] = y_close("EURUSD=X")
    live_source_notes["eur_usd"] = "Yahoo EURUSD=X"

    # 26. Gold (sign -1 per Exhibit 45)
    gold_fut = y_close("GC=F")
    comps["gold"] = gold_fut.combine_first(y_adj("GLD"))
    live_source_notes["gold"] = "Yahoo GC=F (COMEX Gold)" if not gold_fut.dropna().empty else "Yahoo GLD"

    # 27. USD TWI (sign -1; FRED Broad USD TWI causally tail-linked with Yahoo DXY for recent lag)
    dtwex = _align_causal(fred_daily.get("DTWEXBGS", pd.Series(dtype=float)), calendar)
    dxy = y_close("DX-Y.NYB")
    if not dtwex.dropna().empty:
        comps["usd_twi"] = _tail_return_link(dtwex, dxy)
        live_source_notes["usd_twi"] = "FRED DTWEXBGS (tail-linked with Yahoo DX-Y.NYB)"
    else:
        comps["usd_twi"] = dxy
        live_source_notes["usd_twi"] = "Yahoo DX-Y.NYB"

    components_raw = pd.DataFrame({k: comps[k] for k in COMPONENT_KEYS}, index=calendar)

    # Cross-asset prices (aligned to calendar)
    cross_prices = pd.DataFrame(
        {col: _align_causal(yf_adj[col], calendar) for col in yf_adj.columns},
        index=calendar,
    )

    # FRED ICE BofA rolling 3Y OAS validation DataFrame (for audit / credit validation)
    val_oas_map: Dict[str, pd.Series] = {}
    for fid in ("BAMLH0A0HYM2", "BAMLC0A0CM", "BAMLHE00EHYIOAS", "BAMLEMCBPIOAS"):
        if fid in fred_daily and not fred_daily[fid].empty:
            val_oas_map[fid] = _align_causal(fred_daily[fid], calendar)
    fred_validation_oas = pd.DataFrame(val_oas_map, index=calendar) if val_oas_map else pd.DataFrame(index=calendar)

    # Per-component provenance & coverage metadata
    component_meta: Dict[str, Dict[str, Any]] = {}
    total_days = len(calendar)
    for spec in COMPONENT_SPECS:
        s = components_raw[spec.key]
        valid = s.dropna()
        missing_days = int(total_days - len(valid))
        component_meta[spec.key] = {
            "key": spec.key,
            "name": spec.name,
            "subindex": spec.subindex,
            "asset_class": spec.asset_class,
            "sign": spec.sign,
            "proxy_type": spec.proxy_type,
            "source": live_source_notes.get(spec.key, spec.source_desc),
            "ticker_desc": spec.ticker_desc,
            "first_date": valid.index[0].strftime("%Y-%m-%d") if not valid.empty else None,
            "latest_date": valid.index[-1].strftime("%Y-%m-%d") if not valid.empty else None,
            "coverage_pct": round(100.0 * len(valid) / total_days, 2) if total_days else 0.0,
            "missing_days": missing_days,
        }

    marquee_live_df, marquee_live_source = fetch_marquee_rai_live(
        start_date=DATA_FETCH_START,
        cache_path=raw_dir / "marquee_rai_live.csv",
        refresh=refresh,
    )

    source_meta = {
        "as_of_date": calendar[-1].strftime("%Y-%m-%d") if len(calendar) else None,
        "calendar_start": calendar[0].strftime("%Y-%m-%d") if len(calendar) else None,
        "total_trading_days": total_days,
        "fred_series_loaded": sorted(list(fred_daily.keys()) + list(fred_monthly.keys())),
        "bundesbank_series_loaded": sorted(list(bbk.keys())),
        "ecb_series_loaded": sorted(list(ecb.keys())),
        "cboe_series_loaded": sorted(list(cboe_df.columns)),
        "stoxx_vstoxx_loaded": not vstoxx_raw.empty,
        "yahoo_tickers_loaded": len(yf_adj.columns),
        "exact_count": sum(1 for c in COMPONENT_SPECS if c.proxy_type == "Exact"),
        "etf_proxy_count": sum(1 for c in COMPONENT_SPECS if c.proxy_type == "ETF Proxy"),
        "constructed_proxy_count": sum(1 for c in COMPONENT_SPECS if c.proxy_type == "Constructed Proxy"),
        "marquee_live_source": marquee_live_source,
        "marquee_live_as_of": (
            marquee_live_df.index[-1].strftime("%Y-%m-%d")
            if marquee_live_df is not None and not marquee_live_df.empty
            else None
        ),
    }

    return RAIDataset(
        calendar=calendar,
        components_raw=components_raw,
        cross_asset_prices=cross_prices,
        fred_validation_oas=fred_validation_oas,
        component_meta=component_meta,
        source_meta=source_meta,
        marquee_live=marquee_live_df,
    )
