"""Default redaction for trace attributes copied into reports."""

from __future__ import annotations

import re
from fnmatch import fnmatchcase
from typing import Any

_SENSITIVE_KEY = re.compile(
    r"(?:^|[._-])(authorization|cookie|password|passwd|secret|token|api[_-]?key|"
    r"access[_-]?key|private[_-]?key|client[_-]?secret|email|phone|ssn)(?:$|[._-])",
    re.IGNORECASE,
)
# OpenTelemetry GenAI content attributes can contain prompts, completions,
# tool payloads, retrieval content, or references to externally stored content.
# Match exact semantic-convention names so useful metadata such as token counts
# and operation names remains available in reports.
_SENSITIVE_GENAI_CONTENT_KEYS = frozenset({
    "final_response",
    "response.output",
    "gen_ai.response.output",
    "gen_ai.system_instructions",
    "gen_ai.system_instructions_ref",
    "gen_ai.input.messages",
    "gen_ai.input.messages_ref",
    "gen_ai.output.messages",
    "gen_ai.output.messages_ref",
    "gen_ai.tool.definitions",
    "gen_ai.tool.definitions_ref",
    "gen_ai.tool.call.arguments",
    "gen_ai.tool.call.result",
    "tool.arguments",
    "tool.result",
    "gen_ai.retrieval.query.text",
    "gen_ai.retrieval.documents",
    "gen_ai.retrieval.documents_ref",
    "gen_ai.prompt.variables",
    "gen_ai.memory.query.text",
    "gen_ai.memory.records",
    "gen_ai.event.content",
})
_BEARER_VALUE = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]+")
_US_SSN_VALUE = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?!\d)")
_CARD_NUMBER_VALUE = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_PREFIXED_SECRET = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:"
    r"github_pat_[A-Za-z0-9_]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,}|"
    r"hf_[A-Za-z0-9]{20,}|"
    r"ya29\.[0-9A-Za-z_-]{20,}|"
    r"AIza[0-9A-Za-z_-]{30,}|"
    r"AKIA[0-9A-Z]{16}|"
    r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{8,}|"
    r"sk-(?:proj-)?[A-Za-z0-9_-]{8,}"
    r")(?![A-Za-z0-9])"
)
_QUERY_SECRET_VALUE = re.compile(
    r"(?i)([?&](?:api_key|token|access_token|client_secret)=)[^&\s]+"
)
_URL_USERINFO = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^/?#@\s]*@")


def redact_text(value: str) -> str:
    value = _BEARER_VALUE.sub(r"\1[REDACTED]", value)
    value = _US_SSN_VALUE.sub("[REDACTED SSN]", value)
    value = _CARD_NUMBER_VALUE.sub(_redact_card_number, value)
    value = _PREFIXED_SECRET.sub("[REDACTED]", value)
    value = _QUERY_SECRET_VALUE.sub(r"\1[REDACTED]", value)
    value = _URL_USERINFO.sub(r"\1[REDACTED]@", value)
    return re.sub(
        r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
        "[REDACTED EMAIL]",
        value,
        flags=re.IGNORECASE,
    )


def _sensitive_key(key: str) -> bool:
    folded_key = key.casefold()
    if any(
        folded_key == sensitive_key or folded_key.startswith(f"{sensitive_key}.")
        for sensitive_key in _SENSITIVE_GENAI_CONTENT_KEYS
    ):
        return True
    # Normalize camelCase and acronym boundaries so common OTLP names such as
    # userEmail, phoneNumber, and HTTPAuthorizationHeader match the key rules.
    normalized = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", key)
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", normalized)
    return bool(_SENSITIVE_KEY.search(normalized))


def _redact_card_number(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group())
    checksum = 0
    for index, character in enumerate(reversed(digits)):
        digit = int(character)
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return "[REDACTED CARD]" if checksum % 10 == 0 else match.group()


def _matches_redact_key(key: str, redact_keys: tuple[str, ...]) -> bool:
    folded_key = key.casefold()
    return any(fnmatchcase(folded_key, pattern.casefold()) for pattern in redact_keys)


def redact(value: Any, key: str = "", redact_keys: tuple[str, ...] = ()) -> Any:
    if _sensitive_key(key) or _matches_redact_key(key, redact_keys):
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
