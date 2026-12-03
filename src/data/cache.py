"""Safe on-disk CSV cache for downloaded market data with TTL and auto-pruning."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import pandas as pd

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache"
_PRUNED = False


def _safe_key(key: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in key)


def _path_for(key: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{_safe_key(key)}.csv"


def prune_stale(max_age_days: float = 7.0) -> int:
    """Delete expired cache files (CSV and legacy PKL) older than ``max_age_days``."""
    if not CACHE_DIR.exists():
        return 0
    cutoff = time.time() - max_age_days * 86400.0
    removed = 0
    for ext in ("*.csv", "*.pkl"):
        for path in CACHE_DIR.glob(ext):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                pass
    return removed


def load(key: str, ttl_minutes: float) -> Optional[pd.DataFrame]:
    """Return the cached DataFrame if it exists and is fresh, else None."""
    path = _path_for(key)
    if not path.exists():
        return None
    if ttl_minutes and ttl_minutes > 0:
        age_minutes = (time.time() - path.stat().st_mtime) / 60.0
        if age_minutes > ttl_minutes:
            return None
    try:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        return df if not df.empty else None
    except Exception:
        return None


def save(key: str, df: pd.DataFrame) -> None:
    """Persist a DataFrame to the cache as CSV (best effort)."""
    global _PRUNED
    if not _PRUNED:
        _PRUNED = True
        prune_stale()
    try:
        df.to_csv(_path_for(key))
    except Exception:
        pass
