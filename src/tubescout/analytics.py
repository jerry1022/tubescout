"""Median, outlier, cadence, and Shorts vs long-form analytics."""

from __future__ import annotations

import re
from datetime import datetime
from statistics import median

from tubescout.models import (
    ChannelStats,
    HashtagCount,
    PlaylistSequenceInsight,
    PlaylistVideo,
    TypeStats,
    VideoMetrics,
)

HASHTAG_IN_TEXT_RE = re.compile(r"#(\w+)", re.UNICODE)
CO_HASHTAG_LIMIT = 10
HASHTAG_TOKEN_MAX = 100

SHORTS_MAX_SECONDS = 180


def classify_content_type(
    *,
    url: str | None = None,
    duration_seconds: int | None = None,
    hinted: str | None = None,
) -> str:
    if hinted in {"short", "long"}:
        return hinted
    if url and "/shorts/" in url:
        return "short"
    if duration_seconds is not None and 0 < duration_seconds <= SHORTS_MAX_SECONDS:
        return "short"
    return "long"


def numeric_median(values: list[int | float | None]) -> float | None:
    cleaned = [float(value) for value in values if value is not None]
    if not cleaned:
        return None
    return float(median(cleaned))


def outlier_score(views: int | None, channel_median: float | None) -> float | None:
    if views is None or channel_median is None or channel_median <= 0:
        return None
    return round(views / channel_median, 2)


def parse_upload_date(value: str | None) -> datetime | None:
    if not value:
        return None
    digits = value.replace("-", "")
    if len(digits) != 8 or not digits.isdigit():
        return None
    try:
        return datetime.strptime(digits, "%Y%m%d")
    except ValueError:
        return None


def cadence_per_week(videos: list[VideoMetrics]) -> float | None:
    dates = [parse_upload_date(video.upload_date) for video in videos]
    present = sorted(date for date in dates if date is not None)
    if len(present) < 2:
        return None
    span_days = (present[-1] - present[0]).days
    if span_days <= 0:
        return float(len(present))
    weeks = span_days / 7.0
    return round((len(present) - 1) / weeks, 2)


def summarize_videos(videos: list[VideoMetrics]) -> TypeStats:
    return TypeStats(
        count=len(videos),
        median_views=numeric_median([video.view_count for video in videos]),
        median_likes=numeric_median([video.like_count for video in videos]),
        median_comments=numeric_median([video.comment_count for video in videos]),
        median_duration_seconds=numeric_median([video.duration_seconds for video in videos]),
        cadence_per_week=cadence_per_week(videos),
    )


def apply_outlier_scores(videos: list[VideoMetrics], channel_median: float | None) -> None:
    for video in videos:
        video.outlier_score = outlier_score(video.view_count, channel_median)


def enrich_channel_stats(channel: ChannelStats) -> ChannelStats:
    channel.shorts_stats = summarize_videos(channel.shorts)
    channel.long_form_stats = summarize_videos(channel.long_form)
    apply_outlier_scores(channel.shorts, channel.shorts_stats.median_views)
    apply_outlier_scores(channel.long_form, channel.long_form_stats.median_views)
    return channel


def top_outliers(channel: ChannelStats, limit: int = 5) -> list[VideoMetrics]:
    combined = [*channel.shorts, *channel.long_form]
    ranked = [video for video in combined if video.outlier_score is not None]
    ranked.sort(key=lambda video: video.outlier_score or 0.0, reverse=True)
    return ranked[:limit]


def sort_videos(videos: list[VideoMetrics], sort: str) -> list[VideoMetrics]:
    key_map = {
        "views": lambda video: video.view_count or 0,
        "likes": lambda video: video.like_count or 0,
        "date": lambda video: video.upload_date or "",
        "outlier": lambda video: video.outlier_score or 0.0,
    }
    key = key_map.get(sort, key_map["views"])
    return sorted(videos, key=key, reverse=True)


def apply_search_outliers(videos: list[VideoMetrics]) -> list[VideoMetrics]:
    shorts = [video for video in videos if video.content_type == "short"]
    longs = [video for video in videos if video.content_type == "long"]
    apply_outlier_scores(shorts, numeric_median([video.view_count for video in shorts]))
    apply_outlier_scores(longs, numeric_median([video.view_count for video in longs]))
    return videos


def extract_hashtags_from_text(text: str | None) -> list[str]:
    found: list[str] = []
    for match in HASHTAG_IN_TEXT_RE.finditer(text or ""):
        tag = match.group(1)
        if not tag or len(tag) > HASHTAG_TOKEN_MAX:
            continue
        if all(char == "_" or char.isalnum() for char in tag):
            found.append(tag)
    return found


def top_co_hashtags(
    texts: list[str],
    queried: str,
    *,
    limit: int = CO_HASHTAG_LIMIT,
) -> list[HashtagCount]:
    queried_key = queried.casefold()
    counts: dict[str, int] = {}
    display: dict[str, str] = {}
    for text in texts:
        seen: set[str] = set()
        for tag in extract_hashtags_from_text(text):
            key = tag.casefold()
            if key == queried_key or key in seen:
                continue
            seen.add(key)
            counts[key] = counts.get(key, 0) + 1
            display.setdefault(key, tag)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [HashtagCount(tag=display[key], count=count) for key, count in ranked[:limit]]


PLAYLIST_INSIGHT_NOTE = (
    "Public-data estimate from sampled playlist order and public view counts. "
    "This is not YouTube Studio analytics."
)


def playlist_total_runtime(videos: list[VideoMetrics]) -> int | None:
    durations = [video.duration_seconds for video in videos if video.duration_seconds is not None]
    if not durations:
        return None
    return int(sum(durations))


def playlist_sequence_insight(items: list[PlaylistVideo]) -> PlaylistSequenceInsight:
    """Estimate which playlist positions perform best and whether views drop along order."""
    viewed = [item for item in items if item.video.view_count is not None]
    ranked = sorted(viewed, key=lambda item: item.video.view_count or 0, reverse=True)
    best_positions = [
        {
            "position": item.position,
            "video_id": item.video.video_id,
            "title": item.video.title,
            "views": item.video.view_count,
            "outlier_score": item.video.outlier_score,
        }
        for item in ranked[:3]
    ]
    if len(viewed) < 4:
        return PlaylistSequenceInsight(
            best_positions=best_positions,
            trend="insufficient",
            note=PLAYLIST_INSIGHT_NOTE,
        )

    midpoint = len(items) // 2
    first_half = [item.video.view_count for item in items[:midpoint] if item.video.view_count is not None]
    second_half = [item.video.view_count for item in items[midpoint:] if item.video.view_count is not None]
    first_median = numeric_median(first_half)
    second_median = numeric_median(second_half)
    trend: str = "insufficient"
    if first_median is not None and second_median is not None and first_median > 0:
        ratio = second_median / first_median
        if ratio < 0.8:
            trend = "declining"
        elif ratio > 1.2:
            trend = "rising"
        else:
            trend = "flat"
    return PlaylistSequenceInsight(
        best_positions=best_positions,
        first_half_median_views=first_median,
        second_half_median_views=second_median,
        trend=trend,  # type: ignore[arg-type]
        note=PLAYLIST_INSIGHT_NOTE,
    )
