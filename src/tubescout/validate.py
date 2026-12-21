"""Strict YouTube target validation to prevent SSRF and extractor abuse."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, unquote, urlparse

HANDLE_RE = re.compile(r"^@[A-Za-z0-9._-]{3,30}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CUSTOM_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
SEARCH_QUERY_MAX = 200

ALLOWED_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.youtu.be",
    }
)

CHANNEL_TAB_SUFFIXES = frozenset(
    {"", "videos", "shorts", "streams", "featured", "about", "playlists", "community"}
)

TargetKind = Literal["handle", "channel_id", "channel_url", "video"]


class ValidationError(ValueError):
    """Raised when a user-supplied YouTube target is rejected."""


@dataclass(frozen=True)
class YoutubeTarget:
    kind: TargetKind
    raw: str
    canonical_url: str
    handle: str | None = None
    channel_id: str | None = None
    video_id: str | None = None


def validate_search_query(query: str) -> str:
    if query is None:
        raise ValidationError("Search query is required.")
    cleaned = query.strip()
    if not cleaned:
        raise ValidationError("Search query is required.")
    if len(cleaned) > SEARCH_QUERY_MAX:
        raise ValidationError(f"Search query must be at most {SEARCH_QUERY_MAX} characters.")
    if "\x00" in cleaned or "\n" in cleaned or "\r" in cleaned:
        raise ValidationError("Search query contains invalid control characters.")
    lowered = cleaned.lower()
    if lowered.startswith(("file:", "javascript:", "data:", "ftp:", "http://", "https://")):
        raise ValidationError("Search query must be keywords, not a URL or local path.")
    return cleaned


def validate_youtube_target(value: str) -> YoutubeTarget:
    """Accept only @handles, UC channel IDs, or HTTPS YouTube URLs."""
    if value is None:
        raise ValidationError("YouTube target is required.")
    raw = value.strip()
    if not raw:
        raise ValidationError("YouTube target is required.")
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValidationError("YouTube target contains invalid control characters.")

    if HANDLE_RE.fullmatch(raw):
        return YoutubeTarget(
            kind="handle",
            raw=raw,
            canonical_url=f"https://www.youtube.com/{raw}",
            handle=raw,
        )

    if CHANNEL_ID_RE.fullmatch(raw):
        return YoutubeTarget(
            kind="channel_id",
            raw=raw,
            canonical_url=f"https://www.youtube.com/channel/{raw}",
            channel_id=raw,
        )

    if "://" not in raw:
        raise ValidationError(
            "Target must be an @handle, a UC channel ID, or an https:// YouTube URL."
        )

    return _validate_youtube_url(raw)


def _validate_youtube_url(raw: str) -> YoutubeTarget:
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        raise ValidationError("Only https:// YouTube URLs are allowed.")
    if parsed.username or parsed.password:
        raise ValidationError("YouTube URLs must not include credentials.")
    if parsed.port not in (None, 443):
        raise ValidationError("YouTube URLs must use the default HTTPS port.")

    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in ALLOWED_HOSTS:
        raise ValidationError("URL host must be youtube.com or youtu.be.")

    path = unquote(parsed.path or "")
    if "\\" in path or ".." in path.split("/"):
        raise ValidationError("YouTube URL path is invalid.")

    if host in {"youtu.be", "www.youtu.be"}:
        video_id = path.strip("/")
        if not VIDEO_ID_RE.fullmatch(video_id):
            raise ValidationError("youtu.be URLs must contain a valid video ID.")
        return YoutubeTarget(
            kind="video",
            raw=raw,
            canonical_url=f"https://www.youtube.com/watch?v={video_id}",
            video_id=video_id,
        )

    segments = [segment for segment in path.split("/") if segment]
    if not segments:
        raise ValidationError("YouTube URL must include a channel or video path.")

    head = segments[0]

    if head == "watch":
        video_ids = parse_qs(parsed.query).get("v", [])
        if len(video_ids) != 1 or not VIDEO_ID_RE.fullmatch(video_ids[0]):
            raise ValidationError("Watch URLs must include a valid v= video ID.")
        video_id = video_ids[0]
        return YoutubeTarget(
            kind="video",
            raw=raw,
            canonical_url=f"https://www.youtube.com/watch?v={video_id}",
            video_id=video_id,
        )

    if head in {"shorts", "embed", "live", "v"}:
        if len(segments) < 2 or not VIDEO_ID_RE.fullmatch(segments[1]):
            raise ValidationError("Video URLs must include a valid video ID.")
        video_id = segments[1]
        canonical = (
            f"https://www.youtube.com/shorts/{video_id}"
            if head == "shorts"
            else f"https://www.youtube.com/watch?v={video_id}"
        )
        return YoutubeTarget(
            kind="video",
            raw=raw,
            canonical_url=canonical,
            video_id=video_id,
        )

    if head.startswith("@"):
        if not HANDLE_RE.fullmatch(head):
            raise ValidationError("YouTube handle in URL is invalid.")
        _assert_channel_tabs(segments[1:])
        return YoutubeTarget(
            kind="channel_url",
            raw=raw,
            canonical_url=f"https://www.youtube.com/{head}",
            handle=head,
        )

    if head == "channel":
        if len(segments) < 2 or not CHANNEL_ID_RE.fullmatch(segments[1]):
            raise ValidationError("Channel URLs must include a valid UC channel ID.")
        _assert_channel_tabs(segments[2:])
        channel_id = segments[1]
        return YoutubeTarget(
            kind="channel_url",
            raw=raw,
            canonical_url=f"https://www.youtube.com/channel/{channel_id}",
            channel_id=channel_id,
        )

    if head in {"c", "user"}:
        if len(segments) < 2 or not CUSTOM_NAME_RE.fullmatch(segments[1]):
            raise ValidationError("Custom channel URLs must include a valid name.")
        _assert_channel_tabs(segments[2:])
        name = segments[1]
        return YoutubeTarget(
            kind="channel_url",
            raw=raw,
            canonical_url=f"https://www.youtube.com/{head}/{name}",
        )

    raise ValidationError("Unsupported YouTube URL path.")


def _assert_channel_tabs(rest: list[str]) -> None:
    if not rest:
        return
    if len(rest) == 1 and rest[0] in CHANNEL_TAB_SUFFIXES:
        return
    raise ValidationError("Unsupported YouTube channel URL path.")


def channel_browse_url(target: YoutubeTarget) -> str:
    if target.kind == "video":
        raise ValidationError("A video URL must be resolved to a channel before browsing.")
    return target.canonical_url
