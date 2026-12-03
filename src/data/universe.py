"""Tradable Indian stock universe: NIFTY 50, NIFTY 500, and ALL NSE EQ stocks.

Uses a local catalog CSV (``data/nse_equities.csv``) refreshed from official NSE
archives (``EQUITY_L.csv``, NIFTY 50, NIFTY 500), with instant fallback to
curated lists when offline. All symbols use Yahoo Finance's ``.NS`` suffix.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from ..utils.logging import get_logger

log = get_logger("data.universe")

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
NSE_CATALOG_PATH = _PROJECT_ROOT / "data" / "nse_equities.csv"

_NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/csv,text/plain,*/*",
}
_URL_EQUITY_L = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
_URL_NIFTY50 = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
_URL_NIFTY500 = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"

# --- Large cap: current NIFTY 50 constituents (offline fallback) ----------
LARGECAP: List[str] = [
    "ADANIENT.NS", "ADANIPORTS.NS", "APOLLOHOSP.NS", "ASIANPAINT.NS", "AXISBANK.NS",
    "BAJAJ-AUTO.NS", "BAJAJFINSV.NS", "BAJFINANCE.NS", "BEL.NS", "BHARTIARTL.NS",
    "BSE.NS", "CIPLA.NS", "COALINDIA.NS", "DRREDDY.NS", "EICHERMOT.NS",
    "ETERNAL.NS", "GRASIM.NS", "HCLTECH.NS", "HDFCBANK.NS", "HDFCLIFE.NS",
    "HINDALCO.NS", "HINDUNILVR.NS", "ICICIBANK.NS", "INDIGO.NS", "INFY.NS",
    "ITC.NS", "JIOFIN.NS", "JSWSTEEL.NS", "KOTAKBANK.NS", "LT.NS",
    "M&M.NS", "MARUTI.NS", "MAXHEALTH.NS", "NESTLEIND.NS", "NTPC.NS",
    "ONGC.NS", "POWERGRID.NS", "RELIANCE.NS", "SBILIFE.NS", "SBIN.NS",
    "SHRIRAMFIN.NS", "SUNPHARMA.NS", "TATACONSUM.NS", "TATASTEEL.NS", "TCS.NS",
    "TECHM.NS", "TITAN.NS", "TMPV.NS", "TRENT.NS", "ULTRACEMCO.NS",
]

# --- Mid cap: liquid NIFTY Midcap selection (offline fallback) ------------
MIDCAP: List[str] = [
    "ASHOKLEY.NS", "AUROPHARMA.NS", "BALKRISIND.NS", "BANKBARODA.NS", "BHARATFORG.NS",
    "BIOCON.NS", "CANBK.NS", "COFORGE.NS", "CUMMINSIND.NS", "FEDERALBNK.NS",
    "GODREJPROP.NS", "HINDPETRO.NS", "IDFCFIRSTB.NS", "INDHOTEL.NS", "JUBLFOOD.NS",
    "LICHSGFIN.NS", "LUPIN.NS", "MPHASIS.NS", "MRF.NS", "OBEROIRLTY.NS",
    "PAGEIND.NS", "PERSISTENT.NS", "PIIND.NS", "PNB.NS", "POLYCAB.NS",
    "SAIL.NS", "SRF.NS", "TATACOMM.NS", "TVSMOTOR.NS", "VOLTAS.NS",
]

# --- Small cap: liquid small caps (offline fallback) ----------------------
SMALLCAP: List[str] = [
    "BEML.NS", "BSOFT.NS", "CDSL.NS", "CENTRALBK.NS", "COCHINSHIP.NS",
    "ENGINERSIN.NS", "GMRAIRPORT.NS", "HFCL.NS", "IDEA.NS", "IEX.NS",
    "IOB.NS", "IRCTC.NS", "IRFC.NS", "KFINTECH.NS", "KIRLOSENG.NS",
    "KPITTECH.NS", "MAHABANK.NS", "MAZDOCK.NS", "NBCC.NS", "NHPC.NS",
    "RITES.NS", "RVNL.NS", "SJVN.NS", "SUZLON.NS", "TATAINVEST.NS",
    "TATATECH.NS", "TRIDENT.NS", "UCOBANK.NS", "YESBANK.NS",
]

SEGMENTS: Dict[str, List[str]] = {
    "largecap": LARGECAP,
    "midcap": MIDCAP,
    "smallcap": SMALLCAP,
}

_CATALOG_CACHE: Optional[pd.DataFrame] = None


def normalize_symbol(sym: str) -> str:
    """Normalize user input like ``reliance`` -> ``RELIANCE.NS``."""
    s = str(sym).strip().upper()
    if not s:
        return ""
    if "." not in s:
        s = f"{s}.NS"
    return s


def refresh_nse_universe(timeout: int = 15) -> pd.DataFrame:
    """Download the full active NSE EQ equity list + index tags from NSE archives."""
    import requests

    def _fetch_csv(url: str) -> pd.DataFrame:
        resp = requests.get(url, headers=_NSE_HEADERS, timeout=timeout)
        resp.raise_for_status()
        df = pd.read_csv(io.StringIO(resp.text))
        df.columns = [c.strip() for c in df.columns]
        return df

    eq = _fetch_csv(_URL_EQUITY_L)
    eq = eq[eq["SERIES"].astype(str).str.strip() == "EQ"].copy()
    eq["raw_sym"] = eq["SYMBOL"].astype(str).str.strip().str.upper()
    eq["name"] = eq["NAME OF COMPANY"].astype(str).str.strip()

    nifty50_syms: set = set()
    nifty500_syms: set = set()
    industry_map: Dict[str, str] = {}

    try:
        n50 = _fetch_csv(_URL_NIFTY50)
        nifty50_syms = set(n50["Symbol"].astype(str).str.strip().str.upper())
        for _, r in n50.iterrows():
            industry_map[str(r["Symbol"]).strip().upper()] = str(r.get("Industry", "")).strip()
    except Exception as exc:
        log.warning("NIFTY 50 fetch failed: %s", exc)

    try:
        n500 = _fetch_csv(_URL_NIFTY500)
        nifty500_syms = set(n500["Symbol"].astype(str).str.strip().str.upper())
        for _, r in n500.iterrows():
            s = str(r["Symbol"]).strip().upper()
            industry_map.setdefault(s, str(r.get("Industry", "")).strip())
    except Exception as exc:
        log.warning("NIFTY 500 fetch failed: %s", exc)

    def _seg(sym: str) -> str:
        if sym in nifty50_syms:
            return "nifty50"
        if sym in nifty500_syms:
            return "nifty500"
        return "nse_eq"

    out = pd.DataFrame({
        "symbol": eq["raw_sym"] + ".NS",
        "name": eq["name"],
        "segment": eq["raw_sym"].map(_seg),
        "industry": eq["raw_sym"].map(lambda s: industry_map.get(s, "")),
    })
    # Sort so NIFTY 50 come first, then NIFTY 500, then remaining NSE EQ alphabetically.
    order = {"nifty50": 0, "nifty500": 1, "nse_eq": 2}
    out["_ord"] = out["segment"].map(order)
    out = out.sort_values(["_ord", "symbol"]).drop(columns="_ord").drop_duplicates("symbol")
    out = out.reset_index(drop=True)

    NSE_CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(NSE_CATALOG_PATH, index=False)

    global _CATALOG_CACHE
    _CATALOG_CACHE = out
    return out


def _fallback_catalog() -> pd.DataFrame:
    rows = []
    seen = set()
    for seg_tag, syms in [("nifty50", LARGECAP), ("nifty500", MIDCAP + SMALLCAP)]:
        for s in syms:
            if s not in seen:
                seen.add(s)
                rows.append({"symbol": s, "name": s.replace(".NS", ""),
                             "segment": seg_tag, "industry": ""})
    return pd.DataFrame(rows)


def load_nse_catalog() -> pd.DataFrame:
    """Return DataFrame(symbol, name, segment, industry) for all NSE equities."""
    global _CATALOG_CACHE
    if _CATALOG_CACHE is not None and not _CATALOG_CACHE.empty:
        return _CATALOG_CACHE

    if NSE_CATALOG_PATH.exists():
        try:
            df = pd.read_csv(NSE_CATALOG_PATH).fillna("")
            if not df.empty and "symbol" in df.columns:
                _CATALOG_CACHE = df
                return df
        except Exception as exc:
            log.warning("Failed to read %s: %s", NSE_CATALOG_PATH, exc)

    _CATALOG_CACHE = _fallback_catalog()
    return _CATALOG_CACHE


def symbol_meta() -> Dict[str, Tuple[str, str]]:
    """Map ``SYMBOL.NS`` -> ``(company_name, industry)``."""
    cat = load_nse_catalog()
    return dict(zip(cat["symbol"], zip(cat["name"], cat["industry"])))


def catalog_counts() -> Dict[str, int]:
    """Symbol counts per scope for display in the UI."""
    cat = load_nse_catalog()
    n50 = int((cat["segment"] == "nifty50").sum())
    n500 = int(cat["segment"].isin(["nifty50", "nifty500"]).sum())
    return {"nifty50": n50, "nifty500": n500, "all_nse": len(cat)}


def get_universe(segments: List[str], custom: List[str] = None,
                 max_symbols: int = None) -> List[str]:
    """Build a de-duplicated symbol list from requested segments / full NSE catalog.

    Supported segments: ``nifty50``, ``nifty500``, ``all_nse``,
    ``largecap``, ``midcap``, ``smallcap``.
    """
    symbols: List[str] = []
    cat: Optional[pd.DataFrame] = None

    for seg in segments or []:
        key = str(seg).strip().lower()
        if key in ("nifty50", "nifty500", "all_nse"):
            if cat is None:
                cat = load_nse_catalog()
            if key == "nifty50":
                symbols.extend(cat.loc[cat["segment"] == "nifty50", "symbol"].tolist())
            elif key == "nifty500":
                symbols.extend(cat.loc[cat["segment"].isin(["nifty50", "nifty500"]), "symbol"].tolist())
            else:
                symbols.extend(cat["symbol"].tolist())
        elif key in SEGMENTS:
            symbols.extend(SEGMENTS[key])

    if custom:
        for raw in custom:
            norm = normalize_symbol(raw)
            if norm:
                symbols.append(norm)

    seen = set()
    unique: List[str] = []
    for sym in symbols:
        if sym not in seen:
            seen.add(sym)
            unique.append(sym)

    if max_symbols is not None and max_symbols > 0:
        unique = unique[:max_symbols]
    return unique
