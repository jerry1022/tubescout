"""High-level TubeScout operations shared by the CLI and MCP server."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from tubescout.analytics import apply_search_outliers, sort_videos, top_outliers
from tubescout.engine import YoutubeEngine
from tubescout.formatters import channel_payload
from tubescout.i18n import normalize_lang
from tubescout.insights import growth
from tubescout.models import (
    ChannelLiveResult,
    ChannelStats,
    CommentsResult,
    HashtagFeedResult,
    PlaylistResult,
    ResolveResult,
    SnapshotResult,
    SuggestResult,
    TranscriptResult,
    VideoDetails,
    VideoMetrics,
)
from tubescout.storage import delta_against_latest, save_snapshot
from tubescout.validate import ValidationError, validate_youtube_target

_ENGINE: YoutubeEngine | None = None


def get_engine() -> YoutubeEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = YoutubeEngine()
    return _ENGINE


def set_engine(engine: YoutubeEngine | None) -> None:
    global _ENGINE
    _ENGINE = engine


def channel_stats(target: str, limit: int = 12) -> ChannelStats:
    return get_engine().fetch_channel(target, limit=limit)


def channel_outliers(target: str, limit: int = 12, top: int = 10) -> dict[str, Any]:
    channel = channel_stats(target, limit=limit)
    return {
        "channel": channel_payload(channel, include_outliers=False),
        "outliers": [video.to_dict() for video in top_outliers(channel, limit=top)],
    }


def search_videos(
    query: str,
    *,
    limit: int = 10,
    lang: str | None = None,
    region: str | None = None,
    content_filter: str = "all",
    sort: str = "views",
) -> list[VideoMetrics]:
    if content_filter not in {"all", "shorts", "long"}:
        raise ValidationError("content filter must be all, shorts, or long.")
    if sort not in {"views", "date", "likes", "outlier"}:
        raise ValidationError("sort must be views, date, likes, or outlier.")
    videos = get_engine().search_videos(
        query,
        limit=limit,
        lang=lang,
        region=region,
        content_filter=content_filter,
    )
    apply_search_outliers(videos)
    return sort_videos(videos, sort)


def compare_channels(targets: list[str], limit: int = 12) -> list[ChannelStats]:
    if not 2 <= len(targets) <= 6:
        raise ValidationError("Compare requires 2 to 6 public channels.")
    for target in targets:
        validate_youtube_target(target)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = pool.map(lambda target: channel_stats(target, limit=limit), dict.fromkeys(targets))
        by_target = dict(zip(dict.fromkeys(targets), results, strict=True))
    return [by_target[target] for target in targets]


def snapshot_channel(
    target: str, *, limit: int = 12, db_path: str | None = None
) -> SnapshotResult:
    channel = channel_stats(target, limit=limit)
    return save_snapshot(channel, db_path=db_path)


def weekly_report(
    target: str,
    *,
    lang: str = "en",
    limit: int = 12,
    db_path: str | None = None,
) -> dict[str, Any]:
    lang = normalize_lang(lang)
    channel = channel_stats(target, limit=limit)
    snapshot = delta_against_latest(channel, db_path=db_path, weekly=True)
    return {
        "lang": lang,
        "channel": channel,
        "snapshot": snapshot,
        "growth": growth(snapshot),
    }


def resolve_url(target: str) -> ResolveResult:
    engine = get_engine()
    resolver = getattr(engine, "resolve_target", None)
    if callable(resolver):
        return resolver(target)
    from tubescout.validate import validate_resolve_target

    parsed = validate_resolve_target(target)
    return ResolveResult(
        kind=parsed.kind,
        raw=parsed.raw,
        canonical_url=parsed.canonical_url,
        video_id=parsed.video_id,
        channel_id=parsed.channel_id,
        handle=parsed.handle,
    )


def video_details(target: str) -> VideoDetails:
    return get_engine().fetch_video(target)


def videos_batch(targets: list[str]) -> list[VideoDetails]:
    if not 1 <= len(targets) <= 50:
        raise ValidationError("Provide 1 to 50 video IDs or URLs.")
    return get_engine().fetch_videos(targets)


def video_transcript(
    target: str,
    *,
    lang: str | None = None,
    kind: str = "any",
) -> TranscriptResult:
    if kind not in {"manual", "auto", "any"}:
        raise ValidationError("kind must be manual, auto, or any.")
    return get_engine().fetch_transcript(target, lang=lang, kind=kind)


def video_comments(
    target: str,
    *,
    limit: int = 30,
    sort: str = "top",
    questions_only: bool = False,
) -> CommentsResult:
    if sort not in {"top", "new", "newest"}:
        raise ValidationError("sort must be top or new.")
    return get_engine().fetch_comments(
        target,
        limit=limit,
        sort=sort,
        questions_only=questions_only,
    )


def search_suggest(
    query: str,
    *,
    lang: str | None = None,
    region: str | None = None,
) -> SuggestResult:
    return get_engine().search_suggest(query, lang=lang, region=region)


def hashtag_videos(
    tag: str,
    *,
    limit: int = 30,
    content_filter: str = "all",
    sort: str = "recent",
) -> HashtagFeedResult:
    if content_filter not in {"all", "shorts", "long"}:
        raise ValidationError("content filter must be all, shorts, or long.")
    if sort not in {"recent", "views", "outlier"}:
        raise ValidationError("sort must be recent, views, or outlier.")
    result = get_engine().fetch_hashtag_feed(
        tag,
        limit=limit,
        content_filter=content_filter,
    )
    apply_search_outliers(result.videos)
    sort_key = "date" if sort == "recent" else sort
    result.videos = sort_videos(result.videos, sort_key)
    result.sort = sort
    return result


def playlist_videos(target: str, *, limit: int = 50) -> PlaylistResult:
    return get_engine().fetch_playlist(target, limit=limit)


def channel_live(target: str, *, limit: int = 12, tz: str = "UTC") -> ChannelLiveResult:
    from tubescout.validate import validate_channel_target, validate_timezone

    validate_channel_target(target)
    tz_name = validate_timezone(tz)
    return get_engine().fetch_channel_live(target, limit=limit, tz=tz_name)
