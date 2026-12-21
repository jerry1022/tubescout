"""Shared data models for TubeScout analytics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

ContentType = Literal["short", "long"]
OutputMode = Literal["text", "json", "markdown"]
ReportLang = Literal["en", "zh-TW"]
SearchFilter = Literal["all", "shorts", "long"]
SearchSort = Literal["views", "date", "likes", "outlier"]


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
