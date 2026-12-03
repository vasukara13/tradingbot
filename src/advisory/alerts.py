"""Format advisory recommendations as human-readable alert text."""
from __future__ import annotations

from typing import List

from .advisor import AdvisoryResult, Recommendation


def _line(rec: Recommendation) -> str:
    tag = " [NEW]" if rec.fresh else ""
    sym = rec.symbol.replace(".NS", "")
    conf = f"{rec.confidence_pct}%" if rec.confidence_pct else f"{rec.confidence:.0%}"
    profit_part = (
        f" | Est. Profit Rs.{rec.expected_profit:,.0f} (+{rec.expected_profit_pct:.1f}%)"
        f" | R:R 1:{rec.risk_reward:.1f}"
        if rec.action == "BUY" and rec.expected_profit > 0 else ""
    )
    return (f"{rec.action}{tag} {sym} ({rec.style.upper()}) x{rec.quantity} "
            f"@ Rs.{rec.price:,.2f} (invest Rs.{rec.investment:,.0f}) "
            f"| SL Rs.{rec.stop_loss:,.2f} | Target Rs.{rec.target:,.2f}"
            f"{profit_part} | Confidence {conf}\n"
            f"    Why: {rec.rationale}")


def format_recommendations(result: AdvisoryResult, top_n: int = 10) -> str:
    """Return a plain-text digest of the top BUY and any SELL alerts."""
    lines: List[str] = []
    if result.sells:
        lines.append("=== EXIT / SELL ALERTS ===")
        lines.extend(_line(r) for r in result.sells)
        lines.append("")
    lines.append(f"=== TOP {result.style.upper()} BUY IDEAS ===")
    if result.buys:
        lines.extend(_line(r) for r in result.buys[:top_n])
    else:
        lines.append("No high-conviction setups right now. Staying in cash is valid.")
    lines.append("")
    lines.append("NOTE: Alerts only - not investment advice. Verify levels before placing "
                 "orders with your broker. Markets carry risk; size responsibly.")
    return "\n".join(lines)
