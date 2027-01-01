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

from tubescout.analytics import (
    LIVE_SAMPLE_NOTE,
    apply_search_outliers,
    classify_content_type,
    classify_live_status,
    enrich_channel_live,
    enrich_channel_stats,
    numeric_median,
    playlist_sequence_insight,
    playlist_total_runtime,
    top_co_hashtags,
)
from tubescout.captions import (
    CaptionParseError,
    choose_caption_format,
    parse_caption_payload,
    segments_to_text,
)
from tubescout.models import (
    ChannelLiveResult,
    ChannelStats,
    CommentsResult,
    HashtagFeedResult,
    LiveStreamItem,
    PlaylistResult,
    PlaylistVideo,
    ResolveResult,
    SuggestResult,
    TranscriptResult,
    VideoComment,
    VideoDetails,
    VideoMetrics,
)
from tubescout.net import USER_AGENT, default_urlopen, fetch_https_bytes
from tubescout.questions import is_viewer_question
from tubescout.suggest import SuggestParseError, parse_suggest_payload
from tubescout.validate import (
    CHANNEL_ID_RE,
    SUGGEST_HOST,
    VIDEO_ID_RE,
    ValidationError,
    YoutubeTarget,
    channel_browse_url,
    channel_streams_url,
    hashtag_feed_url,
    validate_caption_url,
    validate_channel_target,
    validate_hashtag,
    validate_hashtag_feed_url,
    validate_playlist_target,
    validate_playlist_url,
    validate_resolve_target,
    validate_search_query,
    validate_suggest_query,
    validate_suggest_url,
    validate_timezone,
    validate_video_target,
    validate_youtube_target,
)

YOUTUBE_API_HOST = "www.googleapis.com"
YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
YOUTUBE_RSS_HOST = "www.youtube.com"
SUGGEST_BASE = f"https://{SUGGEST_HOST}/complete/search"
CAPTION_MAX_BYTES = 5_000_000
SUGGEST_MAX_BYTES = 256_000
BATCH_VIDEO_MAX = 50
COMMENT_LIMIT_MAX = 100
HASHTAG_LIMIT_MAX = 100
PLAYLIST_LIMIT_DEFAULT = 50
PLAYLIST_LIMIT_MAX = 200
LIVE_LIMIT_DEFAULT = 12
LIVE_LIMIT_MAX = 50
PLAYLIST_SAMPLE_NOTE = (
    "Playlist analytics use public metadata only. Private or unlisted playlists, "
    "hidden view counts, and YouTube Studio metrics are unavailable. "
    "Sequence notes are public-data estimates, not retention or traffic-source data."
)
HASHTAG_SAMPLE_NOTE = (
    "Hashtag feeds are YouTube's public, partial, ranking-ordered sample. "
    "They are not a complete catalog and not private analytics."
)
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


def _watch_url(video_id: str) -> str:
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
        self._urlopen_injected = urlopen is not None
        self._urlopen = urlopen or urllib.request.urlopen

    def _official_channel(self, parsed, limit):
        match = {"id": parsed.channel_id} if parsed.channel_id else {"forHandle": parsed.handle}
        if not any(match.values()):
            raise EngineError("Official mode requires a handle or channel ID")
        data = self._api_get("channels", {"part": "snippet,statistics,contentDetails", **match})
        if not data.get("items"):
            raise EngineError("Channel not found")
        item = data["items"][0]
        meta = item["snippet"]
        stats = item.get("statistics", {})
        playlist = item["contentDetails"]["relatedPlaylists"]["uploads"]
        page = self._api_get("playlistItems", {
            "part": "contentDetails", "playlistId": playlist, "maxResults": str(min(50, limit * 2))
        })
        ids = [entry["contentDetails"]["videoId"] for entry in page.get("items", [])]
        details = self._lookup_api_stats(ids)
        if ids and not details:
            raise EngineError("Upload statistics unavailable")
        channel = ChannelStats(
            item["id"], meta["title"], parsed.handle or _normalize_handle(meta.get("customUrl")),
            "https://www.youtube.com/channel/" + item["id"],
            None if stats.get("hiddenSubscriberCount") else _safe_int(stats.get("subscriberCount")),
            meta.get("description"),
        )
        for vid, row in details.items():
            short = 0 < (row.get("duration_seconds") or 0) <= 60
            group = channel.shorts if short else channel.long_form
            if len(group) < limit:
                group.append(VideoMetrics(video_id=vid, url=f"https://www.youtube.com/watch?v={vid}",
                                          content_type="short" if short else "long", **row))
        return enrich_channel_stats(channel)

    def fetch_channel(self, target: str, limit: int = 12) -> ChannelStats:
        parsed = validate_youtube_target(target)
        if os.getenv("TUBESCOUT_SOURCE") == "official":
            return self._official_channel(parsed, _clamp_limit(limit))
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

    def resolve_target(self, target: str) -> ResolveResult:
        parsed = validate_resolve_target(target)
        return ResolveResult(
            kind=parsed.kind,
            raw=parsed.raw,
            canonical_url=parsed.canonical_url,
            video_id=parsed.video_id,
            channel_id=parsed.channel_id,
            handle=parsed.handle,
        )

    def fetch_video(self, target: str) -> VideoDetails:
        parsed = validate_video_target(target)
        video_id = parsed.video_id or ""
        api_details = self._lookup_api_video_details([video_id]).get(video_id)
        info: dict[str, Any] | None = None
        try:
            info = self._extract(_watch_url(video_id), extract_flat=False)
        except EngineError:
            if not api_details:
                raise
        return _video_details_from_sources(video_id, parsed.canonical_url, info, api_details)

    def fetch_videos(self, targets: list[str]) -> list[VideoDetails]:
        if not targets:
            raise ValidationError("Provide 1 to 50 video IDs or URLs.")
        if len(targets) > BATCH_VIDEO_MAX:
            raise ValidationError("Batch lookup supports at most 50 videos.")
        parsed_targets = [validate_video_target(target) for target in targets]
        video_ids = [parsed.video_id or "" for parsed in parsed_targets]
        api_details = self._lookup_api_video_details(list(dict.fromkeys(video_ids)))
        results: dict[str, VideoDetails] = {}
        for parsed in parsed_targets:
            video_id = parsed.video_id or ""
            if video_id in results:
                continue
            stats = api_details.get(video_id)
            info: dict[str, Any] | None = None
            if not stats or _api_details_incomplete(stats):
                try:
                    info = self._extract(_watch_url(video_id), extract_flat=False)
                except EngineError:
                    if not stats:
                        raise
            results[video_id] = _video_details_from_sources(video_id, parsed.canonical_url, info, stats)
        return [results[video_id] for video_id in video_ids]

    def fetch_transcript(
        self,
        target: str,
        *,
        lang: str | None = None,
        kind: str = "any",
    ) -> TranscriptResult:
        parsed = validate_video_target(target)
        lang = _validate_lang(lang)
        kind = _validate_caption_kind(kind)
        video_id = parsed.video_id or ""
        info = self._extract(
            _watch_url(video_id),
            extract_flat=False,
            extra_opts={
                "listsubtitles": True,
                "writesubtitles": True,
                "writeautomaticsub": True,
            },
        )
        manual = info.get("subtitles") or {}
        automatic = info.get("automatic_captions") or {}
        available = sorted({*manual.keys(), *automatic.keys()} - {"live_chat"})
        selected_lang, selected_kind, tracks = _select_caption_track(
            manual,
            automatic,
            requested_lang=lang,
            kind=kind,
            preferred_lang=_first_str(info, "language"),
        )
        chosen = choose_caption_format(tracks)
        if not chosen:
            raise EngineError("No public caption track is available for that video.")
        source_format = str(chosen.get("ext") or "vtt")
        if chosen.get("data"):
            raw = chosen["data"]
            payload = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)
        else:
            caption_url = str(chosen.get("url") or "")
            payload = self._fetch_caption_bytes(caption_url)
        try:
            segments = parse_caption_payload(payload, source_format)
        except CaptionParseError as exc:
            raise EngineError(str(exc)) from exc
        if not segments:
            raise EngineError("Caption track was empty after parsing.")
        canonical = _canonical_video_url(video_id, parsed.canonical_url, info)
        return TranscriptResult(
            video_id=video_id,
            canonical_url=canonical,
            language=selected_lang,
            kind=selected_kind,
            source_format=source_format,
            text=segments_to_text(segments),
            segments=segments,
            available_languages=available,
        )

    def fetch_comments(
        self,
        target: str,
        *,
        limit: int = 30,
        sort: str = "top",
        questions_only: bool = False,
    ) -> CommentsResult:
        parsed = validate_video_target(target)
        limit = _clamp_limit(limit, maximum=COMMENT_LIMIT_MAX)
        sort = _validate_comment_sort(sort)
        video_id = parsed.video_id or ""
        comments = self._comments_via_api(video_id, limit=limit, sort=sort)
        if comments is None:
            comments = self._comments_via_ytdlp(video_id, limit=limit, sort=sort)
        for comment in comments:
            comment.is_question = is_viewer_question(comment.text)
        questions = [comment for comment in comments if comment.is_question]
        visible = questions if questions_only else comments
        return CommentsResult(
            video_id=video_id,
            canonical_url=parsed.canonical_url
            if "/shorts/" in parsed.canonical_url
            else _watch_url(video_id),
            sort=sort,
            comments=visible,
            viewer_questions=questions,
        )

    def search_suggest(
        self,
        query: str,
        *,
        lang: str | None = None,
        region: str | None = None,
    ) -> SuggestResult:
        cleaned = validate_suggest_query(query)
        lang = _validate_lang(lang)
        region = _validate_region(region)
        params = {
            "client": "youtube",
            "ds": "yt",
            "q": cleaned,
        }
        if lang:
            params["hl"] = lang
        if region:
            params["gl"] = region
        url = f"{SUGGEST_BASE}?{urllib.parse.urlencode(params)}"
        validate_suggest_url(url)
        payload = fetch_https_bytes(
            url,
            validator=validate_suggest_url,
            urlopen=self._http_opener(validate_suggest_url),
            timeout=20,
            max_bytes=SUGGEST_MAX_BYTES,
            error_cls=EngineError,
        )
        try:
            suggestions = parse_suggest_payload(payload)
        except SuggestParseError as exc:
            raise EngineError(str(exc)) from exc
        return SuggestResult(query=cleaned, lang=lang, region=region, suggestions=suggestions)

    def fetch_hashtag_feed(
        self,
        tag: str,
        *,
        limit: int = 30,
        content_filter: str = "all",
    ) -> HashtagFeedResult:
        cleaned = validate_hashtag(tag)
        feed_url = hashtag_feed_url(cleaned)
        validate_hashtag_feed_url(feed_url)
        limit = _clamp_limit(limit, maximum=HASHTAG_LIMIT_MAX)
        if content_filter not in {"all", "shorts", "long"}:
            raise ValidationError("content filter must be all, shorts, or long.")

        try:
            info = self._extract(feed_url, extract_flat=True, playlistend=limit)
        except EngineError:
            return _empty_hashtag_result(
                cleaned,
                feed_url,
                content_filter=content_filter,
                available=False,
                note=(
                    "The public hashtag feed was unavailable. "
                    + HASHTAG_SAMPLE_NOTE
                ),
            )

        videos = self._entries_to_videos(info, hinted=None)
        texts_by_id = _hashtag_texts_by_id(info)
        videos = self._enrich_videos(videos)
        if content_filter == "shorts":
            videos = [video for video in videos if video.content_type == "short"]
        elif content_filter == "long":
            videos = [video for video in videos if video.content_type == "long"]
        videos = videos[:limit]
        apply_search_outliers(videos)
        shorts = [video for video in videos if video.content_type == "short"]
        longs = [video for video in videos if video.content_type == "long"]
        texts = [texts_by_id.get(video.video_id) or video.title for video in videos]
        note = HASHTAG_SAMPLE_NOTE
        available = True
        if not videos:
            note = "The public hashtag feed returned no videos. " + HASHTAG_SAMPLE_NOTE
        return HashtagFeedResult(
            hashtag=cleaned,
            url=feed_url,
            available=available,
            note=note,
            sort="recent",
            content_filter=content_filter,
            videos=videos,
            shorts_count=len(shorts),
            long_form_count=len(longs),
            shorts_median_views=numeric_median([video.view_count for video in shorts]),
            long_form_median_views=numeric_median([video.view_count for video in longs]),
            co_hashtags=top_co_hashtags(texts, cleaned),
        )

    def fetch_playlist(self, target: str, *, limit: int = PLAYLIST_LIMIT_DEFAULT) -> PlaylistResult:
        parsed = validate_playlist_target(target)
        playlist_id = parsed.playlist_id or ""
        playlist_url = parsed.canonical_url
        validate_playlist_url(playlist_url)
        limit = _clamp_limit(limit, maximum=PLAYLIST_LIMIT_MAX)

        try:
            info = self._extract(playlist_url, extract_flat=True, playlistend=limit)
        except EngineError as exc:
            raise EngineError(
                "Could not fetch that public playlist. Private, unlisted, or unavailable "
                "playlists cannot be read."
            ) from exc

        videos = self._entries_to_videos(info, hinted=None)[:limit]
        videos = self._fill_playlist_stats(videos)
        apply_search_outliers(videos)
        items = [
            PlaylistVideo(position=_playlist_position(info, video.video_id, index), video=video)
            for index, video in enumerate(videos, start=1)
        ]
        shorts = [video for video in videos if video.content_type == "short"]
        longs = [video for video in videos if video.content_type == "long"]
        item_count = _safe_int(info.get("playlist_count") or info.get("n_entries"))
        note = PLAYLIST_SAMPLE_NOTE
        if not videos:
            note = "The public playlist returned no videos. " + PLAYLIST_SAMPLE_NOTE
        return PlaylistResult(
            playlist_id=playlist_id,
            url=playlist_url,
            title=_first_str(info, "title", "playlist_title"),
            owner=_first_str(info, "channel", "uploader", "playlist_uploader"),
            owner_id=_first_str(info, "channel_id", "uploader_id", "playlist_channel_id"),
            item_count=item_count,
            sampled_count=len(items),
            videos=items,
            shorts_count=len(shorts),
            long_form_count=len(longs),
            shorts_median_views=numeric_median([video.view_count for video in shorts]),
            long_form_median_views=numeric_median([video.view_count for video in longs]),
            median_views=numeric_median([video.view_count for video in videos]),
            total_runtime_seconds=playlist_total_runtime(videos),
            sequence_insight=playlist_sequence_insight(items),
            note=note,
        )

    def fetch_channel_live(
        self,
        target: str,
        *,
        limit: int = LIVE_LIMIT_DEFAULT,
        tz: str = "UTC",
    ) -> ChannelLiveResult:
        parsed = validate_channel_target(target)
        tz_name = validate_timezone(tz)
        limit = _clamp_limit(limit, maximum=LIVE_LIMIT_MAX)
        channel_url = self._resolve_channel_url(parsed)
        streams_url = channel_streams_url(parsed)

        meta: dict[str, Any] = {}
        try:
            meta = self._extract(channel_url, extract_flat=True, playlistend=1)
        except EngineError:
            meta = {}

        available = True
        note = LIVE_SAMPLE_NOTE
        try:
            streams_info = self._extract(streams_url, extract_flat=True, playlistend=limit)
        except EngineError:
            available = False
            streams_info = {"entries": []}
            note = "The public streams tab was unavailable. " + LIVE_SAMPLE_NOTE

        streams = self._entries_to_live_items(streams_info)[:limit]
        streams = self._enrich_live_items(streams)
        channel_id = _first_str(meta, "channel_id", "id") or parsed.channel_id
        self._fill_live_from_rss(channel_id, streams)
        for item in streams:
            item.status = classify_live_status(  # type: ignore[assignment]
                live_status=item.live_status,
                was_live=item.was_live,
                is_live=item.is_live,
                release_timestamp=item.release_timestamp,
            )
            item.scheduled_at = _iso_from_timestamp(item.release_timestamp)
            item.published_at = _iso_from_timestamp(item.timestamp) or item.upload_date

        if available and not streams:
            note = "The public streams tab returned no live streams or premieres. " + LIVE_SAMPLE_NOTE

        regular_median = self._regular_upload_median(channel_url, limit)
        result = ChannelLiveResult(
            channel_id=channel_id,
            title=_first_str(meta, "channel", "uploader", "title") or parsed.raw,
            handle=_normalize_handle(_first_str(meta, "uploader_id", "channel")) or parsed.handle,
            url=channel_url,
            streams_url=streams_url,
            tz=tz_name,
            available=available,
            note=note,
            streams=streams,
        )
        return enrich_channel_live(result, regular_upload_median_views=regular_median)

    def _entries_to_live_items(self, info: dict[str, Any]) -> list[LiveStreamItem]:
        items: list[LiveStreamItem] = []
        for entry in info.get("entries") or []:
            if not entry:
                continue
            video_id = str(entry.get("id") or "")
            if not VIDEO_ID_RE.fullmatch(video_id):
                continue
            timestamp = _safe_int(entry.get("timestamp"))
            release_timestamp = _safe_int(entry.get("release_timestamp"))
            items.append(
                LiveStreamItem(
                    video_id=video_id,
                    title=str(entry.get("title") or video_id),
                    url=_watch_url(video_id),
                    live_status=_first_str(entry, "live_status"),
                    was_live=_safe_bool(entry.get("was_live")),
                    is_live=_safe_bool(entry.get("is_live")),
                    view_count=_safe_int(entry.get("view_count")),
                    like_count=_safe_int(entry.get("like_count")),
                    comment_count=_safe_int(entry.get("comment_count")),
                    duration_seconds=_safe_int(entry.get("duration")),
                    upload_date=_normalize_date(entry.get("upload_date") or entry.get("release_date"))
                    or _date_from_timestamp(timestamp or release_timestamp),
                    timestamp=timestamp,
                    release_timestamp=release_timestamp,
                    channel_id=entry.get("channel_id"),
                    channel_title=entry.get("channel") or entry.get("uploader"),
                )
            )
        return items

    def _enrich_live_items(self, items: list[LiveStreamItem]) -> list[LiveStreamItem]:
        if not items:
            return items
        api_stats = self._lookup_api_stats([item.video_id for item in items])
        for item in items:
            stats = api_stats.get(item.video_id)
            if stats:
                _apply_live_stats(item, stats)
            if _needs_live_detail(item):
                try:
                    detail = self._extract(_watch_url(item.video_id), extract_flat=False)
                    _apply_live_detail(item, detail)
                except EngineError:
                    pass
            item.url = _watch_url(item.video_id)
        return items

    def _fill_live_from_rss(self, channel_id: str | None, items: list[LiveStreamItem]) -> None:
        if not items:
            return
        proxies = [
            VideoMetrics(
                video_id=item.video_id,
                title=item.title,
                url=item.url,
                content_type="long",
                view_count=item.view_count,
                upload_date=item.upload_date,
            )
            for item in items
        ]
        self._fill_from_rss(channel_id, proxies)
        by_id = {video.video_id: video for video in proxies}
        for item in items:
            filled = by_id.get(item.video_id)
            if not filled:
                continue
            if item.view_count is None and filled.view_count is not None:
                item.view_count = filled.view_count
            if item.upload_date is None and filled.upload_date:
                item.upload_date = filled.upload_date

    def _regular_upload_median(self, channel_url: str, limit: int) -> float | None:
        videos_info = self._extract_tab(channel_url, "videos", limit)
        videos = self._entries_to_videos(videos_info, hinted="long")
        if videos and all(video.view_count is None for video in videos):
            videos = self._enrich_videos(videos)
        return numeric_median([video.view_count for video in videos])

    def _fill_playlist_stats(self, videos: list[VideoMetrics]) -> list[VideoMetrics]:
        """Fill missing public stats from the optional API; keep flat extraction otherwise."""
        if not videos:
            return videos
        api_stats = self._lookup_api_stats([video.video_id for video in videos])
        if not api_stats:
            return videos
        filled: list[VideoMetrics] = []
        for video in videos:
            stats = api_stats.get(video.video_id)
            if stats:
                _apply_stats(video, stats)
                video.url = _video_url(video.video_id, video.content_type)
            filled.append(video)
        return filled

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
        extra_opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Defense in depth: never hand yt-dlp an unvalidated URL except ytsearch queries
        # constructed internally after keyword validation.
        if not url.startswith("ytsearch"):
            _validate_extract_url(url)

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
        if extra_opts:
            opts.update(extra_opts)
            opts["allowed_extractors"] = ALLOWED_EXTRACTORS
            opts["skip_download"] = True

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
                    published_at=_iso_from_timestamp(_safe_int(entry.get("timestamp"))),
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
        if not any(v.view_count is None or v.upload_date is None or not v.published_at for v in videos):
            return
        rss_url = f"https://{YOUTUBE_RSS_HOST}/feeds/videos.xml?channel_id={channel_id}"
        parsed = urllib.parse.urlparse(rss_url)
        if parsed.scheme != "https" or parsed.hostname != YOUTUBE_RSS_HOST:
            return
        request = urllib.request.Request(  # noqa: S310 - host is pinned to www.youtube.com
            rss_url,
            method="GET",
            headers={"User-Agent": USER_AGENT},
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
                "published_at": published_match.group(1) if published_match else None,
                "upload_date": _normalize_date(published_match.group(1)[:10] if published_match else None),
                "url": link_match.group(1) if link_match else None,
            }
        for video in videos:
            extra = by_id.get(video.video_id)
            if not extra:
                continue
            if video.view_count is None and extra.get("view_count") is not None:
                video.view_count = extra["view_count"]
            video.published_at = video.published_at or extra.get("published_at")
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
                    published_at=snippet.get("publishedAt"),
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
                        "published_at": snippet.get("publishedAt"),
                        "upload_date": _normalize_date((snippet.get("publishedAt") or "")[:10]),
                        "channel_id": snippet.get("channelId"),
                        "channel_title": snippet.get("channelTitle"),
                    }
        except EngineError:
            return {}
        return results

    def _api_get(self, endpoint: str, params: dict[str, str]) -> dict[str, Any]:
        import time

        from tubescout.operations import metric

        start = time.perf_counter()
        error = None
        try:
            return self._request_api(endpoint, params)
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            if self._api_key:
                metric("youtube", endpoint, start, error)

    def _request_api(self, endpoint: str, params: dict[str, str]) -> dict[str, Any]:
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

    def _http_opener(self, validator: Any) -> UrlOpen:
        if self._urlopen_injected:
            return self._urlopen
        return default_urlopen(validator)

    def _fetch_caption_bytes(self, url: str) -> bytes:
        return fetch_https_bytes(
            url,
            validator=validate_caption_url,
            urlopen=self._http_opener(validate_caption_url),
            timeout=20,
            max_bytes=CAPTION_MAX_BYTES,
            error_cls=EngineError,
        )

    def _lookup_api_video_details(self, video_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not self._api_key or not video_ids:
            return {}
        results: dict[str, dict[str, Any]] = {}
        try:
            for offset in range(0, len(video_ids), 50):
                chunk = [video_id for video_id in video_ids[offset : offset + 50] if video_id]
                if not chunk:
                    continue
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
                    results[video_id] = {
                        "title": snippet.get("title"),
                        "description": snippet.get("description"),
                        "view_count": _safe_int(statistics.get("viewCount")),
                        "like_count": _safe_int(statistics.get("likeCount")),
                        "comment_count": _safe_int(statistics.get("commentCount")),
                        "duration_seconds": _iso8601_duration_to_seconds(details.get("duration")),
                        "upload_date": _normalize_date((snippet.get("publishedAt") or "")[:10]),
                        "channel_id": snippet.get("channelId"),
                        "channel_title": snippet.get("channelTitle"),
                        "tags": [str(tag) for tag in (snippet.get("tags") or []) if tag],
                        "categories": [str(snippet["categoryId"])] if snippet.get("categoryId") else [],
                    }
        except EngineError:
            return {}
        return results

    def _comments_via_api(
        self, video_id: str, *, limit: int, sort: str
    ) -> list[VideoComment] | None:
        if not self._api_key:
            return None
        try:
            payload = self._api_get(
                "commentThreads",
                {
                    "part": "snippet",
                    "videoId": video_id,
                    "maxResults": str(min(limit, 100)),
                    "order": "relevance" if sort == "top" else "time",
                    "textFormat": "plainText",
                },
            )
        except EngineError:
            return None
        comments: list[VideoComment] = []
        for item in payload.get("items") or []:
            snippet = ((item.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {}
            text = str(snippet.get("textDisplay") or snippet.get("textOriginal") or "").strip()
            if not text:
                continue
            comments.append(
                VideoComment(
                    comment_id=item.get("id"),
                    author=snippet.get("authorDisplayName"),
                    author_handle=_handle_from_author(
                        snippet.get("authorDisplayName"),
                        snippet.get("authorChannelUrl"),
                    ),
                    text=text,
                    like_count=_safe_int(snippet.get("likeCount")),
                    reply_count=_safe_int((item.get("snippet") or {}).get("totalReplyCount")),
                    timestamp=None,
                    published_at=snippet.get("publishedAt"),
                )
            )
            if len(comments) >= limit:
                break
        return comments

    def _comments_via_ytdlp(self, video_id: str, *, limit: int, sort: str) -> list[VideoComment]:
        info = self._extract(
            _watch_url(video_id),
            extract_flat=False,
            extra_opts={
                "getcomments": True,
                "extractor_args": {
                    "youtube": {
                        "comment_sort": [sort],
                        "max_comments": [str(limit + limit * 2), str(limit), str(limit * 2), "5"],
                    }
                },
            },
        )
        raw_comments = info.get("comments") or []
        replies_by_parent: dict[str, int] = {}
        parents: list[dict[str, Any]] = []
        for item in raw_comments:
            if not isinstance(item, dict):
                continue
            parent = item.get("parent") or "root"
            if parent != "root":
                replies_by_parent[str(parent)] = replies_by_parent.get(str(parent), 0) + 1
                continue
            parents.append(item)
        comments: list[VideoComment] = []
        for item in parents[:limit]:
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            comment_id = str(item.get("id")) if item.get("id") else None
            timestamp = _safe_int(item.get("timestamp"))
            comments.append(
                VideoComment(
                    comment_id=comment_id,
                    author=item.get("author"),
                    author_handle=_handle_from_author(item.get("author"), item.get("author_url")),
                    text=text,
                    like_count=_safe_int(item.get("like_count")),
                    reply_count=replies_by_parent.get(comment_id or "", 0),
                    timestamp=timestamp,
                    published_at=_iso_from_timestamp(timestamp) or item.get("_time_text"),
                )
            )
        return comments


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
        "published_at": _iso_from_timestamp(_safe_int(info.get("timestamp"))),
        "upload_date": _normalize_date(info.get("upload_date")),
        "channel_id": info.get("channel_id"),
        "channel_title": info.get("channel") or info.get("uploader"),
        "webpage_url": info.get("webpage_url"),
    }


def _apply_stats(video: VideoMetrics, stats: dict[str, Any]) -> None:
    video.published_at = stats.get("published_at") or video.published_at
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


YOUTUBE_CATEGORY_NAMES = {
    "1": "Film & Animation",
    "2": "Autos & Vehicles",
    "10": "Music",
    "15": "Pets & Animals",
    "17": "Sports",
    "19": "Travel & Events",
    "20": "Gaming",
    "22": "People & Blogs",
    "23": "Comedy",
    "24": "Entertainment",
    "25": "News & Politics",
    "26": "Howto & Style",
    "27": "Education",
    "28": "Science & Technology",
}


def _api_details_incomplete(stats: dict[str, Any]) -> bool:
    return not stats.get("title") or stats.get("view_count") is None or stats.get("duration_seconds") is None


def _video_details_from_sources(
    video_id: str,
    requested_canonical: str,
    info: dict[str, Any] | None,
    api_stats: dict[str, Any] | None,
) -> VideoDetails:
    info = info or {}
    api_stats = api_stats or {}
    webpage_url = _first_str(info, "webpage_url", "original_url") or requested_canonical
    duration = api_stats.get("duration_seconds")
    if duration is None:
        duration = _safe_int(info.get("duration"))
    hinted = None
    media_type = str(info.get("media_type") or "")
    if media_type == "short" or "/shorts/" in (webpage_url or "") or "/shorts/" in requested_canonical:
        hinted = "short"
    content_type = classify_content_type(url=webpage_url, duration_seconds=duration, hinted=hinted)
    canonical = _video_url(video_id, content_type)
    tags = api_stats.get("tags") or info.get("tags") or []
    categories = info.get("categories") or api_stats.get("categories") or []
    named_categories = [
        YOUTUBE_CATEGORY_NAMES.get(str(item), str(item)) for item in categories if item
    ]
    channel_id = api_stats.get("channel_id") or info.get("channel_id")
    handle = _normalize_handle(_first_str(info, "uploader_id", "channel"))
    channel_url = _first_str(info, "channel_url", "uploader_url")
    if not channel_url and channel_id:
        channel_url = f"https://www.youtube.com/channel/{channel_id}"
    return VideoDetails(
        video_id=video_id,
        title=str(api_stats.get("title") or info.get("title") or video_id),
        url=canonical,
        canonical_url=canonical,
        content_type=content_type,  # type: ignore[arg-type]
        is_short=content_type == "short",
        view_count=api_stats.get("view_count")
        if api_stats.get("view_count") is not None
        else _safe_int(info.get("view_count")),
        like_count=api_stats.get("like_count")
        if api_stats.get("like_count") is not None
        else _safe_int(info.get("like_count")),
        comment_count=api_stats.get("comment_count")
        if api_stats.get("comment_count") is not None
        else _safe_int(info.get("comment_count")),
        duration_seconds=duration,
        upload_date=api_stats.get("upload_date")
        or _normalize_date(info.get("upload_date") or info.get("release_date"))
        or _date_from_timestamp(info.get("timestamp") or info.get("release_timestamp")),
        channel_id=channel_id,
        channel_title=api_stats.get("channel_title") or info.get("channel") or info.get("uploader"),
        channel_handle=handle,
        channel_url=channel_url,
        description=api_stats.get("description") or _first_str(info, "description"),
        tags=[str(tag) for tag in tags if tag],
        categories=named_categories,
    )


def _canonical_video_url(video_id: str, requested: str, info: dict[str, Any]) -> str:
    webpage_url = _first_str(info, "webpage_url") or requested
    duration = _safe_int(info.get("duration"))
    hinted = "short" if "/shorts/" in (webpage_url or "") or "/shorts/" in requested else None
    content_type = classify_content_type(url=webpage_url, duration_seconds=duration, hinted=hinted)
    return _video_url(video_id, content_type)


def _validate_caption_kind(kind: str) -> str:
    cleaned = (kind or "any").strip().lower()
    if cleaned not in {"manual", "auto", "any"}:
        raise ValidationError("kind must be manual, auto, or any.")
    return cleaned


def _validate_comment_sort(sort: str) -> str:
    cleaned = (sort or "top").strip().lower()
    if cleaned == "newest":
        cleaned = "new"
    if cleaned not in {"top", "new"}:
        raise ValidationError("sort must be top or new.")
    return cleaned


def _select_caption_track(
    manual: dict[str, Any],
    automatic: dict[str, Any],
    *,
    requested_lang: str | None,
    kind: str,
    preferred_lang: str | None,
) -> tuple[str, str, list[dict[str, Any]]]:
    pools: list[tuple[str, dict[str, Any]]] = []
    if kind in {"manual", "any"}:
        pools.append(("manual", manual))
    if kind in {"auto", "any"}:
        pools.append(("auto", automatic))
    lang_candidates = _caption_lang_candidates(requested_lang, preferred_lang)
    for selected_kind, pool in pools:
        tracks_by_lang = {
            str(lang): tracks
            for lang, tracks in pool.items()
            if lang != "live_chat" and isinstance(tracks, list)
        }
        for candidate in lang_candidates:
            match = _match_caption_lang(tracks_by_lang, candidate)
            if match:
                return match, selected_kind, tracks_by_lang[match]
        if not requested_lang and tracks_by_lang:
            first_lang = next(iter(tracks_by_lang))
            return first_lang, selected_kind, tracks_by_lang[first_lang]
    raise EngineError("No public caption track matched the requested language or kind.")


def _caption_lang_candidates(requested: str | None, preferred: str | None) -> list[str]:
    candidates: list[str] = []
    for value in (requested, preferred, "en", "zh-TW", "zh-Hant", "zh"):
        if not value:
            continue
        cleaned = value.replace("_", "-")
        for item in (cleaned, cleaned.split("-")[0], f"{cleaned}-orig"):
            if item not in candidates:
                candidates.append(item)
        if requested:
            break
    return candidates


def _match_caption_lang(tracks_by_lang: dict[str, list[dict[str, Any]]], candidate: str) -> str | None:
    lowered = candidate.lower()
    for lang in tracks_by_lang:
        if lang.lower() == lowered:
            return lang
    for lang in tracks_by_lang:
        if lang.lower().startswith(f"{lowered}-") or lang.lower().endswith(f"-{lowered}"):
            return lang
    return None


def _handle_from_author(author: str | None, author_url: str | None) -> str | None:
    if author_url:
        parsed = urllib.parse.urlparse(author_url)
        host = (parsed.hostname or "").lower()
        if host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            segments = [segment for segment in parsed.path.split("/") if segment]
            if segments and segments[0].startswith("@"):
                return segments[0]
    if author and author.startswith("@"):
        return author
    return author


def _validate_extract_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(parsed.path or "")
    segments = [segment for segment in path.split("/") if segment]
    host = (parsed.hostname or "").lower().rstrip(".")
    if host == "www.youtube.com" and segments[:1] == ["hashtag"]:
        validate_hashtag_feed_url(url)
        return
    if host == "www.youtube.com" and segments[:1] == ["playlist"]:
        validate_playlist_url(url)
        return
    validate_youtube_target(url)


def _playlist_position(info: dict[str, Any], video_id: str, fallback: int) -> int:
    for entry in info.get("entries") or []:
        if not entry or str(entry.get("id") or "") != video_id:
            continue
        index = _safe_int(entry.get("playlist_index") or entry.get("playlist_autonumber"))
        if index is not None and index > 0:
            return index
        break
    return fallback


def _hashtag_texts_by_id(info: dict[str, Any]) -> dict[str, str]:
    texts: dict[str, str] = {}
    for entry in info.get("entries") or []:
        if not entry:
            continue
        video_id = entry.get("id")
        if not video_id:
            continue
        parts = [
            str(part)
            for part in (entry.get("title"), entry.get("description"))
            if isinstance(part, str) and part.strip()
        ]
        texts[str(video_id)] = " ".join(parts)
    return texts


def _empty_hashtag_result(
    tag: str,
    url: str,
    *,
    content_filter: str,
    available: bool,
    note: str,
) -> HashtagFeedResult:
    return HashtagFeedResult(
        hashtag=tag,
        url=url,
        available=available,
        note=note,
        sort="recent",
        content_filter=content_filter,
    )


def _safe_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _needs_live_detail(item: LiveStreamItem) -> bool:
    return (
        item.live_status is None
        or item.view_count is None
        or item.duration_seconds is None
        or (item.timestamp is None and item.release_timestamp is None and item.upload_date is None)
    )


def _apply_live_stats(item: LiveStreamItem, stats: dict[str, Any]) -> None:
    if stats.get("title"):
        item.title = str(stats["title"])
    for field in ("view_count", "like_count", "comment_count", "duration_seconds"):
        if stats.get(field) is not None:
            setattr(item, field, stats[field])
    if stats.get("upload_date"):
        item.upload_date = stats["upload_date"]
    if stats.get("channel_id"):
        item.channel_id = stats["channel_id"]
    if stats.get("channel_title"):
        item.channel_title = stats["channel_title"]


def _apply_live_detail(item: LiveStreamItem, info: dict[str, Any]) -> None:
    _apply_live_stats(
        item,
        {
            "title": info.get("title"),
            "view_count": _safe_int(info.get("view_count")),
            "like_count": _safe_int(info.get("like_count")),
            "comment_count": _safe_int(info.get("comment_count")),
            "duration_seconds": _safe_int(info.get("duration")),
            "upload_date": _normalize_date(info.get("upload_date") or info.get("release_date"))
            or _date_from_timestamp(info.get("timestamp") or info.get("release_timestamp")),
            "channel_id": info.get("channel_id"),
            "channel_title": info.get("channel") or info.get("uploader"),
        },
    )
    live_status = _first_str(info, "live_status")
    if live_status:
        item.live_status = live_status
    was_live = _safe_bool(info.get("was_live"))
    if was_live is not None:
        item.was_live = was_live
    is_live = _safe_bool(info.get("is_live"))
    if is_live is not None:
        item.is_live = is_live
    timestamp = _safe_int(info.get("timestamp"))
    if timestamp is not None:
        item.timestamp = timestamp
    release_timestamp = _safe_int(info.get("release_timestamp"))
    if release_timestamp is not None:
        item.release_timestamp = release_timestamp
    if item.upload_date is None:
        item.upload_date = _date_from_timestamp(item.timestamp or item.release_timestamp)


def _iso_from_timestamp(value: int | None) -> str | None:
    if value is None or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc).replace(microsecond=0).isoformat()
    except (OverflowError, OSError, ValueError):
        return None
