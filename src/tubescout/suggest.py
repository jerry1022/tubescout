"""Parse public YouTube/Google autocomplete payloads."""

from __future__ import annotations

import json
from typing import Any


class SuggestParseError(ValueError):
    """Raised when the suggest endpoint returns an unexpected payload."""


def parse_suggest_payload(raw: bytes | str) -> list[str]:
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    stripped = text.strip()
    if not stripped:
        return []
    if not stripped.startswith("[") and "(" in stripped and stripped.endswith(")"):
        start = stripped.find("(")
        end = stripped.rfind(")")
        stripped = stripped[start + 1 : end]
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise SuggestParseError("YouTube suggest returned invalid JSON.") from exc
    return _extract_suggestions(payload)


def _extract_suggestions(payload: Any) -> list[str]:
    items: Any
    if isinstance(payload, list) and len(payload) >= 2:
        items = payload[1]
    elif isinstance(payload, dict):
        items = payload.get("suggestions") or payload.get("items") or []
    else:
        raise SuggestParseError("YouTube suggest returned an unexpected payload.")
    suggestions: list[str] = []
    seen: set[str] = set()
    if not isinstance(items, list):
        return suggestions
    for item in items:
        value = _suggestion_text(item)
        if not value or value in seen:
            continue
        seen.add(value)
        suggestions.append(value)
    return suggestions


def _suggestion_text(item: Any) -> str | None:
    if isinstance(item, str):
        cleaned = item.strip()
        return cleaned or None
    if isinstance(item, (list, tuple)) and item:
        return _suggestion_text(item[0])
    if isinstance(item, dict):
        for key in ("suggestion", "value", "query", "q"):
            if key in item:
                return _suggestion_text(item[key])
    return None
