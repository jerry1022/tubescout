"""Shared offline fixtures. Tests never hit YouTube."""

from __future__ import annotations

from typing import Any

from tubescout.analytics import enrich_channel_stats
from tubescout.models import ChannelStats, VideoMetrics


def make_video(
    video_id: str,
    title: str,
    content_type: str,
    views: int,
    likes: int,
    comments: int,
    duration: int,
    upload_date: str,
) -> VideoMetrics:
    url = (
        f"https://www.youtube.com/shorts/{video_id}"
        if content_type == "short"
        else f"https://www.youtube.com/watch?v={video_id}"
    )
    return VideoMetrics(
        video_id=video_id,
        title=title,
        url=url,
        content_type=content_type,  # type: ignore[arg-type]
        view_count=views,
        like_count=likes,
        comment_count=comments,
        duration_seconds=duration,
        upload_date=upload_date,
        channel_id="UCabcdefghijklmnopqrstuv",
        channel_title="Demo Channel",
    )


def sample_channel(multiplier: int = 1, title: str = "Demo Channel") -> ChannelStats:
    shorts = [
        make_video("short000001", "Breakout Short", "short", 3400 * multiplier, 200, 20, 28, "2026-12-14"),
        make_video("short000002", "Typical Short", "short", 1000 * multiplier, 80, 8, 22, "2026-12-10"),
        make_video("short000003", "Quiet Short", "short", 800 * multiplier, 40, 4, 18, "2026-12-03"),
    ]
    longs = [
        make_video("long0000001", "Deep Dive", "long", 5000 * multiplier, 300, 40, 720, "2026-12-12"),
        make_video("long0000002", "Weekly Recap", "long", 2000 * multiplier, 120, 15, 540, "2026-12-05"),
        make_video("long0000003", "Tutorial", "long", 1500 * multiplier, 90, 10, 610, "2026-11-28"),
    ]
    channel = ChannelStats(
        channel_id="UCabcdefghijklmnopqrstuv" if multiplier == 1 else "UCzyxwvutsrqponmlkjihgfe",
        title=title,
        handle="@demo" if multiplier == 1 else "@rival",
        url="https://www.youtube.com/@demo" if multiplier == 1 else "https://www.youtube.com/@rival",
        subscriber_count=12000 * multiplier,
        description="Public demo channel",
        shorts=shorts,
        long_form=longs,
    )
    return enrich_channel_stats(channel)


class FakeEngine:
    def __init__(self) -> None:
        self.channels = {
            "@demo": sample_channel(1, "Demo Channel"),
            "@rival": sample_channel(2, "Rival Channel"),
            "UCabcdefghijklmnopqrstuv": sample_channel(1, "Demo Channel"),
        }
        self.search_results = [
            make_video("search00001", "AI Shorts TW", "short", 9000, 400, 50, 35, "2026-12-18"),
            make_video("search00002", "Long interview", "long", 3000, 90, 12, 800, "2026-12-01"),
            make_video("search00003", "Another short", "short", 1500, 70, 9, 19, "2026-12-11"),
        ]

    def fetch_channel(self, target: str, limit: int = 12) -> ChannelStats:
        from tubescout.validate import validate_youtube_target

        parsed = validate_youtube_target(target)
        if parsed.handle and parsed.handle in self.channels:
            channel = self.channels[parsed.handle]
        elif parsed.channel_id and parsed.channel_id in self.channels:
            channel = self.channels[parsed.channel_id]
        else:
            channel = sample_channel(1, "Demo Channel")
        channel.shorts = channel.shorts[:limit]
        channel.long_form = channel.long_form[:limit]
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
        from tubescout.validate import validate_search_query

        validate_search_query(query)
        videos = list(self.search_results)
        if content_filter == "shorts":
            videos = [video for video in videos if video.content_type == "short"]
        elif content_filter == "long":
            videos = [video for video in videos if video.content_type == "long"]
        _ = (lang, region)
        return videos[:limit]


class FakeYDL:
    """Minimal YoutubeDL stand-in keyed by URL."""

    catalog: dict[str, dict[str, Any]] = {}

    def __init__(self, opts: dict[str, Any] | None = None) -> None:
        self.opts = opts or {}

    def __enter__(self) -> FakeYDL:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
        _ = download
        if url not in self.catalog:
            raise RuntimeError(f"unexpected extract URL: {url}")
        return self.catalog[url]
