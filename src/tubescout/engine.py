"""Zero-key yt-dlp engine with optional YouTube Data API BYOK lookup."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import yt_dlp

from tubescout.analytics import classify_content_type, enrich_channel_stats
from tubescout.models import ChannelStats, VideoMetrics
from tubescout.validate import (
    CHANNEL_ID_RE,
    ValidationError,
    YoutubeTarget,
    channel_browse_url,
    validate_search_query,
    validate_youtube_target,
)

YOUTUBE_API_HOST = "www.googleapis.com"
YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
YOUTUBE_RSS_HOST = "www.youtube.com"
RSS_ENTRY_RE = re.compile(r"<entry>(.*?)</entry>", re.DOTALL)
RSS_VIDEO_ID_RE = re.compile(r"<yt:videoId>([A-Za-z0-9_-]{11})</yt:videoId>")
RSS_PUBLISHED_RE = re.compile(r"<published>([^<]+)</published>")
RSS_VIEWS_RE = re.compile(r'<media:statistics[^>]*\sviews="(\d+)"')
RSS_LINK_RE = re.compile(r'<link[^>]*\shref="(https://www\.youtube\.com/[^"]+)"')
ALLOWED_EXTRACTORS = [
    "youtube",
    "youtube:tab",
    "youtube:search",
    "youtube:search_url",
]

UrlOpen = Callable[..., Any]


class EngineError(RuntimeError):
    """Raised when public YouTube metadata cannot be fetched."""


def _safe_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _iso8601_duration_to_seconds(value: str | None) -> int | None:
    if not value or not value.startswith("PT"):
        return None
    hours = minutes = seconds = 0
    number = ""
    for char in value[2:]:
        if char.isdigit():
            number += char
            continue
        if not number:
            return None
        if char == "H":
            hours = int(number)
        elif char == "M":
            minutes = int(number)
        elif char == "S":
            seconds = int(number)
        else:
            return None
        number = ""
    return hours * 3600 + minutes * 60 + seconds


def _video_url(video_id: str, content_type: str) -> str:
    if content_type == "short":
        return f"https://www.youtube.com/shorts/{video_id}"
    return f"https://www.youtube.com/watch?v={video_id}"


class YoutubeEngine:
    """Fetch public YouTube metadata without requiring an API key."""

    def __init__(
        self,
        ydl_cls: type | None = None,
        api_key: str | None = None,
        urlopen: UrlOpen | None = None,
    ) -> None:
        self.ydl_cls = ydl_cls or yt_dlp.YoutubeDL
        env_key = os.environ.get("YOUTUBE_API_KEY")
        self._api_key = api_key if api_key is not None else env_key
        self._urlopen = urlopen or urllib.request.urlopen

    def fetch_channel(self, target: str, limit: int = 12) -> ChannelStats:
        parsed = validate_youtube_target(target)
        channel_url = self._resolve_channel_url(parsed)
        limit = _clamp_limit(limit)

        meta = self._extract(channel_url, extract_flat=True, playlistend=1)
        shorts_info = self._extract_tab(channel_url, "shorts", limit)
        videos_info = self._extract_tab(channel_url, "videos", limit)

        shorts = self._entries_to_videos(shorts_info, hinted="short")
        long_form = self._entries_to_videos(videos_info, hinted="long")
        shorts = self._enrich_videos(shorts)
        long_form = self._enrich_videos(long_form)
        channel_id = _first_str(meta, "channel_id", "id") or parsed.channel_id
        self._fill_from_rss(channel_id, [*shorts, *long_form])

        channel = ChannelStats(
            channel_id=channel_id,
            title=_first_str(meta, "channel", "uploader", "title") or parsed.raw,
            handle=_normalize_handle(_first_str(meta, "uploader_id", "channel")) or parsed.handle,
            url=channel_url,
            subscriber_count=_safe_int(
                meta.get("channel_follower_count") or meta.get("subscriber_count")
            ),
            description=_first_str(meta, "description"),
            shorts=shorts,
            long_form=long_form,
        )
        return enrich_channel_stats(channel)

    def search_videos(
        self,
        query: str,
        *,
        limit: int = 10,
        lang: str | None = None,
        region: str | None = None,
        content_filter: str = "all",
    ) -> list[VideoMetrics]:
        cleaned = validate_search_query(query)
        limit = _clamp_limit(limit, maximum=50)
        lang = _validate_lang(lang)
        region = _validate_region(region)

        videos: list[VideoMetrics] = []
        if self._api_key:
            try:
                videos = self._search_via_api(cleaned, limit=limit, lang=lang, region=region)
            except EngineError:
                videos = []
        if not videos:
            videos = self._search_via_ytdlp(cleaned, limit=limit, lang=lang, region=region)

        videos = self._enrich_videos(videos)
        if content_filter == "shorts":
            videos = [video for video in videos if video.content_type == "short"]
        elif content_filter == "long":
            videos = [video for video in videos if video.content_type == "long"]
        return videos[:limit]

    def _resolve_channel_url(self, parsed: YoutubeTarget) -> str:
        if parsed.kind != "video":
            return channel_browse_url(parsed)
        info = self._extract(parsed.canonical_url, extract_flat=False)
        channel_id = _first_str(info, "channel_id")
        handle = _normalize_handle(_first_str(info, "uploader_id"))
        if channel_id:
            return f"https://www.youtube.com/channel/{channel_id}"
        if handle:
            return f"https://www.youtube.com/{handle}"
        channel_url = _first_str(info, "channel_url", "uploader_url")
        if channel_url:
            return validate_youtube_target(channel_url).canonical_url
        raise EngineError("Could not resolve a channel from the supplied video URL.")

    def _extract_tab(self, channel_url: str, tab: str, limit: int) -> dict[str, Any]:
        tab_url = f"{channel_url.rstrip('/')}/{tab}"
        try:
            return self._extract(tab_url, extract_flat=True, playlistend=limit)
        except EngineError:
            return {"entries": []}

    def _extract(
        self,
        url: str,
        *,
        extract_flat: bool,
        playlistend: int | None = None,
        lang: str | None = None,
        region: str | None = None,
    ) -> dict[str, Any]:
        # Defense in depth: never hand yt-dlp an unvalidated URL except ytsearch queries
        # constructed internally after keyword validation.
        if not url.startswith("ytsearch"):
            validate_youtube_target(url)

        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": extract_flat,
            "ignoreerrors": True,
            "allowed_extractors": ALLOWED_EXTRACTORS,
            "noplaylist": False,
            "logger": _QuietLogger(),
        }
        if playlistend is not None:
            opts["playlistend"] = playlistend
        extractor_args: dict[str, Any] = {}
        youtube_args: dict[str, list[str]] = {}
        if lang:
            youtube_args["lang"] = [lang]
        if youtube_args:
            extractor_args["youtube"] = youtube_args
        if extractor_args:
            opts["extractor_args"] = extractor_args
        if region:
            opts["geo_bypass_country"] = region

        try:
            with self.ydl_cls(opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except ValidationError:
            raise
        except Exception as exc:  # noqa: BLE001 - yt-dlp raises many extractor errors
            raise EngineError(f"Failed to fetch public YouTube metadata: {exc}") from exc
        if not info:
            raise EngineError("YouTube returned no public metadata for that target.")
        return info

    def _entries_to_videos(
        self, info: dict[str, Any], hinted: str | None = None
    ) -> list[VideoMetrics]:
        entries = info.get("entries") or []
        videos: list[VideoMetrics] = []
        for entry in entries:
            if not entry:
                continue
            video_id = entry.get("id")
            if not video_id:
                continue
            url = entry.get("url") or entry.get("webpage_url") or ""
            duration = _safe_int(entry.get("duration"))
            content_type = classify_content_type(url=url, duration_seconds=duration, hinted=hinted)
            videos.append(
                VideoMetrics(
                    video_id=str(video_id),
                    title=str(entry.get("title") or video_id),
                    url=_video_url(str(video_id), content_type),
                    content_type=content_type,  # type: ignore[arg-type]
                    view_count=_safe_int(entry.get("view_count")),
                    like_count=_safe_int(entry.get("like_count")),
                    comment_count=_safe_int(entry.get("comment_count")),
                    duration_seconds=duration,
                    upload_date=_normalize_date(entry.get("upload_date") or entry.get("release_date"))
                    or _date_from_timestamp(entry.get("timestamp") or entry.get("release_timestamp")),
                    channel_id=entry.get("channel_id"),
                    channel_title=entry.get("channel") or entry.get("uploader"),
                )
            )
        return videos

    def _enrich_videos(self, videos: list[VideoMetrics]) -> list[VideoMetrics]:
        if not videos:
            return videos
        api_stats = self._lookup_api_stats([video.video_id for video in videos])
        enriched: list[VideoMetrics] = []
        for video in videos:
            stats = api_stats.get(video.video_id)
            if stats:
                _apply_stats(video, stats)
                enriched.append(video)
                continue
            if _needs_detail(video):
                try:
                    detail = self._extract(video.url, extract_flat=False)
                    _apply_stats(video, _stats_from_ytdlp(detail))
                except EngineError:
                    pass
            if video.duration_seconds is not None and video.content_type == "long":
                video.content_type = classify_content_type(  # type: ignore[assignment]
                    url=video.url,
                    duration_seconds=video.duration_seconds,
                    hinted=None if "/shorts/" not in video.url else "short",
                )
            video.url = _video_url(video.video_id, video.content_type)
            enriched.append(video)
        return enriched

    def _fill_from_rss(self, channel_id: str | None, videos: list[VideoMetrics]) -> None:
        if not channel_id or not CHANNEL_ID_RE.fullmatch(channel_id):
            return
        if not any(video.view_count is None or video.upload_date is None for video in videos):
            return
        rss_url = f"https://{YOUTUBE_RSS_HOST}/feeds/videos.xml?channel_id={channel_id}"
        parsed = urllib.parse.urlparse(rss_url)
        if parsed.scheme != "https" or parsed.hostname != YOUTUBE_RSS_HOST:
            return
        request = urllib.request.Request(  # noqa: S310 - host is pinned to www.youtube.com
            rss_url,
            method="GET",
            headers={"User-Agent": "TubeScout/0.1 (+https://github.com/jerry1022/tubescout)"},
        )
        try:
            with self._urlopen(request, timeout=20) as response:
                raw = response.read()
            feed = raw.decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - RSS is a best-effort public fallback
            return
        by_id: dict[str, dict[str, Any]] = {}
        for block in RSS_ENTRY_RE.findall(feed):
            video_id_match = RSS_VIDEO_ID_RE.search(block)
            if not video_id_match:
                continue
            views_match = RSS_VIEWS_RE.search(block)
            published_match = RSS_PUBLISHED_RE.search(block)
            link_match = RSS_LINK_RE.search(block)
            by_id[video_id_match.group(1)] = {
                "view_count": _safe_int(views_match.group(1) if views_match else None),
                "upload_date": _normalize_date(published_match.group(1)[:10] if published_match else None),
                "url": link_match.group(1) if link_match else None,
            }
        for video in videos:
            extra = by_id.get(video.video_id)
            if not extra:
                continue
            if video.view_count is None and extra.get("view_count") is not None:
                video.view_count = extra["view_count"]
            if video.upload_date is None and extra.get("upload_date"):
                video.upload_date = extra["upload_date"]
            href = extra.get("url") or ""
            if "/shorts/" in href:
                video.content_type = "short"
                video.url = _video_url(video.video_id, "short")

    def _search_via_ytdlp(
        self,
        query: str,
        *,
        limit: int,
        lang: str | None,
        region: str | None,
    ) -> list[VideoMetrics]:
        search_spec = f"ytsearch{limit}:{query}"
        info = self._extract(
            search_spec,
            extract_flat=True,
            lang=lang,
            region=region,
        )
        return self._entries_to_videos(info, hinted=None)

    def _search_via_api(
        self,
        query: str,
        *,
        limit: int,
        lang: str | None,
        region: str | None,
    ) -> list[VideoMetrics]:
        params = {
            "part": "snippet",
            "type": "video",
            "q": query,
            "maxResults": str(limit),
        }
        if lang:
            params["relevanceLanguage"] = lang.split("-")[0]
        if region:
            params["regionCode"] = region
        payload = self._api_get("search", params)
        videos: list[VideoMetrics] = []
        for item in payload.get("items") or []:
            video_id = ((item.get("id") or {}).get("videoId")) if isinstance(item, dict) else None
            snippet = item.get("snippet") or {}
            if not video_id:
                continue
            videos.append(
                VideoMetrics(
                    video_id=video_id,
                    title=str(snippet.get("title") or video_id),
                    url=f"https://www.youtube.com/watch?v={video_id}",
                    content_type="long",
                    upload_date=_normalize_date((snippet.get("publishedAt") or "")[:10]),
                    channel_id=snippet.get("channelId"),
                    channel_title=snippet.get("channelTitle"),
                )
            )
        return videos

    def _lookup_api_stats(self, video_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not self._api_key or not video_ids:
            return {}
        results: dict[str, dict[str, Any]] = {}
        try:
            for offset in range(0, len(video_ids), 50):
                chunk = video_ids[offset : offset + 50]
                payload = self._api_get(
                    "videos",
                    {
                        "part": "snippet,statistics,contentDetails",
                        "id": ",".join(chunk),
                    },
                )
                for item in payload.get("items") or []:
                    video_id = item.get("id")
                    if not video_id:
                        continue
                    snippet = item.get("snippet") or {}
                    statistics = item.get("statistics") or {}
                    details = item.get("contentDetails") or {}
                    duration = _iso8601_duration_to_seconds(details.get("duration"))
                    results[video_id] = {
                        "title": snippet.get("title"),
                        "view_count": _safe_int(statistics.get("viewCount")),
                        "like_count": _safe_int(statistics.get("likeCount")),
                        "comment_count": _safe_int(statistics.get("commentCount")),
                        "duration_seconds": duration,
                        "upload_date": _normalize_date((snippet.get("publishedAt") or "")[:10]),
                        "channel_id": snippet.get("channelId"),
                        "channel_title": snippet.get("channelTitle"),
                    }
        except EngineError:
            return {}
        return results

    def _api_get(self, endpoint: str, params: dict[str, str]) -> dict[str, Any]:
        if not self._api_key:
            raise EngineError("YouTube API key is not configured.")
        query = dict(params)
        query["key"] = self._api_key
        url = f"{YOUTUBE_API_BASE}/{endpoint}?{urllib.parse.urlencode(query)}"
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != YOUTUBE_API_HOST:
            raise EngineError("Refusing to call a non-YouTube API host.")
        request = urllib.request.Request(url, method="GET")  # noqa: S310 - host is pinned to googleapis.com
        try:
            with self._urlopen(request, timeout=20) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise EngineError(self._redact(f"YouTube API HTTP {exc.code}")) from None
        except Exception as exc:  # noqa: BLE001
            raise EngineError(self._redact(f"YouTube API request failed: {exc}")) from None
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise EngineError("YouTube API returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise EngineError("YouTube API returned an unexpected payload.")
        return payload

    def _redact(self, message: str) -> str:
        if self._api_key:
            return message.replace(self._api_key, "***")
        return message


class _QuietLogger:
    def debug(self, message: str) -> None:
        return None

    def info(self, message: str) -> None:
        return None

    def warning(self, message: str) -> None:
        return None

    def error(self, message: str) -> None:
        return None


def _clamp_limit(limit: int, maximum: int = 30) -> int:
    try:
        value = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValidationError("limit must be an integer.") from exc
    if value < 1:
        raise ValidationError("limit must be at least 1.")
    return min(value, maximum)


def _validate_lang(lang: str | None) -> str | None:
    if lang is None or lang == "":
        return None
    cleaned = lang.strip()
    if not cleaned.replace("-", "").replace("_", "").isalnum() or len(cleaned) > 16:
        raise ValidationError("lang must be a short language tag such as zh-TW.")
    return cleaned.replace("_", "-")


def _validate_region(region: str | None) -> str | None:
    if region is None or region == "":
        return None
    cleaned = region.strip().upper()
    if len(cleaned) != 2 or not cleaned.isalpha():
        raise ValidationError("region must be a 2-letter country code such as TW.")
    return cleaned


def _first_str(info: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = info.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _normalize_handle(value: str | None) -> str | None:
    if not value:
        return None
    if value.startswith("@"):
        return value
    if value.startswith("UC") and len(value) == 24:
        return None
    return f"@{value}" if value else None


def _normalize_date(value: Any) -> str | None:
    if not value:
        return None
    text = str(value).replace("-", "")
    if len(text) >= 8 and text[:8].isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    return None


def _date_from_timestamp(value: Any) -> str | None:
    timestamp = _safe_int(value)
    if timestamp is None or timestamp <= 0:
        return None
    try:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return None


def _needs_detail(video: VideoMetrics) -> bool:
    return (
        video.like_count is None
        or video.comment_count is None
        or video.duration_seconds is None
        or video.upload_date is None
        or video.view_count is None
    )


def _stats_from_ytdlp(info: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": info.get("title"),
        "view_count": _safe_int(info.get("view_count")),
        "like_count": _safe_int(info.get("like_count")),
        "comment_count": _safe_int(info.get("comment_count")),
        "duration_seconds": _safe_int(info.get("duration")),
        "upload_date": _normalize_date(info.get("upload_date")),
        "channel_id": info.get("channel_id"),
        "channel_title": info.get("channel") or info.get("uploader"),
        "webpage_url": info.get("webpage_url"),
    }


def _apply_stats(video: VideoMetrics, stats: dict[str, Any]) -> None:
    if stats.get("title"):
        video.title = str(stats["title"])
    for field in ("view_count", "like_count", "comment_count", "duration_seconds"):
        if stats.get(field) is not None:
            setattr(video, field, stats[field])
    if stats.get("upload_date"):
        video.upload_date = stats["upload_date"]
    if stats.get("channel_id"):
        video.channel_id = stats["channel_id"]
    if stats.get("channel_title"):
        video.channel_title = stats["channel_title"]
    webpage_url = stats.get("webpage_url")
    hinted = "short" if video.content_type == "short" or (webpage_url and "/shorts/" in webpage_url) else None
    video.content_type = classify_content_type(  # type: ignore[assignment]
        url=webpage_url or video.url,
        duration_seconds=video.duration_seconds,
        hinted=hinted or ("short" if video.content_type == "short" else None),
    )
