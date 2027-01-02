"""Parse public YouTube caption payloads into timestamped segments."""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from typing import Any

from tubescout.models import TranscriptSegment

PREFERRED_FORMATS = ("json3", "srv3", "srv1", "srv2", "vtt", "ttml", "srt")
VTT_TS_RE = re.compile(
    r"(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})\s+-->\s+(?:(\d{2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)
TAG_RE = re.compile(r"<[^>]+>")
FORBIDDEN_XML_RE = re.compile(rb"<!DOCTYPE|<!ENTITY", re.IGNORECASE)


class CaptionParseError(ValueError):
    """Raised when a caption payload cannot be parsed."""


def choose_caption_format(tracks: list[dict[str, Any]]) -> dict[str, Any] | None:
    by_ext = {str(item.get("ext") or "").lower(): item for item in tracks if item}
    for ext in PREFERRED_FORMATS:
        item = by_ext.get(ext)
        if item and (item.get("url") or item.get("data")):
            return item
    for item in tracks:
        if item and (item.get("url") or item.get("data")):
            return item
    return None


def parse_caption_payload(raw: bytes | str, source_format: str | None = None) -> list[TranscriptSegment]:
    if isinstance(raw, str):
        payload = raw.encode("utf-8")
        text = raw
    else:
        payload = raw
        text = raw.decode("utf-8", "replace")
    fmt = (source_format or _sniff_format(text)).lower()
    if fmt == "json3" or (fmt in {"", "json"} and text.lstrip().startswith("{")):
        return _parse_json3(text)
    if fmt in {"srv1", "srv2", "srv3", "ttml"} or text.lstrip().startswith("<"):
        return _parse_xml_captions(payload)
    return _parse_vtt_or_srt(text)


def segments_to_text(segments: list[TranscriptSegment]) -> str:
    lines = [segment.text.strip() for segment in segments if segment.text.strip()]
    return "\n".join(lines).strip()


def format_timestamp(seconds: float) -> str:
    millis_total = max(0, int(round(float(seconds) * 1000)))
    hours, remainder = divmod(millis_total, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def _sniff_format(text: str) -> str:
    stripped = text.lstrip()
    if stripped.startswith("{"):
        return "json3"
    if stripped.startswith("<"):
        return "srv3"
    if stripped.upper().startswith("WEBVTT"):
        return "vtt"
    return "srt"


def _parse_json3(text: str) -> list[TranscriptSegment]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CaptionParseError("Caption JSON3 payload is invalid.") from exc
    if not isinstance(payload, dict):
        raise CaptionParseError("Caption JSON3 payload is invalid.")
    segments: list[TranscriptSegment] = []
    for event in payload.get("events") or []:
        if not isinstance(event, dict):
            continue
        pieces = event.get("segs") or []
        if not pieces:
            continue
        raw_text = "".join(str(piece.get("utf8") or "") for piece in pieces if isinstance(piece, dict))
        cleaned = _clean_caption_text(raw_text)
        if not cleaned:
            continue
        start_ms = _safe_float(event.get("tStartMs")) or 0.0
        duration_ms = _safe_float(event.get("dDurationMs"))
        start = start_ms / 1000.0
        end = start + (duration_ms / 1000.0) if duration_ms is not None else None
        segments.append(TranscriptSegment(start_seconds=start, end_seconds=end, text=cleaned))
    return segments


def _parse_xml_captions(payload: bytes) -> list[TranscriptSegment]:
    if FORBIDDEN_XML_RE.search(payload[:4096]):
        raise CaptionParseError("Caption XML contains a forbidden DTD.")
    try:
        root = ET.fromstring(payload)  # noqa: S314 - DTDs are rejected before parsing
    except ET.ParseError as exc:
        raise CaptionParseError("Caption XML payload is invalid.") from exc
    segments: list[TranscriptSegment] = []
    for element in root.iter():
        tag = element.tag.split("}")[-1].lower()
        if tag not in {"text", "p"}:
            continue
        cleaned = _clean_caption_text("".join(element.itertext()))
        if not cleaned:
            continue
        if tag == "text":
            start = _safe_float(element.attrib.get("start")) or 0.0
            duration = _safe_float(element.attrib.get("dur"))
            end = start + duration if duration is not None else None
        else:
            start_ms = _safe_float(element.attrib.get("t")) or 0.0
            duration_ms = _safe_float(element.attrib.get("d"))
            start = start_ms / 1000.0
            end = start + (duration_ms / 1000.0) if duration_ms is not None else None
        segments.append(TranscriptSegment(start_seconds=start, end_seconds=end, text=cleaned))
    return segments


def _parse_vtt_or_srt(text: str) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n"))
    for block in blocks:
        lines = [line.strip("\ufeff") for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        if lines[0].upper().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        ts_index = next((idx for idx, line in enumerate(lines) if "-->" in line), None)
        if ts_index is None:
            continue
        match = VTT_TS_RE.search(lines[ts_index])
        if not match:
            continue
        start = _timestamp_groups(match.group(1), match.group(2), match.group(3), match.group(4))
        end = _timestamp_groups(match.group(5), match.group(6), match.group(7), match.group(8))
        cleaned = _clean_caption_text(" ".join(lines[ts_index + 1 :]))
        if cleaned:
            segments.append(TranscriptSegment(start_seconds=start, end_seconds=end, text=cleaned))
    return segments


def _timestamp_groups(hours: str | None, minutes: str, seconds: str, millis: str) -> float:
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000.0


def _clean_caption_text(value: str) -> str:
    unescaped = html.unescape(value or "")
    without_tags = TAG_RE.sub("", unescaped)
    return re.sub(r"\s+", " ", without_tags).strip()


def _safe_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
