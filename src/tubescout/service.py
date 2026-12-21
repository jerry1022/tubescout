"""High-level TubeScout operations shared by the CLI and MCP server."""

from __future__ import annotations

from typing import Any

from tubescout.analytics import apply_search_outliers, sort_videos, top_outliers
from tubescout.engine import YoutubeEngine
from tubescout.formatters import channel_payload
from tubescout.i18n import normalize_lang
from tubescout.models import ChannelStats, SnapshotResult, VideoMetrics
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
    return [channel_stats(target, limit=limit) for target in targets]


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
    snapshot = delta_against_latest(channel, db_path=db_path)
    return {
        "lang": lang,
        "channel": channel,
        "snapshot": snapshot,
    }
