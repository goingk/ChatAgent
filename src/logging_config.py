"""Centralised logging setup for ChatAgent.

Usage::

    from src.logging_config import get_logger, setup_logging

    setup_logging()                         # once, early in main()
    logger = get_logger(__name__)
    logger.info("something happened")
"""

from __future__ import annotations

import logging
import os
import sys
from typing import ClassVar

import colorama

colorama.init(autoreset=True)


class _ColoredFormatter(logging.Formatter):
    """Timestamped formatter with colour-coded log levels (powered by colorama)."""

    _COLORS: ClassVar[dict[int, str]] = {
        logging.DEBUG: colorama.Fore.CYAN + colorama.Style.DIM,
        logging.INFO: colorama.Fore.GREEN,
        logging.WARNING: colorama.Fore.YELLOW,
        logging.ERROR: colorama.Fore.RED,
        logging.CRITICAL: colorama.Fore.RED + colorama.Style.BRIGHT,
    }
    _RESET: ClassVar[str] = colorama.Style.RESET_ALL

    def format(self, record: logging.LogRecord) -> str:
        colour = self._COLORS.get(record.levelno, "")
        record.levelname = f"{colour}{record.levelname}{self._RESET}"
        record.name = f"{colorama.Fore.MAGENTA}{record.name}{self._RESET}"
        return super().format(record)


_DEFAULT_FORMAT = "%(asctime)s [%(levelname)s] [%(name)s] %(message)s"
_DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_setup_done: bool = False


def setup_logging(level: int | str | None = None) -> None:
    """Configure the root logger with a single console handler.

    Called once early in the application.  Subsequent calls are no-ops.

    Parameters
    ----------
    level:
        Log level.  When *None* the ``LOG_LEVEL`` environment variable is
        consulted (default ``INFO``).
    """
    global _setup_done
    if _setup_done:
        return

    if level is None:
        level = os.getenv("LOG_LEVEL", "INFO").upper()
    root = logging.getLogger()
    root.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(_ColoredFormatter(_DEFAULT_FORMAT, _DEFAULT_DATE_FORMAT))

    # Prevent duplicate handlers when multiple modules import this.
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        root.addHandler(handler)

    _setup_done = True


def get_logger(name: str) -> logging.Logger:
    """Return a logger for *name* (typically ``__name__``).

    Convenience wrapper so every module doesn't need to ``import logging``.
    """
    return logging.getLogger(name)
