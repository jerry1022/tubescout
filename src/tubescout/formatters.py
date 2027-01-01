"""CLI and report formatters for text, JSON, and Markdown."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from tubescout.analytics import top_outliers
from tubescout.captions import format_timestamp
from tubescout.i18n import translate
from tubescout.insights import growth
from tubescout.models import (
    ChannelLiveResult,
    ChannelStats,
    CommentsResult,
    HashtagFeedResult,
    LiveStreamItem,
    PlaylistResult,
    ResolveResult,
    SnapshotResult,
    SuggestResult,
    TranscriptResult,
    VideoDetails,
    VideoMetrics,
)


def dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)


def format_number(value: int | float | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}"
    return f"{int(value):,}"


def format_outlier(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.1f}x"


def format_duration(seconds: int | None) -> str:
    if seconds is None:
        return "—"
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:d}:{secs:02d}"


def channel_payload(channel: ChannelStats, include_outliers: bool = True) -> dict[str, Any]:
    payload = channel.to_dict()
    if include_outliers:
        payload["top_outliers"] = [video.to_dict() for video in top_outliers(channel)]
    return payload


def render_channel_text(channel: ChannelStats, include_outliers: bool = False) -> str:
    lines = [
        f"{channel.title} ({channel.handle or channel.channel_id or 'unknown'})",
        f"URL: {channel.url}",
        f"Subscribers: {format_number(channel.subscriber_count)}",
        "",
        _stats_line("Shorts", channel.shorts_stats),
        _stats_line("Long-form", channel.long_form_stats),
        "",
        "Shorts",
        _video_table(channel.shorts),
        "",
        "Long-form",
        _video_table(channel.long_form),
    ]
    if include_outliers:
        lines.extend(["", "Top outliers", _video_table(top_outliers(channel), show_type=True)])
    return "\n".join(lines).rstrip() + "\n"


def render_channel_markdown(channel: ChannelStats, lang: str = "en", include_outliers: bool = True) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    lines = [
        f"# {t('channel_title')}: {channel.title}",
        "",
        f"- {t('handle')}: {channel.handle or '—'}",
        f"- {t('url')}: {channel.url}",
        f"- {t('subscribers')}: {format_number(channel.subscriber_count)}",
        "",
        f"## {t('shorts')}",
        _stats_markdown(channel.shorts_stats, lang),
        "",
        _video_markdown_table(channel.shorts, lang),
        "",
        f"## {t('long_form')}",
        _stats_markdown(channel.long_form_stats, lang),
        "",
        _video_markdown_table(channel.long_form, lang),
    ]
    if include_outliers:
        lines.extend(
            [
                "",
                f"## {t('top_outliers')}",
                "",
                _video_markdown_table(top_outliers(channel), lang, show_type=True),
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_search_text(videos: list[VideoMetrics], query: str) -> str:
    lines = [f"Search: {query}", "", _video_table(videos, show_type=True)]
    return "\n".join(lines).rstrip() + "\n"


def render_search_markdown(videos: list[VideoMetrics], query: str, lang: str = "en") -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    return (
        f"# {t('search_title')}: {query}\n\n"
        + _video_markdown_table(videos, lang, show_type=True)
        + "\n"
    )


def render_compare_text(channels: list[ChannelStats]) -> str:
    header = ["Metric", *[channel.handle or channel.title for channel in channels]]
    rows = [
        ["Subscribers", *[format_number(channel.subscriber_count) for channel in channels]],
        ["Shorts median views", *[format_number(channel.shorts_stats.median_views) for channel in channels]],
        [
            "Long-form median views",
            *[format_number(channel.long_form_stats.median_views) for channel in channels],
        ],
        [
            "Shorts cadence / week",
            *[format_number(channel.shorts_stats.cadence_per_week) for channel in channels],
        ],
        [
            "Long-form cadence / week",
            *[format_number(channel.long_form_stats.cadence_per_week) for channel in channels],
        ],
        [
            "Top outlier",
            *[
                _top_outlier_label(channel)
                for channel in channels
            ],
        ],
    ]
    return _plain_table(header, rows) + "\n"


def render_compare_markdown(channels: list[ChannelStats], lang: str = "en") -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    header = [t("channel_summary"), *[channel.handle or channel.title for channel in channels]]
    rows = [
        [t("subscribers"), *[format_number(channel.subscriber_count) for channel in channels]],
        [
            f"{t('shorts')} {t('median_views')}",
            *[format_number(channel.shorts_stats.median_views) for channel in channels],
        ],
        [
            f"{t('long_form')} {t('median_views')}",
            *[format_number(channel.long_form_stats.median_views) for channel in channels],
        ],
        [
            f"{t('shorts')} {t('cadence')}",
            *[format_number(channel.shorts_stats.cadence_per_week) for channel in channels],
        ],
        [
            f"{t('long_form')} {t('cadence')}",
            *[format_number(channel.long_form_stats.cadence_per_week) for channel in channels],
        ],
        [t("top_outliers"), *[_top_outlier_label(channel) for channel in channels]],
    ]
    lines = [f"# {t('compare_title')}", "", _markdown_table(header, rows), ""]
    for channel in channels:
        lines.extend(
            [
                f"## {channel.title}",
                "",
                _video_markdown_table(top_outliers(channel, limit=3), lang, show_type=True),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_snapshot_text(result: SnapshotResult) -> str:
    lines = [
        f"Saved snapshot #{result.snapshot_id} at {result.captured_at}",
        f"Channel: {result.channel.title}",
    ]
    if result.previous_captured_at:
        lines.append(f"Previous snapshot: {result.previous_captured_at}")
        lines.append(f"Subscriber delta: {format_number(result.subscriber_delta)}")
        lines.append("")
        lines.append(_delta_table(result))
    else:
        lines.append("No previous snapshot to compare.")
    return "\n".join(lines).rstrip() + "\n"


def render_snapshot_markdown(result: SnapshotResult, lang: str = "en") -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    lines = [
        f"# {t('snapshot_title')}",
        "",
        f"- ID: {result.snapshot_id}",
        f"- {result.captured_at}",
        f"- {result.channel.title}",
        "",
    ]
    if result.previous_captured_at:
        lines.extend(
            [
                f"## {t('delta')}",
                "",
                f"- {t('previous_snapshot')}: {result.previous_captured_at}",
                f"- {t('subscriber_delta')}: {format_number(result.subscriber_delta)}",
                "",
                _delta_markdown(result, lang),
            ]
        )
    else:
        lines.append(t("no_previous"))
    return "\n".join(lines).rstrip() + "\n"


def render_weekly_report(
    channel: ChannelStats,
    *,
    lang: str = "en",
    snapshot: SnapshotResult | None = None,
) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    lines = [
        f"# {t('weekly_report')}: {channel.title}",
        "",
        f"## {t('channel_summary')}",
        "",
        f"- {t('handle')}: {channel.handle or '—'}",
        f"- {t('url')}: {channel.url}",
        f"- {t('subscribers')}: {format_number(channel.subscriber_count)}",
        "",
        f"## {t('shorts')}",
        "",
        _stats_markdown(channel.shorts_stats, lang),
        "",
        f"## {t('long_form')}",
        "",
        _stats_markdown(channel.long_form_stats, lang),
        "",
        f"## {t('delta')}",
        "",
    ]
    if snapshot and snapshot.previous_captured_at:
        zh = lang == "zh-TW"
        span = datetime.fromisoformat(snapshot.captured_at) - datetime.fromisoformat(snapshot.previous_captured_at)
        label = "實際比較天數" if zh else "Observed days"
        lines.append(f"- {label}: {span.total_seconds()/86400:.2f}")
        lines.extend(
            [
                f"- {t('previous_snapshot')}: {snapshot.previous_captured_at}",
                f"- {t('subscriber_delta')}: {format_number(snapshot.subscriber_delta)}",
                "",
                _delta_markdown(snapshot, lang),
                "",
            ]
        )
        ranked = growth(snapshot)
        if ranked:
            lines.extend(["## " + ("成長雷達 · 日均觀看增量" if zh else "Growth radar · views/day"), ""])
            for row in ranked[:5]:
                lines.append(f"- {row['views_per_day']:+,.1f} · {row['title']}")
            lines.append("")
    else:
        lines.extend([t("no_previous"), ""])
    lines.extend(
        [
            f"## {t('top_outliers')}",
            "",
            _video_markdown_table(top_outliers(channel), lang, show_type=True),
            "",
            t("limitations"),
            "",
        ]
    )
    return "\n".join(lines)


def render_resolve_text(result: ResolveResult) -> str:
    lines = [
        f"Kind: {result.kind}",
        f"Canonical URL: {result.canonical_url}",
    ]
    if result.video_id:
        lines.append(f"Video ID: {result.video_id}")
    if result.channel_id:
        lines.append(f"Channel ID: {result.channel_id}")
    if result.handle:
        lines.append(f"Handle: {result.handle}")
    return "\n".join(lines) + "\n"


def render_resolve_markdown(result: ResolveResult) -> str:
    lines = [
        "# Resolved YouTube target",
        "",
        f"- Kind: {result.kind}",
        f"- Canonical URL: {result.canonical_url}",
    ]
    if result.video_id:
        lines.append(f"- Video ID: `{result.video_id}`")
    if result.channel_id:
        lines.append(f"- Channel ID: `{result.channel_id}`")
    if result.handle:
        lines.append(f"- Handle: {result.handle}")
    return "\n".join(lines) + "\n"


def render_video_text(videos: list[VideoDetails]) -> str:
    blocks = []
    for video in videos:
        blocks.append(
            "\n".join(
                [
                    f"{video.title} ({video.video_id})",
                    f"URL: {video.canonical_url}",
                    f"Type: {'Short' if video.is_short else 'Long-form'}",
                    f"Channel: {video.channel_title or '—'} ({video.channel_handle or video.channel_id or '—'})",
                    f"Views: {format_number(video.view_count)} | Likes: {format_number(video.like_count)} | "
                    f"Comments: {format_number(video.comment_count)}",
                    f"Duration: {format_duration(video.duration_seconds)} | Uploaded: {video.upload_date or '—'}",
                    f"Tags: {', '.join(video.tags) if video.tags else '—'}",
                    f"Categories: {', '.join(video.categories) if video.categories else '—'}",
                ]
            )
        )
    return "\n\n".join(blocks).rstrip() + "\n"


def render_video_markdown(videos: list[VideoDetails]) -> str:
    lines = ["# Video details", ""]
    for video in videos:
        lines.extend(
            [
                f"## {video.title}",
                "",
                f"- Video ID: `{video.video_id}`",
                f"- URL: {video.canonical_url}",
                f"- Short: {'yes' if video.is_short else 'no'}",
                f"- Channel: {video.channel_title or '—'} ({video.channel_handle or video.channel_id or '—'})",
                f"- Views: {format_number(video.view_count)}",
                f"- Likes: {format_number(video.like_count)}",
                f"- Comments: {format_number(video.comment_count)}",
                f"- Duration: {format_duration(video.duration_seconds)}",
                f"- Uploaded: {video.upload_date or '—'}",
                f"- Tags: {', '.join(video.tags) if video.tags else '—'}",
                f"- Categories: {', '.join(video.categories) if video.categories else '—'}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_transcript(result: TranscriptResult, output_format: str = "text") -> str:
    if output_format == "json":
        return dumps(result.to_dict())
    if output_format == "timestamps":
        lines = [
            f"[{format_timestamp(segment.start_seconds)}] {segment.text}" for segment in result.segments
        ]
        return "\n".join(lines).rstrip() + "\n"
    return (result.text or "").rstrip() + "\n"


def render_comments_text(result: CommentsResult, questions_only: bool = False) -> str:
    lines = [f"Comments for {result.video_id} ({result.sort})", ""]
    source = result.comments if questions_only else result.comments
    if not source:
        lines.append("(none)")
    for comment in source:
        handle = comment.author_handle or comment.author or "unknown"
        lines.append(
            f"- {handle} | likes {format_number(comment.like_count)} | "
            f"replies {format_number(comment.reply_count)} | {comment.published_at or '—'}"
        )
        lines.append(f"  {comment.text}")
    if not questions_only:
        lines.extend(["", "Viewer questions", ""])
        if not result.viewer_questions:
            lines.append("(none)")
        for comment in result.viewer_questions:
            handle = comment.author_handle or comment.author or "unknown"
            lines.append(f"- {handle}: {comment.text}")
    return "\n".join(lines).rstrip() + "\n"


def render_comments_markdown(result: CommentsResult, questions_only: bool = False) -> str:
    lines = [f"# Comments: {result.video_id}", "", f"- Sort: {result.sort}", f"- URL: {result.canonical_url}", ""]
    source = result.comments
    if not source:
        lines.append("_None_")
    for comment in source:
        handle = comment.author_handle or comment.author or "unknown"
        lines.append(
            f"- **{handle}** · likes {format_number(comment.like_count)} · "
            f"replies {format_number(comment.reply_count)} · {comment.published_at or '—'}"
        )
        lines.append(f"  - {comment.text}")
    if not questions_only:
        lines.extend(["", "## Viewer questions", ""])
        if not result.viewer_questions:
            lines.append("_None_")
        for comment in result.viewer_questions:
            handle = comment.author_handle or comment.author or "unknown"
            lines.append(f"- **{handle}**: {comment.text}")
    return "\n".join(lines).rstrip() + "\n"


def render_suggest_text(result: SuggestResult) -> str:
    lines = [f"Suggestions for: {result.query}", ""]
    if not result.suggestions:
        lines.append("(none)")
    lines.extend(f"- {item}" for item in result.suggestions)
    return "\n".join(lines).rstrip() + "\n"


def render_hashtag_text(result: HashtagFeedResult) -> str:
    lines = [
        f"Hashtag: #{result.hashtag}",
        f"URL: {result.url}",
        f"Videos: {len(result.videos)} | Shorts: {result.shorts_count} | Long-form: {result.long_form_count}",
        f"Shorts median views: {format_number(result.shorts_median_views)} | "
        f"Long-form median views: {format_number(result.long_form_median_views)}",
        "",
    ]
    if not result.available:
        lines.append("The public hashtag feed was unavailable.")
    elif not result.videos:
        lines.append("The public hashtag feed returned no videos.")
    else:
        lines.append(_hashtag_video_table(result.videos))
    lines.extend(["", "Top co-occurring hashtags"])
    if not result.co_hashtags:
        lines.append("(none)")
    else:
        lines.extend(f"- #{item.tag} ({item.count})" for item in result.co_hashtags)
    if result.note:
        lines.extend(["", result.note])
    return "\n".join(lines).rstrip() + "\n"


def render_hashtag_markdown(result: HashtagFeedResult, lang: str = "en") -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    lines = [
        f"# {t('hashtag_title')}: #{result.hashtag}",
        "",
        f"- {t('url')}: {result.url}",
        f"- {t('count')}: {len(result.videos)}",
        (
            f"- {t('shorts_count')}: {result.shorts_count} | "
            f"{t('median_views')}: {format_number(result.shorts_median_views)}"
        ),
        (
            f"- {t('long_form_count')}: {result.long_form_count} | "
            f"{t('median_views')}: {format_number(result.long_form_median_views)}"
        ),
        "",
    ]
    if not result.available:
        lines.extend([t("hashtag_unavailable"), ""])
    elif not result.videos:
        lines.extend([t("hashtag_empty"), ""])
    else:
        lines.extend([_hashtag_markdown_table(result.videos, lang), ""])
    lines.extend([f"## {t('co_hashtags')}", ""])
    if not result.co_hashtags:
        lines.append("_None_")
    else:
        lines.extend(f"- #{item.tag} ({item.count})" for item in result.co_hashtags)
    lines.extend(["", t("hashtag_sample"), ""])
    return "\n".join(lines)


def render_playlist_text(result: PlaylistResult) -> str:
    insight = result.sequence_insight
    lines = [
        f"Playlist: {result.title or result.playlist_id}",
        f"ID: {result.playlist_id}",
        f"URL: {result.url}",
        f"Owner: {result.owner or '—'}",
        f"Public item count: {format_number(result.item_count)}",
        (
            f"Sampled: {result.sampled_count} | Shorts: {result.shorts_count} | "
            f"Long-form: {result.long_form_count}"
        ),
        (
            f"Median views: {format_number(result.median_views)} | "
            f"Shorts median: {format_number(result.shorts_median_views)} | "
            f"Long-form median: {format_number(result.long_form_median_views)}"
        ),
        f"Total runtime: {format_duration(result.total_runtime_seconds)}",
        "",
    ]
    if not result.videos:
        lines.append("The public playlist returned no videos.")
    else:
        lines.append(_playlist_video_table(result))
    lines.extend(["", "Sequence insight (public-data estimate)"])
    if insight.best_positions:
        for item in insight.best_positions:
            lines.append(
                f"- #{item['position']} {item['title']} · "
                f"{format_number(item.get('views'))} views · "
                f"{format_outlier(item.get('outlier_score'))}"
            )
    else:
        lines.append("(none)")
    lines.append(
        f"First-half median views: {format_number(insight.first_half_median_views)} | "
        f"Second-half median views: {format_number(insight.second_half_median_views)}"
    )
    lines.append(_playlist_trend_text(insight.trend, lang="en"))
    if result.note:
        lines.extend(["", result.note])
    return "\n".join(lines).rstrip() + "\n"


def render_playlist_markdown(result: PlaylistResult, lang: str = "en") -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    insight = result.sequence_insight
    lines = [
        f"# {t('playlist_title')}: {result.title or result.playlist_id}",
        "",
        f"- {t('playlist')}: `{result.playlist_id}`",
        f"- {t('url')}: {result.url}",
        f"- {t('owner')}: {result.owner or '—'}",
        f"- {t('item_count')}: {format_number(result.item_count)}",
        f"- {t('sampled_count')}: {result.sampled_count}",
        (
            f"- {t('shorts_count')}: {result.shorts_count} | "
            f"{t('median_views')}: {format_number(result.shorts_median_views)}"
        ),
        (
            f"- {t('long_form_count')}: {result.long_form_count} | "
            f"{t('median_views')}: {format_number(result.long_form_median_views)}"
        ),
        f"- {t('median_views')}: {format_number(result.median_views)}",
        f"- {t('total_runtime')}: {format_duration(result.total_runtime_seconds)}",
        "",
    ]
    if not result.videos:
        lines.extend([t("playlist_empty"), ""])
    else:
        lines.extend([_playlist_markdown_table(result, lang), ""])
    lines.extend([f"## {t('sequence_insight')}", ""])
    lines.append(f"- {t('best_positions')}:")
    if not insight.best_positions:
        lines.append("  - —")
    for item in insight.best_positions:
        title = str(item.get("title") or "").replace("|", "\\|")
        lines.append(
            f"  - #{item['position']} {title} · {format_number(item.get('views'))} · "
            f"{format_outlier(item.get('outlier_score'))}"
        )
    lines.extend(
        [
            f"- {t('first_half_median')}: {format_number(insight.first_half_median_views)}",
            f"- {t('second_half_median')}: {format_number(insight.second_half_median_views)}",
            f"- {t('trend')}: {_playlist_trend_text(insight.trend, lang=lang)}",
            "",
            t("playlist_sample"),
            "",
        ]
    )
    return "\n".join(lines)


def render_live_text(result: ChannelLiveResult) -> str:
    lines = [
        f"{result.title} ({result.handle or result.channel_id or 'unknown'})",
        f"URL: {result.url}",
        f"Streams tab: {result.streams_url}",
        f"Timezone: {result.tz}",
        (
            f"Sampled: {result.sampled_count} | Upcoming: {result.upcoming_count} | "
            f"Live now: {result.live_now_count} | Past live: {result.past_live_count} | "
            f"Unknown: {result.unknown_count}"
        ),
        (
            f"Past-stream median views: {format_number(result.past_live_median_views)} | "
            f"Regular-upload median views: {format_number(result.regular_upload_median_views)} | "
            f"Ratio: {format_number(result.past_vs_regular_ratio)}"
        ),
        f"Best weekday: {_live_bucket_text(result.best_weekday, weekday=True)}",
        f"Best hour: {_live_bucket_text(result.best_hour, weekday=False)}",
        "",
    ]
    if not result.available:
        lines.append("The public streams tab was unavailable.")
    elif not result.streams:
        lines.append("The public streams tab returned no live streams or premieres.")
    else:
        lines.append(_live_stream_table(result.streams))
    if result.note:
        lines.extend(["", result.note])
    return "\n".join(lines).rstrip() + "\n"


def render_live_markdown(result: ChannelLiveResult, lang: str = "en") -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    lines = [
        f"# {t('live_title')}: {result.title}",
        "",
        f"- {t('handle')}: {result.handle or '—'}",
        f"- {t('url')}: {result.url}",
        f"- {t('streams_url')}: {result.streams_url}",
        f"- {t('timezone')}: {result.tz}",
        f"- {t('sampled_count')}: {result.sampled_count}",
        (
            f"- {t('upcoming')}: {result.upcoming_count} | "
            f"{t('live_now')}: {result.live_now_count} | "
            f"{t('past_live')}: {result.past_live_count} | "
            f"{t('unknown_status')}: {result.unknown_count}"
        ),
        f"- {t('past_live_median')}: {format_number(result.past_live_median_views)}",
        f"- {t('regular_upload_median')}: {format_number(result.regular_upload_median_views)}",
        f"- {t('past_vs_regular')}: {format_number(result.past_vs_regular_ratio)}",
        f"- {t('best_weekday')}: {_live_bucket_text(result.best_weekday, weekday=True, lang=lang)}",
        f"- {t('best_hour')}: {_live_bucket_text(result.best_hour, weekday=False, lang=lang)}",
        "",
    ]
    if not result.available:
        lines.extend([t("live_unavailable"), ""])
    elif not result.streams:
        lines.extend([t("live_empty"), ""])
    else:
        lines.extend([_live_markdown_table(result.streams, lang), ""])
    if result.best_weekday is None and result.best_hour is None:
        lines.extend([t("insufficient_schedule"), ""])
    lines.extend([t("live_sample"), ""])
    return "\n".join(lines)


def render_suggest_markdown(result: SuggestResult) -> str:
    lines = [f"# YouTube suggestions: {result.query}", ""]
    if result.lang:
        lines.append(f"- Language: {result.lang}")
    if result.region:
        lines.append(f"- Region: {result.region}")
    lines.append("")
    if not result.suggestions:
        lines.append("_None_")
    lines.extend(f"- {item}" for item in result.suggestions)
    return "\n".join(lines).rstrip() + "\n"


def _stats_line(label: str, stats: Any) -> str:
    return (
        f"{label}: {stats.count} videos | median views {format_number(stats.median_views)} | "
        f"median likes {format_number(stats.median_likes)} | "
        f"cadence {format_number(stats.cadence_per_week)}/week"
    )


def _stats_markdown(stats: Any, lang: str) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    return "\n".join(
        [
            f"- {t('videos')}: {stats.count}",
            f"- {t('median_views')}: {format_number(stats.median_views)}",
            f"- {t('median_likes')}: {format_number(stats.median_likes)}",
            f"- {t('median_comments')}: {format_number(stats.median_comments)}",
            f"- {t('median_duration')}: {format_number(stats.median_duration_seconds)}",
            f"- {t('cadence')}: {format_number(stats.cadence_per_week)}",
        ]
    )


def _playlist_trend_text(trend: str, lang: str) -> str:
    key = {
        "declining": "trend_declining",
        "rising": "trend_rising",
        "flat": "trend_flat",
        "insufficient": "trend_insufficient",
    }.get(trend, "trend_insufficient")
    return translate(lang, key)


def _playlist_video_table(result: PlaylistResult) -> str:
    header = ["#", "Title", "Views", "Duration", "Short", "Outlier", "URL"]
    rows = [
        [
            str(item.position),
            item.video.title,
            format_number(item.video.view_count),
            format_duration(item.video.duration_seconds),
            "yes" if item.video.content_type == "short" else "no",
            format_outlier(item.video.outlier_score),
            item.video.url,
        ]
        for item in result.videos
    ]
    if not rows:
        return "(none)"
    return _plain_table(header, rows)


def _playlist_markdown_table(result: PlaylistResult, lang: str) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    header = [
        t("position"),
        t("title"),
        t("views"),
        t("duration"),
        t("short_flag"),
        t("outlier_score"),
        t("url"),
    ]
    rows = [
        [
            str(item.position),
            item.video.title.replace("|", "\\|"),
            format_number(item.video.view_count),
            format_duration(item.video.duration_seconds),
            "yes" if item.video.content_type == "short" else "no",
            format_outlier(item.video.outlier_score),
            item.video.url,
        ]
        for item in result.videos
    ]
    if not rows:
        return "_None_"
    return _markdown_table(header, rows)


def _hashtag_video_table(videos: list[VideoMetrics]) -> str:
    header = ["ID", "Title", "Channel", "Views", "Duration", "Short", "Uploaded", "Outlier", "URL"]
    rows = [
        [
            video.video_id,
            video.title,
            video.channel_title or "—",
            format_number(video.view_count),
            format_duration(video.duration_seconds),
            "yes" if video.content_type == "short" else "no",
            video.upload_date or "—",
            format_outlier(video.outlier_score),
            video.url,
        ]
        for video in videos
    ]
    if not rows:
        return "(none)"
    return _plain_table(header, rows)


def _hashtag_markdown_table(videos: list[VideoMetrics], lang: str) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    header = [
        "ID",
        t("title"),
        t("channel"),
        t("views"),
        t("duration"),
        t("short_flag"),
        t("uploaded"),
        t("outlier_score"),
        t("url"),
    ]
    rows = [
        [
            video.video_id,
            video.title.replace("|", "\\|"),
            (video.channel_title or "—").replace("|", "\\|"),
            format_number(video.view_count),
            format_duration(video.duration_seconds),
            "yes" if video.content_type == "short" else "no",
            video.upload_date or "—",
            format_outlier(video.outlier_score),
            video.url,
        ]
        for video in videos
    ]
    if not rows:
        return "_None_"
    return _markdown_table(header, rows)


def _video_table(videos: list[VideoMetrics], show_type: bool = False) -> str:
    header = ["Title", "Views", "Likes", "Comments", "Duration", "Uploaded", "Outlier", "URL"]
    if show_type:
        header.insert(1, "Type")
    rows = []
    for video in videos:
        row = [
            video.title,
            format_number(video.view_count),
            format_number(video.like_count),
            format_number(video.comment_count),
            format_duration(video.duration_seconds),
            video.upload_date or "—",
            format_outlier(video.outlier_score),
            video.url,
        ]
        if show_type:
            row.insert(1, video.content_type)
        rows.append(row)
    if not rows:
        return "(none)"
    return _plain_table(header, rows)


def _video_markdown_table(videos: list[VideoMetrics], lang: str, show_type: bool = False) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    header = [
        t("title"),
        t("views"),
        t("likes"),
        t("comments"),
        t("duration"),
        t("uploaded"),
        t("outlier_score"),
        t("url"),
    ]
    if show_type:
        header.insert(1, t("type"))
    rows = []
    for video in videos:
        row = [
            video.title.replace("|", "\\|"),
            format_number(video.view_count),
            format_number(video.like_count),
            format_number(video.comment_count),
            format_duration(video.duration_seconds),
            video.upload_date or "—",
            format_outlier(video.outlier_score),
            video.url,
        ]
        if show_type:
            row.insert(1, t("shorts") if video.content_type == "short" else t("long_form"))
        rows.append(row)
    if not rows:
        return "_None_"
    return _markdown_table(header, rows)


def _delta_table(result: SnapshotResult) -> str:
    header = ["Title", "Views Δ", "Likes Δ", "Comments Δ"]
    rows = [
        [
            delta.title,
            "first observed" if delta.first_seen else format_number(delta.views_delta),
            "first observed" if delta.first_seen else format_number(delta.likes_delta),
            "first observed" if delta.first_seen else format_number(delta.comments_delta),
        ]
        for delta in result.video_deltas
    ]
    return _plain_table(header, rows)


def _delta_markdown(result: SnapshotResult, lang: str) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    header = [t("title"), t("views_delta"), t("likes_delta"), t("comments_delta")]
    rows = []
    for delta in result.video_deltas:
        rows.append(
            [
                delta.title.replace("|", "\\|"),
                t("new_video") if delta.first_seen else format_number(delta.views_delta),
                t("new_video") if delta.first_seen else format_number(delta.likes_delta),
                t("new_video") if delta.first_seen else format_number(delta.comments_delta),
            ]
        )
    return _markdown_table(header, rows)


def _top_outlier_label(channel: ChannelStats) -> str:
    outliers = top_outliers(channel, limit=1)
    if not outliers:
        return "—"
    video = outliers[0]
    return f"{video.title} ({format_outlier(video.outlier_score)})"


def _live_status_label(status: str, lang: str = "en") -> str:
    key = {
        "upcoming": "upcoming",
        "live_now": "live_now",
        "past_live": "past_live",
        "unknown": "unknown_status",
    }.get(status, "unknown_status")
    return translate(lang, key)


def _live_bucket_text(bucket: Any, *, weekday: bool, lang: str = "en") -> str:
    if bucket is None:
        return "—"
    if weekday:
        label = translate(lang, f"weekday_{bucket.key}")
    else:
        label = f"{int(bucket.key):02d}:00"
    return (
        f"{label} · {format_number(bucket.median_views)} views · n={bucket.count}"
        if lang == "en"
        else f"{label} · {format_number(bucket.median_views)} · n={bucket.count}"
    )


def _live_when(item: LiveStreamItem) -> str:
    if item.status == "upcoming":
        return item.scheduled_at or item.published_at or item.upload_date or "—"
    return item.published_at or item.scheduled_at or item.upload_date or "—"


def _live_stream_table(streams: list[LiveStreamItem]) -> str:
    header = ["Status", "Title", "Views", "Duration", "When", "Outlier", "URL"]
    rows = [
        [
            item.status,
            item.title,
            format_number(item.view_count),
            format_duration(item.duration_seconds),
            _live_when(item),
            format_outlier(item.outlier_score),
            item.url,
        ]
        for item in streams
    ]
    if not rows:
        return "(none)"
    return _plain_table(header, rows)


def _live_markdown_table(streams: list[LiveStreamItem], lang: str) -> str:
    t = lambda key: translate(lang, key)  # noqa: E731
    header = [
        t("status"),
        t("title"),
        t("views"),
        t("duration"),
        t("published"),
        t("outlier_score"),
        t("url"),
    ]
    rows = [
        [
            _live_status_label(item.status, lang),
            item.title.replace("|", "\\|"),
            format_number(item.view_count),
            format_duration(item.duration_seconds),
            _live_when(item),
            format_outlier(item.outlier_score),
            item.url,
        ]
        for item in streams
    ]
    if not rows:
        return "_None_"
    return _markdown_table(header, rows)


def _plain_table(header: list[str], rows: list[list[str]]) -> str:
    widths = [len(col) for col in header]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))
    def fmt(row: list[str]) -> str:
        return " | ".join(cell.ljust(widths[idx]) for idx, cell in enumerate(row))
    lines = [fmt(header), "-+-".join("-" * width for width in widths)]
    lines.extend(fmt(row) for row in rows)
    return "\n".join(lines)


def _markdown_table(header: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)
