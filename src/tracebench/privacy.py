"""Default redaction for trace attributes copied into reports."""

from __future__ import annotations

import re
from typing import Any

_SENSITIVE_KEY = re.compile(
    r"(?:^|[._-])(authorization|cookie|password|passwd|secret|token|api[_-]?key|"
    r"access[_-]?key|private[_-]?key|client[_-]?secret|email|phone|ssn)(?:$|[._-])",
    re.IGNORECASE,
)
_SECRET_VALUE = re.compile(
    r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+|"
    r"\bsk-(?:proj-)?[A-Za-z0-9_-]{8,}\b|"
    r"([?&](?:api_key|token|access_token|client_secret)=)[^&\s]+"
)
_URL_USERINFO = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^/?#@\s]*@")


def redact_text(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        prefix = match.group(1) or match.group(2) or ""
        return f"{prefix}[REDACTED]"

    value = _SECRET_VALUE.sub(replace, value)
    value = _URL_USERINFO.sub(r"\1[REDACTED]@", value)
    return re.sub(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", "[REDACTED EMAIL]", value, flags=re.I)


def redact(value: Any, key: str = "", redact_keys: tuple[str, ...] = ()) -> Any:
    if _SENSITIVE_KEY.search(key) or key.casefold() in {item.casefold() for item in redact_keys}:
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(k): redact(v, str(k), redact_keys) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(item, key, redact_keys) for item in value]
    if isinstance(value, tuple):
        return [redact(item, key, redact_keys) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
