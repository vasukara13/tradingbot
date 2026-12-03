"""Small logging helper so every module logs consistently."""
from __future__ import annotations

import logging

_CONFIGURED = False


def get_logger(name: str = "tradingbot") -> logging.Logger:
    """Return a configured logger (idempotent)."""
    global _CONFIGURED
    if not _CONFIGURED:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        _CONFIGURED = True
    return logging.getLogger(name)
