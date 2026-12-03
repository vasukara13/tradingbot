"""NSE market calendar helpers (IST timezone aware)."""
from __future__ import annotations

from datetime import datetime, time, date
from typing import Optional

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # pragma: no cover - fallback if tzdata missing
    from datetime import timezone, timedelta
    IST = timezone(timedelta(hours=5, minutes=30))

MARKET_OPEN = time(9, 15)
MARKET_CLOSE = time(15, 30)

# Major NSE equity market holidays (2026-2027). Extend each year from NSE circular.
NSE_HOLIDAYS = {
    # 2026
    date(2026, 1, 26),   # Republic Day
    date(2026, 3, 6),    # Holi
    date(2026, 3, 21),   # Eid
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 8, 15),   # Independence Day
    date(2026, 10, 2),   # Gandhi Jayanti
    date(2026, 11, 9),   # Diwali
    date(2026, 12, 25),  # Christmas
    # 2027
    date(2027, 1, 26),   # Republic Day
    date(2027, 3, 22),   # Holi
    date(2027, 3, 26),   # Good Friday
    date(2027, 4, 14),   # Ambedkar Jayanti
    date(2027, 5, 1),    # Maharashtra Day
    date(2027, 8, 15),   # Independence Day
    date(2027, 10, 2),   # Gandhi Jayanti
    date(2027, 10, 29),  # Diwali (approx)
    date(2027, 12, 25),  # Christmas
}


def now_ist() -> datetime:
    """Current time in IST."""
    return datetime.now(IST)


def is_trading_day(dt: Optional[datetime] = None) -> bool:
    """True if the given date is a weekday and not a known NSE holiday."""
    dt = dt or now_ist()
    if dt.weekday() >= 5:  # Sat/Sun
        return False
    return dt.date() not in NSE_HOLIDAYS


def is_market_open(dt: Optional[datetime] = None) -> bool:
    """True if the NSE cash market is currently open."""
    dt = dt or now_ist()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    if not is_trading_day(dt):
        return False
    return MARKET_OPEN <= dt.timetz().replace(tzinfo=None) <= MARKET_CLOSE


def market_status(dt: Optional[datetime] = None) -> str:
    """Human-readable market status string."""
    dt = dt or now_ist()
    if not is_trading_day(dt):
        return "CLOSED (holiday/weekend)"
    return "OPEN" if is_market_open(dt) else "CLOSED (outside 09:15-15:30 IST)"
