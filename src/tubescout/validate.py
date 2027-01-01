"""Strict YouTube target validation to prevent SSRF and extractor abuse."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, quote, unquote, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HANDLE_RE = re.compile(r"^@[A-Za-z0-9._-]{3,30}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CUSTOM_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
# Public playlist IDs: PL/UU/OL/FL/RD/LL plus URL-safe characters. Bare LL/WL are rejected by length.
PLAYLIST_ID_RE = re.compile(r"^(?:PL|UU|OL|FL|RD|LL)[A-Za-z0-9_-]+$")
PLAYLIST_ID_MIN = 13
PLAYLIST_ID_MAX = 64
PLAYLIST_TARGET_MAX = 500
SEARCH_QUERY_MAX = 200
SUGGEST_QUERY_MIN = 1
HASHTAG_MAX = 100
HASHTAG_FEED_HOST = "www.youtube.com"
PLAYLIST_CANONICAL_HOST = "www.youtube.com"
TIMEZONE_MAX = 64
TIMEZONE_RE = re.compile(r"^[A-Za-z0-9_+\-/]+$")

ALLOWED_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.youtu.be",
    }
)
PLAYLIST_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
    }
)

# Caption tracks from yt-dlp must stay on YouTube/Google HTTPS hosts.
CAPTION_EXACT_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.youtu.be",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
        "googlevideo.com",
        "googleapis.com",
        "www.googleapis.com",
        "youtube.googleapis.com",
        "youtubei.googleapis.com",
    }
)
CAPTION_HOST_SUFFIXES = (
    ".youtube.com",
    ".youtube-nocookie.com",
    ".googlevideo.com",
    ".googleapis.com",
)
SUGGEST_HOST = "suggestqueries.google.com"

CHANNEL_TAB_SUFFIXES = frozenset(
    {"", "videos", "shorts", "streams", "featured", "about", "playlists", "community"}
)

TargetKind = Literal["handle", "channel_id", "channel_url", "video", "playlist"]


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
    playlist_id: str | None = None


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


def validate_video_target(value: str) -> YoutubeTarget:
    """Accept an 11-character video ID or a public YouTube video URL."""
    if value is None:
        raise ValidationError("YouTube video target is required.")
    raw = value.strip()
    if not raw:
        raise ValidationError("YouTube video target is required.")
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValidationError("YouTube video target contains invalid control characters.")
    if VIDEO_ID_RE.fullmatch(raw):
        return YoutubeTarget(
            kind="video",
            raw=raw,
            canonical_url=f"https://www.youtube.com/watch?v={raw}",
            video_id=raw,
        )
    parsed = validate_youtube_target(raw)
    if parsed.kind != "video" or not parsed.video_id:
        raise ValidationError("Target must be an 11-character video ID or a YouTube video URL.")
    return parsed


def validate_resolve_target(value: str) -> YoutubeTarget:
    """Accept a video ID/URL or a channel handle, ID, or URL."""
    if value is None:
        raise ValidationError("YouTube target is required.")
    raw = value.strip()
    if VIDEO_ID_RE.fullmatch(raw):
        return validate_video_target(raw)
    return validate_youtube_target(raw)


def validate_suggest_query(query: str) -> str:
    cleaned = validate_search_query(query)
    if len(cleaned) < SUGGEST_QUERY_MIN:
        raise ValidationError("Suggest query is required.")
    return cleaned


def _is_hashtag_char(char: str) -> bool:
    return char == "_" or char.isalnum()


def validate_playlist_id(value: str) -> str:
    """Accept a public YouTube playlist ID with an allowlisted prefix and length bounds."""
    if value is None:
        raise ValidationError("YouTube playlist ID is required.")
    raw = value.strip()
    if not raw:
        raise ValidationError("YouTube playlist ID is required.")
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValidationError("YouTube playlist ID contains invalid control characters.")
    if len(raw) < PLAYLIST_ID_MIN or len(raw) > PLAYLIST_ID_MAX:
        raise ValidationError(
            f"Playlist ID must be {PLAYLIST_ID_MIN} to {PLAYLIST_ID_MAX} characters."
        )
    if not PLAYLIST_ID_RE.fullmatch(raw):
        raise ValidationError(
            "Playlist ID must start with PL, UU, OL, FL, RD, or LL and use only "
            "letters, digits, underscores, and hyphens."
        )
    return raw


def playlist_canonical_url(playlist_id: str) -> str:
    """Build the only playlist URL TubeScout will hand to yt-dlp."""
    cleaned = validate_playlist_id(playlist_id)
    return f"https://{PLAYLIST_CANONICAL_HOST}/playlist?list={cleaned}"


def validate_playlist_url(url: str) -> YoutubeTarget:
    """Accept only HTTPS YouTube / YouTube Music URLs that carry a valid list= ID."""
    raw = validate_https_allowlisted_url(
        url,
        exact_hosts=PLAYLIST_HOSTS,
        purpose="Playlist URL",
    )
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in PLAYLIST_HOSTS:
        raise ValidationError("Playlist URL host must be youtube.com or music.youtube.com.")
    query = parse_qs(parsed.query, keep_blank_values=True)
    playlist_ids = query.get("list", [])
    if len(playlist_ids) != 1:
        raise ValidationError("Playlist URLs must include exactly one list= playlist ID.")
    playlist_id = validate_playlist_id(playlist_ids[0])
    return YoutubeTarget(
        kind="playlist",
        raw=raw,
        canonical_url=playlist_canonical_url(playlist_id),
        playlist_id=playlist_id,
    )


def validate_playlist_target(value: str) -> YoutubeTarget:
    """Accept a playlist ID or an HTTPS YouTube URL with a list= parameter."""
    if value is None:
        raise ValidationError("YouTube playlist target is required.")
    raw = value.strip()
    if not raw:
        raise ValidationError("YouTube playlist target is required.")
    if len(raw) > PLAYLIST_TARGET_MAX:
        raise ValidationError(f"Playlist target must be at most {PLAYLIST_TARGET_MAX} characters.")
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValidationError("YouTube playlist target contains invalid control characters.")
    if "://" not in raw:
        playlist_id = validate_playlist_id(raw)
        return YoutubeTarget(
            kind="playlist",
            raw=raw,
            canonical_url=playlist_canonical_url(playlist_id),
            playlist_id=playlist_id,
        )
    return validate_playlist_url(raw)


def validate_hashtag(value: str) -> str:
    """Accept a public YouTube hashtag: optional leading #, then letters/digits/underscore."""
    if value is None:
        raise ValidationError("Hashtag is required.")
    raw = value.strip()
    if not raw:
        raise ValidationError("Hashtag is required.")
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValidationError("Hashtag contains invalid control characters.")
    if raw.startswith("#"):
        raw = raw[1:]
    if not raw:
        raise ValidationError("Hashtag is required.")
    if len(raw) > HASHTAG_MAX:
        raise ValidationError(f"Hashtag must be at most {HASHTAG_MAX} characters.")
    if not all(_is_hashtag_char(ch) for ch in raw):
        raise ValidationError(
            "Hashtag may contain only letters, digits, and underscores. "
            "URLs, paths, spaces, and punctuation are rejected."
        )
    return raw


def hashtag_feed_url(tag: str) -> str:
    """Build the only allowed public hashtag feed URL for a validated tag."""
    cleaned = validate_hashtag(tag)
    encoded = quote(cleaned, safe="")
    return validate_hashtag_feed_url(f"https://{HASHTAG_FEED_HOST}/hashtag/{encoded}")


def validate_hashtag_feed_url(url: str) -> str:
    """Accept only https://www.youtube.com/hashtag/<urlencoded tag>."""
    raw = validate_https_allowlisted_url(
        url,
        exact_hosts=frozenset({HASHTAG_FEED_HOST}),
        purpose="Hashtag feed URL",
    )
    parsed = urlparse(raw)
    if parsed.query or parsed.fragment or parsed.params:
        raise ValidationError("Hashtag feed URL must not include a query, fragment, or params.")
    path = unquote(parsed.path or "")
    if "\\" in path or ".." in path.split("/"):
        raise ValidationError("Hashtag feed URL path is invalid.")
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) != 2 or segments[0] != "hashtag":
        raise ValidationError("Hashtag feed URL path must be /hashtag/<tag>.")
    tag = validate_hashtag(segments[1])
    canonical = f"https://{HASHTAG_FEED_HOST}/hashtag/{quote(tag, safe='')}"
    return canonical


def hostname_matches(host: str, exact: frozenset[str], suffixes: tuple[str, ...] = ()) -> bool:
    cleaned = (host or "").lower().rstrip(".")
    if not cleaned or ":" in cleaned or cleaned.replace(".", "").isdigit():
        return False
    if cleaned in exact:
        return True
    return any(cleaned.endswith(suffix) and cleaned != suffix[1:] for suffix in suffixes)


def validate_https_allowlisted_url(
    url: str,
    *,
    exact_hosts: frozenset[str],
    suffixes: tuple[str, ...] = (),
    purpose: str = "URL",
) -> str:
    """Reject non-HTTPS, credentialed, IP, or unexpected-host URLs before fetching."""
    if not url or not isinstance(url, str):
        raise ValidationError(f"{purpose} is required.")
    raw = url.strip()
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValidationError(f"{purpose} contains invalid control characters.")
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        raise ValidationError(f"{purpose} must use https://.")
    if parsed.username or parsed.password:
        raise ValidationError(f"{purpose} must not include credentials.")
    if parsed.port not in (None, 443):
        raise ValidationError(f"{purpose} must use the default HTTPS port.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not hostname_matches(host, exact_hosts, suffixes):
        raise ValidationError(f"{purpose} host is not an allowed YouTube or Google domain.")
    path = unquote(parsed.path or "")
    if "\\" in path or ".." in path.split("/"):
        raise ValidationError(f"{purpose} path is invalid.")
    return raw


def validate_caption_url(url: str) -> str:
    return validate_https_allowlisted_url(
        url,
        exact_hosts=CAPTION_EXACT_HOSTS,
        suffixes=CAPTION_HOST_SUFFIXES,
        purpose="Caption URL",
    )


def validate_suggest_url(url: str) -> str:
    return validate_https_allowlisted_url(
        url,
        exact_hosts=frozenset({SUGGEST_HOST}),
        purpose="Suggest URL",
    )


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


def validate_channel_target(value: str) -> YoutubeTarget:
    """Accept a channel handle, UC ID, or channel URL. Video targets are rejected."""
    parsed = validate_youtube_target(value)
    if parsed.kind == "video":
        raise ValidationError(
            "Live analytics require a channel @handle, UC channel ID, or channel URL."
        )
    return parsed


def channel_streams_url(target: YoutubeTarget) -> str:
    """Build the only public /streams tab URL TubeScout will hand to yt-dlp."""
    browse = channel_browse_url(target).rstrip("/")
    streams_url = f"{browse}/streams"
    parsed = validate_youtube_target(streams_url)
    if parsed.kind == "video":
        raise ValidationError("Streams tab URL must resolve to a channel.")
    return streams_url


def validate_timezone(value: str | None) -> str:
    """Accept an IANA timezone name. Defaults to UTC."""
    if value is None or value == "":
        return "UTC"
    if not isinstance(value, str):
        raise ValidationError("tz must be an IANA timezone such as UTC or Asia/Taipei.")
    cleaned = value.strip()
    if not cleaned:
        return "UTC"
    if len(cleaned) > TIMEZONE_MAX:
        raise ValidationError(f"tz must be at most {TIMEZONE_MAX} characters.")
    if "\x00" in cleaned or any(ord(ch) < 32 for ch in cleaned):
        raise ValidationError("tz contains invalid control characters.")
    if cleaned.startswith("/") or ".." in cleaned or "\\" in cleaned:
        raise ValidationError("tz must be an IANA timezone such as UTC or Asia/Taipei.")
    if not TIMEZONE_RE.fullmatch(cleaned):
        raise ValidationError("tz must be an IANA timezone such as UTC or Asia/Taipei.")
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValidationError("tz must be an IANA timezone such as UTC or Asia/Taipei.") from exc
    return cleaned
