"""
Minimal logging setup shared by local dev and AWS Lambda.

Locally there are no handlers on the root logger, so basicConfig adds one that
writes to stderr. On Lambda the runtime has already attached its own handler to
the root logger (which forwards to CloudWatch), so basicConfig is a no-op there.
Either way, the level on the "app" logger is set explicitly, so INFO and above
from every ``app.*`` module logger reaches whichever handler the root has.
"""
import logging
import os

APP_LOGGER_NAME = "app"


def configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger(APP_LOGGER_NAME).setLevel(level)

    # httpx logs every request URL at INFO, and Stack Exchange URLs carry our API key.
    logging.getLogger("httpx").setLevel(logging.WARNING)
