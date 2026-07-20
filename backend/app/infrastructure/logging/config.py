import logging
import sys

from app.infrastructure.config.settings import Settings
from app.infrastructure.logging.formatter import JSONFormatter

_TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(settings: Settings) -> None:
    """Configure the root logger once, at process startup.

    Every service (backend, worker) calls this before doing anything else so
    that log shape stays consistent across processes (03-arquitetura.md SS18).
    """
    root = logging.getLogger()
    root.setLevel(settings.log_level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        JSONFormatter() if settings.log_format == "json" else logging.Formatter(_TEXT_FORMAT)
    )

    root.handlers = [handler]
