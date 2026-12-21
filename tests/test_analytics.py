from __future__ import annotations

from tests.helpers import make_video, sample_channel
from tubescout.analytics import (
    classify_content_type,
    enrich_channel_stats,
    numeric_median,
    outlier_score,
    top_outliers,
)
from tubescout.models import ChannelStats, VideoMetrics


def test_shorts_vs_long_form_classification() -> None:
    assert classify_content_type(url="https://www.youtube.com/shorts/abc12345678") == "short"
    assert classify_content_type(duration_seconds=45) == "short"
    assert classify_content_type(duration_seconds=181) == "long"
    assert classify_content_type(hinted="long", duration_seconds=30) == "long"
    assert classify_content_type(url="https://www.youtube.com/watch?v=abc12345678", duration_seconds=400) == "long"


def test_median_and_outlier_math() -> None:
    assert numeric_median([800, 1000, 3400]) == 1000
    assert numeric_median([10, 20, 30, 40]) == 25
    assert numeric_median([]) is None
    assert outlier_score(3400, 1000) == 3.4
    assert outlier_score(100, 0) is None
    assert outlier_score(None, 100) is None


def test_channel_separation_and_outlier_ranking() -> None:
    channel = sample_channel()
    assert all(video.content_type == "short" for video in channel.shorts)
    assert all(video.content_type == "long" for video in channel.long_form)
    assert channel.shorts_stats.median_views == 1000
    assert channel.long_form_stats.median_views == 2000
    breakout = next(video for video in channel.shorts if video.video_id == "short000001")
    assert breakout.outlier_score == 3.4
    ranked = top_outliers(channel, limit=1)
    assert ranked[0].title == "Breakout Short"


def test_enrich_does_not_mix_medians() -> None:
    channel = ChannelStats(
        channel_id="UCabcdefghijklmnopqrstuv",
        title="Mix",
        handle="@mix",
        url="https://www.youtube.com/@mix",
        subscriber_count=1,
        description=None,
        shorts=[
            make_video("short000001", "A", "short", 100, 1, 1, 10, "2026-12-01"),
            make_video("short000002", "B", "short", 300, 1, 1, 10, "2026-12-02"),
        ],
        long_form=[
            make_video("long0000001", "C", "long", 1000, 1, 1, 400, "2026-12-01"),
            make_video("long0000002", "D", "long", 3000, 1, 1, 400, "2026-12-08"),
        ],
    )
    enrich_channel_stats(channel)
    assert channel.shorts[1].outlier_score == 1.5
    assert channel.long_form[1].outlier_score == 1.5
    assert isinstance(channel.shorts[0], VideoMetrics)
