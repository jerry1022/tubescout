"""Shared offline fixtures. Tests never hit YouTube."""

from __future__ import annotations

from typing import Any

from tubescout.analytics import (
    LIVE_SAMPLE_NOTE,
    apply_search_outliers,
    enrich_channel_live,
    enrich_channel_stats,
    numeric_median,
    playlist_sequence_insight,
    playlist_total_runtime,
    top_co_hashtags,
)
from tubescout.models import (
    ChannelLiveResult,
    ChannelStats,
    CommentsResult,
    HashtagCount,
    HashtagFeedResult,
    LiveStreamItem,
    PlaylistResult,
    PlaylistVideo,
    ResolveResult,
    SuggestResult,
    TranscriptResult,
    TranscriptSegment,
    VideoComment,
    VideoDetails,
    VideoMetrics,
)
from tubescout.questions import is_viewer_question
from tubescout.validate import validate_resolve_target, validate_suggest_query, validate_video_target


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
        self.hashtag_results = [
            make_video("hashshort01", "AI demo #Shorts #台灣", "short", 3400, 200, 20, 28, "2026-12-18"),
            make_video("hashshort02", "Quiet AI clip #Shorts", "short", 1000, 80, 8, 22, "2026-12-10"),
            make_video("hashlong001", "AI long interview #Podcast", "long", 5000, 300, 40, 720, "2026-12-12"),
            make_video("hashlong002", "Weekly AI recap #Podcast", "long", 2000, 120, 15, 540, "2026-12-05"),
        ]
        self.hashtag_texts = [
            "AI demo #Shorts #台灣",
            "Quiet AI clip #Shorts",
            "AI long interview #Podcast",
            "Weekly AI recap #Podcast #Shorts",
        ]
        self.playlist_id = "PLdemoPlaylist01"
        self.playlist_results = [
            make_video("plistshort1", "Playlist Short A", "short", 3400, 200, 20, 28, "2026-12-18"),
            make_video("plistshort2", "Playlist Short B", "short", 1000, 80, 8, 22, "2026-12-10"),
            make_video("plistlong01", "Playlist Long A", "long", 800, 40, 4, 720, "2026-12-12"),
            make_video("plistlong02", "Playlist Long B", "long", 400, 20, 2, 540, "2026-12-05"),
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
        video_id = parsed.video_id or "dQw4w9wgGcQ"
        is_short = video_id.startswith("short") or "/shorts/" in parsed.canonical_url
        canonical = (
            f"https://www.youtube.com/shorts/{video_id}"
            if is_short
            else f"https://www.youtube.com/watch?v={video_id}"
        )
        return VideoDetails(
            video_id=video_id,
            title="Breakout Short" if is_short else "Deep Dive",
            url=canonical,
            canonical_url=canonical,
            content_type="short" if is_short else "long",
            is_short=is_short,
            view_count=3400 if is_short else 5000,
            like_count=200 if is_short else 300,
            comment_count=20 if is_short else 40,
            duration_seconds=28 if is_short else 720,
            upload_date="2026-12-14",
            channel_id="UCabcdefghijklmnopqrstuv",
            channel_title="Demo Channel",
            channel_handle="@demo",
            channel_url="https://www.youtube.com/@demo",
            description="Public demo video",
            tags=["analytics", "shorts"] if is_short else ["tutorial"],
            categories=["Education"],
        )

    def fetch_videos(self, targets: list[str]) -> list[VideoDetails]:
        if not 1 <= len(targets) <= 50:
            from tubescout.validate import ValidationError

            raise ValidationError("Provide 1 to 50 video IDs or URLs.")
        return [self.fetch_video(target) for target in targets]

    def fetch_transcript(
        self,
        target: str,
        *,
        lang: str | None = None,
        kind: str = "any",
    ) -> TranscriptResult:
        parsed = validate_video_target(target)
        video_id = parsed.video_id or "dQw4w9wgGcQ"
        language = lang or "en"
        _ = kind
        segments = [
            TranscriptSegment(0.0, 1.5, "Welcome back"),
            TranscriptSegment(1.5, 3.0, "Today we mine viewer questions"),
        ]
        return TranscriptResult(
            video_id=video_id,
            canonical_url=f"https://www.youtube.com/watch?v={video_id}",
            language=language,
            kind="manual",
            source_format="vtt",
            text="Welcome back\nToday we mine viewer questions",
            segments=segments,
            available_languages=["en", "zh-TW"],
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
        video_id = parsed.video_id or "dQw4w9wgGcQ"
        comments = [
            VideoComment(
                comment_id="c1",
                author="Ada",
                author_handle="@ada",
                text="How to pick the next Short topic?",
                like_count=12,
                reply_count=2,
                timestamp=1_767_000_000,
                published_at="2026-12-20T00:00:00+00:00",
            ),
            VideoComment(
                comment_id="c2",
                author="Bo",
                author_handle="@bo",
                text="Great breakdown, thanks!",
                like_count=4,
                reply_count=0,
                timestamp=1_767_000_100,
                published_at="2026-12-20T01:00:00+00:00",
            ),
            VideoComment(
                comment_id="c3",
                author="Chen",
                author_handle="@chen",
                text="請問這個怎麼做？",
                like_count=8,
                reply_count=1,
                timestamp=1_767_000_200,
                published_at="2026-12-20T02:00:00+00:00",
            ),
        ]
        for comment in comments:
            comment.is_question = is_viewer_question(comment.text)
        questions = [comment for comment in comments if comment.is_question]
        visible = questions if questions_only else comments
        _ = (limit, sort)
        return CommentsResult(
            video_id=video_id,
            canonical_url=f"https://www.youtube.com/watch?v={video_id}",
            sort=sort,
            comments=visible[:limit],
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
        return SuggestResult(
            query=cleaned,
            lang=lang,
            region=region,
            suggestions=[f"{cleaned} tutorial", f"{cleaned} shorts", f"{cleaned} 教學"],
        )

    def fetch_hashtag_feed(
        self,
        tag: str,
        *,
        limit: int = 30,
        content_filter: str = "all",
    ) -> HashtagFeedResult:
        from tubescout.validate import hashtag_feed_url, validate_hashtag

        cleaned = validate_hashtag(tag)
        videos = list(self.hashtag_results)
        texts = list(self.hashtag_texts)
        paired = list(zip(videos, texts, strict=True))
        if content_filter == "shorts":
            paired = [item for item in paired if item[0].content_type == "short"]
        elif content_filter == "long":
            paired = [item for item in paired if item[0].content_type == "long"]
        paired = paired[:limit]
        videos = [item[0] for item in paired]
        texts = [item[1] for item in paired]
        apply_search_outliers(videos)
        shorts = [video for video in videos if video.content_type == "short"]
        longs = [video for video in videos if video.content_type == "long"]
        return HashtagFeedResult(
            hashtag=cleaned,
            url=hashtag_feed_url(cleaned),
            available=True,
            note=(
                "Hashtag feeds are YouTube's public, partial, ranking-ordered sample. "
                "They are not a complete catalog and not private analytics."
            ),
            sort="recent",
            content_filter=content_filter,
            videos=videos,
            shorts_count=len(shorts),
            long_form_count=len(longs),
            shorts_median_views=numeric_median([video.view_count for video in shorts]),
            long_form_median_views=numeric_median([video.view_count for video in longs]),
            co_hashtags=top_co_hashtags(texts, cleaned) or [HashtagCount(tag="Shorts", count=1)],
        )

    def fetch_playlist(self, target: str, *, limit: int = 50) -> PlaylistResult:
        from tubescout.validate import validate_playlist_target

        parsed = validate_playlist_target(target)
        videos = list(self.playlist_results)[:limit]
        apply_search_outliers(videos)
        items = [PlaylistVideo(position=index, video=video) for index, video in enumerate(videos, start=1)]
        shorts = [video for video in videos if video.content_type == "short"]
        longs = [video for video in videos if video.content_type == "long"]
        return PlaylistResult(
            playlist_id=parsed.playlist_id or self.playlist_id,
            url=parsed.canonical_url,
            title="Demo Playlist",
            owner="Demo Channel",
            owner_id="UCabcdefghijklmnopqrstuv",
            item_count=4,
            sampled_count=len(items),
            videos=items,
            shorts_count=len(shorts),
            long_form_count=len(longs),
            shorts_median_views=numeric_median([video.view_count for video in shorts]),
            long_form_median_views=numeric_median([video.view_count for video in longs]),
            median_views=numeric_median([video.view_count for video in videos]),
            total_runtime_seconds=playlist_total_runtime(videos),
            sequence_insight=playlist_sequence_insight(items),
            note=(
                "Playlist analytics use public metadata only. Private or unlisted playlists, "
                "hidden view counts, and YouTube Studio metrics are unavailable. "
                "Sequence notes are public-data estimates, not retention or traffic-source data."
            ),
        )

    def fetch_channel_live(self, target: str, *, limit: int = 12, tz: str = "UTC") -> ChannelLiveResult:
        from tubescout.validate import channel_streams_url, validate_channel_target, validate_timezone

        parsed = validate_channel_target(target)
        tz_name = validate_timezone(tz)
        streams = [
            LiveStreamItem(
                video_id="livepast001",
                title="Friday stream A",
                url="https://www.youtube.com/watch?v=livepast001",
                status="past_live",
                live_status="was_live",
                was_live=True,
                view_count=4000,
                duration_seconds=3600,
                upload_date="2026-12-11",
                timestamp=1_797_019_200,
                published_at="2026-12-11T20:00:00+00:00",
            ),
            LiveStreamItem(
                video_id="livepast002",
                title="Friday stream B",
                url="https://www.youtube.com/watch?v=livepast002",
                status="past_live",
                live_status="was_live",
                was_live=True,
                view_count=2000,
                duration_seconds=1800,
                upload_date="2026-12-04",
                timestamp=1_796_414_400,
                published_at="2026-12-04T20:00:00+00:00",
            ),
            LiveStreamItem(
                video_id="livenow0001",
                title="Live right now",
                url="https://www.youtube.com/watch?v=livenow0001",
                status="live_now",
                live_status="is_live",
                is_live=True,
                view_count=150,
                duration_seconds=None,
                upload_date="2026-12-20",
            ),
            LiveStreamItem(
                video_id="livesoon001",
                title="Upcoming premiere",
                url="https://www.youtube.com/watch?v=livesoon001",
                status="upcoming",
                live_status="is_upcoming",
                view_count=None,
                release_timestamp=1_893_456_000,
                scheduled_at="2030-01-01T00:00:00+00:00",
            ),
        ][:limit]
        result = ChannelLiveResult(
            channel_id="UCabcdefghijklmnopqrstuv",
            title="Demo Channel",
            handle=parsed.handle or "@demo",
            url=parsed.canonical_url,
            streams_url=channel_streams_url(parsed),
            tz=tz_name,
            available=True,
            note=LIVE_SAMPLE_NOTE,
            streams=streams,
        )
        return enrich_channel_live(result, regular_upload_median_views=1500.0)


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
