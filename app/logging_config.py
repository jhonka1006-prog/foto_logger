"""Rotating macOS-friendly application logging."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from app.paths import AppPaths


def configure_logging(paths: AppPaths, *, verbose: bool = False) -> logging.Logger:
    paths.ensure()
    logger = logging.getLogger("foto_logger")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    if any(getattr(handler, "_foto_logger", False) for handler in logger.handlers):
        return logger

    handler = RotatingFileHandler(
        paths.logs / "foto_logger.log",
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler._foto_logger = True  # type: ignore[attr-defined]
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(threadName)s] %(message)s")
    )
    logger.addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    logging.getLogger().addHandler(handler)
    return logger
