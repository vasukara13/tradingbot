"""Performance metrics computed from an equity curve and/or trade list."""
from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

# Approximate number of bars per year for annualizing metrics.
PERIODS_PER_YEAR = {
    "1d": 252,
    "1h": 252 * 7,
    "30m": 252 * 13,
    "15m": 252 * 25,
    "5m": 252 * 75,
    "1m": 252 * 375,
}


def periods_per_year(interval: str) -> int:
    return PERIODS_PER_YEAR.get(interval, 252)


def max_drawdown(equity: pd.Series) -> float:
    """Maximum peak-to-trough drawdown as a negative percentage."""
    if equity is None or len(equity) == 0:
        return 0.0
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    return float(drawdown.min() * 100.0)


def compute_metrics(equity: pd.Series, returns: Optional[pd.Series] = None,
                    trades: Optional[List[dict]] = None,
                    ppy: int = 252) -> Dict[str, float]:
    """Return a dict of headline performance metrics."""
    metrics: Dict[str, float] = {}
    if equity is None or len(equity) < 2:
        return {"total_return_pct": 0.0, "cagr_pct": 0.0, "sharpe": 0.0,
                "sortino": 0.0, "max_drawdown_pct": 0.0, "volatility_pct": 0.0,
                "win_rate_pct": 0.0, "profit_factor": 0.0, "num_trades": 0,
                "final_equity": float(equity.iloc[-1]) if len(equity) else 0.0}

    if returns is None:
        returns = equity.pct_change().fillna(0.0)

    initial = float(equity.iloc[0])
    final = float(equity.iloc[-1])
    total_return = (final / initial - 1.0) * 100.0 if initial else 0.0

    n = len(equity)
    years = max(n / ppy, 1e-9)
    if initial > 0 and final > 0 and years >= 0.05:
        try:
            cagr = ((final / initial) ** (1.0 / years) - 1.0) * 100.0
            if not np.isfinite(cagr):
                cagr = 0.0
        except OverflowError:
            cagr = 0.0
    else:
        cagr = 0.0

    mean_r = returns.mean()
    std_r = returns.std(ddof=0)
    sharpe = (mean_r / std_r * np.sqrt(ppy)) if std_r > 0 else 0.0

    downside = returns[returns < 0]
    dstd = downside.std(ddof=0)
    sortino = (mean_r / dstd * np.sqrt(ppy)) if dstd > 0 else 0.0

    vol = std_r * np.sqrt(ppy) * 100.0

    win_rate = 0.0
    profit_factor = 0.0
    num_trades = 0
    if trades:
        num_trades = len(trades)
        wins = [t["pnl"] for t in trades if t.get("pnl", 0) > 0]
        losses = [t["pnl"] for t in trades if t.get("pnl", 0) < 0]
        win_rate = (len(wins) / num_trades * 100.0) if num_trades else 0.0
        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        if gross_loss > 0:
            profit_factor = gross_profit / gross_loss
        elif gross_profit > 0:
            profit_factor = float("inf")

    metrics.update({
        "total_return_pct": round(total_return, 2),
        "cagr_pct": round(cagr, 2),
        "sharpe": round(float(sharpe), 2),
        "sortino": round(float(sortino), 2),
        "max_drawdown_pct": round(max_drawdown(equity), 2),
        "volatility_pct": round(float(vol), 2),
        "win_rate_pct": round(win_rate, 2),
        "profit_factor": round(profit_factor, 2) if profit_factor != float("inf") else float("inf"),
        "num_trades": num_trades,
        "final_equity": round(final, 2),
    })
    return metrics
