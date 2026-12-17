"""Strict JSON decoding helpers for user-provided suites and trace exports."""

from __future__ import annotations


class DuplicateJSONKeyError(ValueError):
    def __init__(self, key: str):
        self.key = key
        super().__init__(f"duplicate JSON key: {key}")


MAX_JSON_DEPTH = 128


class JSONNestingError(ValueError):
    """Raised when user-supplied JSON exceeds the supported nesting depth."""


def check_json_nesting(text: str) -> None:
    """Reject deeply nested JSON before the interpreter's parser handles it."""
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise JSONNestingError(
                    f"JSON nesting exceeds the {MAX_JSON_DEPTH}-level limit"
                )
        elif char in "]}" and depth:
            depth -= 1


def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateJSONKeyError(key)
        result[key] = value
    return result
