"""Structured logging with request-id correlation and secret redaction."""
import json
import logging
import re
import sys
from contextvars import ContextVar

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")
_SECRET = re.compile(r"(?i)(password|token|secret|api[_-]?key|authorization)(\"?\s*[:=]\s*\"?)([^\s\",}]+)")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = _SECRET.sub(r"\1\2***", record.getMessage())
        payload = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name,
                   "request_id": request_id_ctx.get(), "msg": msg}
        if record.exc_info:
            payload["exc"] = _SECRET.sub(r"\1\2***", self.formatException(record.exc_info))
        return json.dumps(payload)


def configure_logging(level: str = "INFO", json_logs: bool = True) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if json_logs else logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
