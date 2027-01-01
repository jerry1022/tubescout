"""Median, outlier, cadence, and Shorts vs long-form analytics."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from statistics import median
from zoneinfo import ZoneInfo

from tubescout.models import (
    ChannelLiveResult,
    ChannelStats,
    HashtagCount,
    LiveScheduleBucket,
    LiveStreamItem,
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


LIVE_SAMPLE_NOTE = (
    "Live and premiere analytics use public /streams metadata only. "
    "Concurrent viewer counts, live chat, Super Chat, and YouTube Studio metrics "
    "are not available through this path."
)
WEEKDAY_NAMES = {
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
    7: "Sunday",
}
SCHEDULE_MIN_SAMPLES = 2


def classify_live_status(
    *,
    live_status: str | None = None,
    was_live: bool | None = None,
    is_live: bool | None = None,
    release_timestamp: int | None = None,
    now: datetime | None = None,
) -> str:
    """Classify a public stream as upcoming, live now, past live, or unknown."""
    status = (live_status or "").strip().lower()
    if status == "is_live" or is_live is True:
        return "live_now"
    if status == "is_upcoming":
        return "upcoming"
    if status in {"was_live", "post_live"} or was_live is True:
        return "past_live"
    if release_timestamp is not None and release_timestamp > 0 and was_live is not True:
        current = now or datetime.now(timezone.utc)
        try:
            scheduled = datetime.fromtimestamp(release_timestamp, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            scheduled = None
        if scheduled is not None and scheduled > current and is_live is not True:
            return "upcoming"
    return "unknown"


def apply_live_outlier_scores(streams: list[LiveStreamItem], past_median: float | None) -> None:
    for item in streams:
        item.outlier_score = outlier_score(item.view_count, past_median)


def stream_event_datetime(item: LiveStreamItem, tz_name: str) -> datetime | None:
    """Return the stream's public start/publish instant in the requested timezone."""
    stamp = item.timestamp or item.release_timestamp
    if stamp is not None and stamp > 0:
        try:
            instant = datetime.fromtimestamp(stamp, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            instant = None
        if instant is not None:
            return instant.astimezone(ZoneInfo(tz_name))
    parsed = parse_upload_date(item.upload_date)
    if parsed is None:
        return None
    return parsed.replace(tzinfo=ZoneInfo(tz_name))


def summarize_live_schedule(
    streams: list[LiveStreamItem],
    tz_name: str,
) -> tuple[
    LiveScheduleBucket | None,
    LiveScheduleBucket | None,
    list[LiveScheduleBucket],
    list[LiveScheduleBucket],
]:
    """Rank past-stream weekdays and hours by median public views."""
    weekday_views: dict[int, list[int]] = {}
    hour_views: dict[int, list[int]] = {}
    for item in streams:
        if item.status != "past_live" or item.view_count is None:
            continue
        instant = stream_event_datetime(item, tz_name)
        if instant is None:
            continue
        weekday_views.setdefault(instant.isoweekday(), []).append(item.view_count)
        if item.timestamp or item.release_timestamp:
            hour_views.setdefault(instant.hour, []).append(item.view_count)

    weekdays = [
        LiveScheduleBucket(
            key=day,
            count=len(values),
            median_views=numeric_median(values),
            name=WEEKDAY_NAMES.get(day),
        )
        for day, values in weekday_views.items()
    ]
    weekdays.sort(key=lambda row: (-(row.median_views or 0.0), row.key))
    hours = [
        LiveScheduleBucket(key=hour, count=len(values), median_views=numeric_median(values))
        for hour, values in hour_views.items()
    ]
    hours.sort(key=lambda row: (-(row.median_views or 0.0), row.key))
    best_weekday = next((row for row in weekdays if row.count >= SCHEDULE_MIN_SAMPLES), None)
    best_hour = next((row for row in hours if row.count >= SCHEDULE_MIN_SAMPLES), None)
    return best_weekday, best_hour, weekdays, hours


def enrich_channel_live(
    result: ChannelLiveResult,
    *,
    regular_upload_median_views: float | None = None,
) -> ChannelLiveResult:
    past = [item for item in result.streams if item.status == "past_live"]
    result.sampled_count = len(result.streams)
    result.upcoming_count = sum(1 for item in result.streams if item.status == "upcoming")
    result.live_now_count = sum(1 for item in result.streams if item.status == "live_now")
    result.past_live_count = len(past)
    result.unknown_count = sum(1 for item in result.streams if item.status == "unknown")
    result.past_live_median_views = numeric_median([item.view_count for item in past])
    result.regular_upload_median_views = regular_upload_median_views
    if (
        result.past_live_median_views is not None
        and regular_upload_median_views is not None
        and regular_upload_median_views > 0
    ):
        result.past_vs_regular_ratio = round(
            result.past_live_median_views / regular_upload_median_views, 2
        )
    else:
        result.past_vs_regular_ratio = None
    apply_live_outlier_scores(result.streams, result.past_live_median_views)
    best_weekday, best_hour, weekdays, hours = summarize_live_schedule(result.streams, result.tz)
    result.best_weekday = best_weekday
    result.best_hour = best_hour
    result.weekdays = weekdays
    result.hours = hours
    return result
