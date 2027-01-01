"""Shared data models for TubeScout analytics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

ContentType = Literal["short", "long"]
OutputMode = Literal["text", "json", "markdown"]
ReportLang = Literal["en", "zh-TW"]
SearchFilter = Literal["all", "shorts", "long"]
SearchSort = Literal["views", "date", "likes", "outlier"]
CaptionKind = Literal["manual", "auto", "any"]
TranscriptFormat = Literal["text", "timestamps", "json"]
CommentSort = Literal["top", "new"]
HashtagSort = Literal["recent", "views", "outlier"]
PlaylistTrend = Literal["declining", "rising", "flat", "insufficient"]
LiveStreamStatus = Literal["upcoming", "live_now", "past_live", "unknown"]


@dataclass
class VideoMetrics:
    video_id: str
    title: str
    url: str
    content_type: ContentType
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    duration_seconds: int | None = None
    upload_date: str | None = None
    channel_id: str | None = None
    channel_title: str | None = None
    outlier_score: float | None = None
    published_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TypeStats:
    count: int = 0
    median_views: float | None = None
    median_likes: float | None = None
    median_comments: float | None = None
    median_duration_seconds: float | None = None
    cadence_per_week: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ChannelStats:
    channel_id: str | None
    title: str
    handle: str | None
    url: str
    subscriber_count: int | None
    description: str | None
    shorts: list[VideoMetrics] = field(default_factory=list)
    long_form: list[VideoMetrics] = field(default_factory=list)
    shorts_stats: TypeStats = field(default_factory=TypeStats)
    long_form_stats: TypeStats = field(default_factory=TypeStats)

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "title": self.title,
            "handle": self.handle,
            "url": self.url,
            "subscriber_count": self.subscriber_count,
            "description": self.description,
            "shorts": [video.to_dict() for video in self.shorts],
            "long_form": [video.to_dict() for video in self.long_form],
            "shorts_stats": self.shorts_stats.to_dict(),
            "long_form_stats": self.long_form_stats.to_dict(),
        }


@dataclass
class VideoDelta:
    video_id: str
    title: str
    content_type: ContentType
    views_delta: int | None
    likes_delta: int | None
    comments_delta: int | None
    previous_views: int | None
    current_views: int | None
    first_seen: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SnapshotResult:
    snapshot_id: int
    captured_at: str
    channel: ChannelStats
    previous_captured_at: str | None
    subscriber_delta: int | None
    video_deltas: list[VideoDelta] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "captured_at": self.captured_at,
            "previous_captured_at": self.previous_captured_at,
            "subscriber_delta": self.subscriber_delta,
            "channel": self.channel.to_dict(),
            "video_deltas": [delta.to_dict() for delta in self.video_deltas],
        }


@dataclass
class VideoDetails:
    video_id: str
    title: str
    url: str
    canonical_url: str
    content_type: ContentType
    is_short: bool
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    duration_seconds: int | None = None
    upload_date: str | None = None
    channel_id: str | None = None
    channel_title: str | None = None
    channel_handle: str | None = None
    channel_url: str | None = None
    description: str | None = None
    tags: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TranscriptSegment:
    start_seconds: float
    end_seconds: float | None
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TranscriptResult:
    video_id: str
    canonical_url: str
    language: str
    kind: str
    source_format: str
    text: str
    segments: list[TranscriptSegment] = field(default_factory=list)
    available_languages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "canonical_url": self.canonical_url,
            "language": self.language,
            "kind": self.kind,
            "source_format": self.source_format,
            "text": self.text,
            "segments": [segment.to_dict() for segment in self.segments],
            "available_languages": list(self.available_languages),
        }


@dataclass
class VideoComment:
    comment_id: str | None
    author: str | None
    author_handle: str | None
    text: str
    like_count: int | None = None
    reply_count: int | None = None
    timestamp: int | None = None
    published_at: str | None = None
    is_question: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CommentsResult:
    video_id: str
    canonical_url: str
    sort: str
    comments: list[VideoComment] = field(default_factory=list)
    viewer_questions: list[VideoComment] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "canonical_url": self.canonical_url,
            "sort": self.sort,
            "comments": [comment.to_dict() for comment in self.comments],
            "viewer_questions": [comment.to_dict() for comment in self.viewer_questions],
        }


@dataclass
class SuggestResult:
    query: str
    lang: str | None
    region: str | None
    suggestions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResolveResult:
    kind: str
    raw: str
    canonical_url: str
    video_id: str | None = None
    channel_id: str | None = None
    handle: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HashtagCount:
    tag: str
    count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HashtagFeedResult:
    hashtag: str
    url: str
    available: bool
    note: str | None
    sort: str
    content_filter: str
    videos: list[VideoMetrics] = field(default_factory=list)
    shorts_count: int = 0
    long_form_count: int = 0
    shorts_median_views: float | None = None
    long_form_median_views: float | None = None
    co_hashtags: list[HashtagCount] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        videos = []
        for video in self.videos:
            item = video.to_dict()
            item["id"] = video.video_id
            item["channel"] = video.channel_title
            item["views"] = video.view_count
            item["duration"] = video.duration_seconds
            item["is_short"] = video.content_type == "short"
            videos.append(item)
        return {
            "hashtag": self.hashtag,
            "url": self.url,
            "available": self.available,
            "note": self.note,
            "sort": self.sort,
            "content_filter": self.content_filter,
            "summary": {
                "count": len(self.videos),
                "shorts_count": self.shorts_count,
                "long_form_count": self.long_form_count,
                "shorts_median_views": self.shorts_median_views,
                "long_form_median_views": self.long_form_median_views,
            },
            "co_hashtags": [item.to_dict() for item in self.co_hashtags],
            "videos": videos,
        }


@dataclass
class PlaylistVideo:
    position: int
    video: VideoMetrics

    def to_dict(self) -> dict[str, Any]:
        item = self.video.to_dict()
        item["position"] = self.position
        item["id"] = self.video.video_id
        item["views"] = self.video.view_count
        item["duration"] = self.video.duration_seconds
        item["is_short"] = self.video.content_type == "short"
        return item


@dataclass
class PlaylistSequenceInsight:
    best_positions: list[dict[str, Any]] = field(default_factory=list)
    first_half_median_views: float | None = None
    second_half_median_views: float | None = None
    trend: PlaylistTrend = "insufficient"
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PlaylistResult:
    playlist_id: str
    url: str
    title: str | None
    owner: str | None
    owner_id: str | None
    item_count: int | None
    sampled_count: int
    videos: list[PlaylistVideo] = field(default_factory=list)
    shorts_count: int = 0
    long_form_count: int = 0
    shorts_median_views: float | None = None
    long_form_median_views: float | None = None
    median_views: float | None = None
    total_runtime_seconds: int | None = None
    sequence_insight: PlaylistSequenceInsight = field(default_factory=PlaylistSequenceInsight)
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "playlist_id": self.playlist_id,
            "url": self.url,
            "title": self.title,
            "owner": self.owner,
            "owner_id": self.owner_id,
            "item_count": self.item_count,
            "sampled_count": self.sampled_count,
            "summary": {
                "sampled_count": self.sampled_count,
                "shorts_count": self.shorts_count,
                "long_form_count": self.long_form_count,
                "median_views": self.median_views,
                "shorts_median_views": self.shorts_median_views,
                "long_form_median_views": self.long_form_median_views,
                "total_runtime_seconds": self.total_runtime_seconds,
            },
            "sequence_insight": self.sequence_insight.to_dict(),
            "note": self.note,
            "videos": [item.to_dict() for item in self.videos],
        }


@dataclass
class LiveStreamItem:
    video_id: str
    title: str
    url: str
    status: LiveStreamStatus = "unknown"
    live_status: str | None = None
    was_live: bool | None = None
    is_live: bool | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    duration_seconds: int | None = None
    upload_date: str | None = None
    timestamp: int | None = None
    release_timestamp: int | None = None
    scheduled_at: str | None = None
    published_at: str | None = None
    channel_id: str | None = None
    channel_title: str | None = None
    outlier_score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["id"] = self.video_id
        payload["views"] = self.view_count
        payload["duration"] = self.duration_seconds
        return payload


@dataclass
class LiveScheduleBucket:
    key: int
    count: int
    median_views: float | None = None
    name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.name is None:
            payload.pop("name", None)
        return payload


@dataclass
class ChannelLiveResult:
    channel_id: str | None
    title: str
    handle: str | None
    url: str
    streams_url: str
    tz: str
    available: bool
    note: str | None
    streams: list[LiveStreamItem] = field(default_factory=list)
    sampled_count: int = 0
    upcoming_count: int = 0
    live_now_count: int = 0
    past_live_count: int = 0
    unknown_count: int = 0
    past_live_median_views: float | None = None
    regular_upload_median_views: float | None = None
    past_vs_regular_ratio: float | None = None
    best_weekday: LiveScheduleBucket | None = None
    best_hour: LiveScheduleBucket | None = None
    weekdays: list[LiveScheduleBucket] = field(default_factory=list)
    hours: list[LiveScheduleBucket] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "title": self.title,
            "handle": self.handle,
            "url": self.url,
            "streams_url": self.streams_url,
            "tz": self.tz,
            "available": self.available,
            "note": self.note,
            "summary": {
                "sampled_count": self.sampled_count,
                "upcoming_count": self.upcoming_count,
                "live_now_count": self.live_now_count,
                "past_live_count": self.past_live_count,
                "unknown_count": self.unknown_count,
                "past_live_median_views": self.past_live_median_views,
                "regular_upload_median_views": self.regular_upload_median_views,
                "past_vs_regular_ratio": self.past_vs_regular_ratio,
                "best_weekday": self.best_weekday.to_dict() if self.best_weekday else None,
                "best_hour": self.best_hour.to_dict() if self.best_hour else None,
            },
            "weekdays": [item.to_dict() for item in self.weekdays],
            "hours": [item.to_dict() for item in self.hours],
            "streams": [item.to_dict() for item in self.streams],
        }
