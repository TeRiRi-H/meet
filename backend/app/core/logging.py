import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

REDACTED = "***REDACTED***"

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

_SENSITIVE_KEY_RE = re.compile(
    r"(token|secret|cookie|password|authorization|budget|origin_coord|"
    r"origin_label|private_note|api_key|recovery_code)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:key|api_key|token|secret)=)[^&\s\"']+", re.IGNORECASE
)
_COORD_PAIR_RE = re.compile(
    r"\b1[0-3]\d\.\d{4,}(?:\s*,\s*|%2C)[1-5]\d\.\d{4,}\b", re.IGNORECASE
)

_STANDARD_RECORD_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys())


def _sanitize_value(key: str | None, value: Any) -> Any:
    if key and _SENSITIVE_KEY_RE.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {k: _sanitize_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(key, item) for item in value]
    if isinstance(value, tuple):
        return tuple(_sanitize_value(key, item) for item in value)
    if isinstance(value, str):
        masked = _BEARER_RE.sub(f"Bearer {REDACTED}", value)
        masked = _QUERY_SECRET_RE.sub(rf"\1{REDACTED}", masked)
        return _COORD_PAIR_RE.sub(REDACTED, masked)
    return value


class SensitiveDataFilter(logging.Filter):
    """Scrubs tokens, coordinates, budgets, and private notes before log emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _sanitize_value(None, record.msg)
        if isinstance(record.args, dict):
            record.args = _sanitize_value(None, record.args)
        elif isinstance(record.args, tuple):
            record.args = tuple(_sanitize_value(None, arg) for arg in record.args)
        for attr in list(record.__dict__.keys()):
            if attr not in _STANDARD_RECORD_ATTRS:
                record.__dict__[attr] = _sanitize_value(attr, record.__dict__[attr])
        return True


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line UTF-8 JSON with request tracing metadata."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        req_id = request_id_ctx.get()
        if req_id:
            payload["request_id"] = req_id
        for attr, value in record.__dict__.items():
            if attr in _STANDARD_RECORD_ATTRS or attr in ("message", "asctime"):
                continue
            payload[attr] = _sanitize_value(attr, value)
        if record.exc_info:
            payload["exc_info"] = _sanitize_value(None, self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    handler.addFilter(SensitiveDataFilter())
    root.handlers = [handler]
    # Suppress httpx/httpcore INFO request logs that include raw query strings.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
