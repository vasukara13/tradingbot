"""Vectorized, no-lookahead backtesting engine.

Signals are shifted one bar forward before being applied (you can only trade on
information available at the *previous* close), and per-trade transaction costs
(brokerage + slippage) are deducted whenever the target position changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .metrics import compute_metrics, periods_per_year
from ..strategies.base import Strategy


@dataclass
class BacktestResult:
    equity: pd.Series
    returns: pd.Series
    positions: pd.Series
    trades: List[dict] = field(default_factory=list)
    metrics: Dict[str, float] = field(default_factory=dict)
    initial_capital: float = 0.0
    symbol: str = ""
    strategy: str = ""


def _extract_trades(positions: pd.Series, close: pd.Series,
                    cost_per_unit: float) -> List[dict]:
    """Reconstruct round-trip trades from a shifted position series."""
    trades: List[dict] = []
    pos = positions.to_numpy()
    price = close.to_numpy()
    idx = positions.index

    entry_i: Optional[int] = None
    entry_dir = 0
    for i in range(len(pos)):
        cur = pos[i]
        prev = pos[i - 1] if i > 0 else 0.0
        if cur != prev:
            # Close an open trade.
            if entry_i is not None and entry_dir != 0:
                entry_px = price[entry_i]
                exit_px = price[i]
                gross = (exit_px - entry_px) / entry_px * entry_dir
                net = gross - 2 * cost_per_unit  # entry + exit costs
                trades.append({
                    "entry_time": idx[entry_i],
                    "exit_time": idx[i],
                    "entry_price": float(entry_px),
                    "exit_price": float(exit_px),
                    "direction": int(entry_dir),
                    "pnl": float(net),
                    "pnl_pct": float(net * 100.0),
                })
                entry_i = None
                entry_dir = 0
            # Open a new trade.
            if cur != 0.0:
                entry_i = i
                entry_dir = int(np.sign(cur))
    return trades


def run_backtest(df: pd.DataFrame, strategy: Strategy, initial_capital: float,
                 cost_bps: float = 0.0, slippage_bps: float = 5.0,
                 interval: str = "1d",
                 intraday_squareoff: bool = False) -> BacktestResult:
    """Backtest a single symbol with a strategy."""
    if df is None or len(df) < 3:
        empty = pd.Series(dtype=float)
        return BacktestResult(empty, empty, empty, [], {}, initial_capital,
                              strategy=strategy.name)

    close = df["close"]
    raw_positions = strategy.generate_positions(df).reindex(df.index).fillna(0.0)
    # No lookahead: act on the *next* bar after a signal appears.
    positions = raw_positions.shift(1).fillna(0.0)

    # For intraday backtests, square off before overnight gap (never hold across days).
    if (intraday_squareoff and isinstance(df.index, pd.DatetimeIndex)
            and df.index.normalize().duplicated().any()):
        days = pd.Series(df.index.normalize(), index=df.index)
        is_day_end = days != days.shift(-1)
        is_late = pd.Series(df.index.hour * 60 + df.index.minute >= 15 * 60 + 15,
                            index=df.index)
        positions = positions.where(~(is_day_end | is_late), 0.0)

    returns = close.pct_change().fillna(0.0)
    cost_per_unit = (cost_bps + slippage_bps) / 10000.0
    turnover = positions.diff().abs().fillna(positions.abs())

    strat_returns = positions * returns - turnover * cost_per_unit
    equity = (1.0 + strat_returns).cumprod() * initial_capital

    trades = _extract_trades(positions, close, cost_per_unit)
    metrics = compute_metrics(equity, strat_returns, trades,
                              ppy=periods_per_year(interval))

    return BacktestResult(
        equity=equity,
        returns=strat_returns,
        positions=positions,
        trades=trades,
        metrics=metrics,
        initial_capital=initial_capital,
        strategy=strategy.name,
    )


def run_backtest_universe(data: Dict[str, pd.DataFrame], strategy_factory,
                          initial_capital: float, cost_bps: float = 0.0,
                          slippage_bps: float = 5.0,
                          interval: str = "1d",
                          intraday_squareoff: bool = False) -> BacktestResult:
    """Equal-weight backtest across many symbols.

    ``strategy_factory`` is a zero-arg callable returning a fresh Strategy, so
    each symbol gets its own instance (strategies may hold per-symbol state).
    """
    symbols = [s for s, d in data.items() if d is not None and len(d) > 3]
    if not symbols:
        empty = pd.Series(dtype=float)
        return BacktestResult(empty, empty, empty, [], {}, initial_capital)

    per_symbol_capital = initial_capital / len(symbols)
    equities: List[pd.Series] = []
    all_trades: List[dict] = []
    for sym in symbols:
        res = run_backtest(data[sym], strategy_factory(), per_symbol_capital,
                           cost_bps, slippage_bps, interval,
                           intraday_squareoff=intraday_squareoff)
        equities.append(res.equity.rename(sym))
        for t in res.trades:
            t = dict(t)
            t["symbol"] = sym
            all_trades.append(t)

    # Align on the union of dates; carry each symbol's equity forward.
    combined = pd.concat(equities, axis=1).sort_index()
    combined = combined.ffill().fillna(per_symbol_capital)
    portfolio_equity = combined.sum(axis=1)
    portfolio_returns = portfolio_equity.pct_change().fillna(0.0)

    metrics = compute_metrics(portfolio_equity, portfolio_returns, all_trades,
                              ppy=periods_per_year(interval))
    return BacktestResult(
        equity=portfolio_equity,
        returns=portfolio_returns,
        positions=pd.Series(dtype=float),
        trades=all_trades,
        metrics=metrics,
        initial_capital=initial_capital,
        strategy=getattr(strategy_factory(), "name", "strategy"),
    )
