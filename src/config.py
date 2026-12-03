"""Typed configuration loading from ``config.yaml``."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict, fields
from pathlib import Path
from typing import Any, Dict, List

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


@dataclass
class DataConfig:
    provider: str = "yfinance"
    interval: str = "1d"
    lookback_days: int = 730
    cache_ttl_minutes: int = 30


@dataclass
class UniverseConfig:
    segments: List[str] = field(default_factory=lambda: ["largecap"])
    custom: List[str] = field(default_factory=list)
    max_symbols: int = 30


@dataclass
class StrategyConfig:
    name: str = "ensemble"
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 1.0
    stop_loss_pct: float = 5.0
    target_pct: float = 10.0
    trailing_stop_pct: float = 0.0
    max_positions: int = 10
    max_alloc_pct: float = 20.0
    daily_loss_limit_pct: float = 5.0


@dataclass
class CostConfig:
    segment: str = "delivery"      # delivery | intraday
    slippage_bps: float = 5.0
    brokerage_per_order: float = 20.0


@dataclass
class TradingConfig:
    style: str = "swing"           # swing | intraday


# Recommended defaults per trading style (single source of truth for UI + engine).
STYLE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "swing": {
        "interval": "1d",
        "lookback_days": 365,
        "strategy": "swing",
        "cost_segment": "delivery",
        "stop_loss_pct": 4.5,
        "target_pct": 10.0,
        "trailing_stop_pct": 5.0,
    },
    "intraday": {
        "interval": "15m",
        "lookback_days": 15,
        "strategy": "intraday",
        "cost_segment": "intraday",
        "stop_loss_pct": 1.0,
        "target_pct": 2.4,
        "trailing_stop_pct": 1.2,
    },
}


def apply_style_defaults(cfg: "Config", style: str) -> "Config":
    """Update style-linked settings (interval, lookback, strategy, costs, stops)."""
    key = "intraday" if str(style).lower() == "intraday" else "swing"
    d = STYLE_DEFAULTS[key]
    cfg.trading.style = key
    cfg.data.interval = d["interval"]
    cfg.data.lookback_days = d["lookback_days"]
    cfg.strategy.name = d["strategy"]
    cfg.costs.segment = d["cost_segment"]
    cfg.risk.stop_loss_pct = d["stop_loss_pct"]
    cfg.risk.target_pct = d["target_pct"]
    cfg.risk.trailing_stop_pct = d["trailing_stop_pct"]
    return cfg


def save_config(cfg: "Config", path: str = None) -> Path:
    """Persist configuration to YAML."""
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    with open(cfg_path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(cfg.to_dict(), fh, sort_keys=False)
    return cfg_path


@dataclass
class Config:
    capital: float = 100000.0
    currency: str = "INR"
    data: DataConfig = field(default_factory=DataConfig)
    universe: UniverseConfig = field(default_factory=UniverseConfig)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    costs: CostConfig = field(default_factory=CostConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _section(raw: Dict[str, Any], key: str, cls) -> Dict[str, Any]:
    value = raw.get(key) or {}
    if not isinstance(value, dict):
        return {}
    allowed = {f.name for f in fields(cls)}
    return {k: v for k, v in value.items() if k in allowed}


def load_config(path: str = None) -> Config:
    """Load configuration from YAML, falling back to dataclass defaults."""
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    raw: Dict[str, Any] = {}
    if cfg_path.exists():
        with open(cfg_path, "r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh) or {}

    return Config(
        capital=float(raw.get("capital", 100000.0)),
        currency=str(raw.get("currency", "INR")),
        data=DataConfig(**_section(raw, "data", DataConfig)),
        universe=UniverseConfig(**_section(raw, "universe", UniverseConfig)),
        strategy=StrategyConfig(**_section(raw, "strategy", StrategyConfig)),
        risk=RiskConfig(**_section(raw, "risk", RiskConfig)),
        costs=CostConfig(**_section(raw, "costs", CostConfig)),
        trading=TradingConfig(**_section(raw, "trading", TradingConfig)),
    )
