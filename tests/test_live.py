from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest
from typer.testing import CliRunner

from tests.helpers import FakeYDL
from tubescout.analytics import classify_live_status, summarize_live_schedule
from tubescout.cli import app
from tubescout.engine import YoutubeEngine
from tubescout.models import LiveStreamItem
from tubescout.service import channel_live, set_engine
from tubescout.validate import (
    ValidationError,
    channel_streams_url,
    validate_channel_target,
    validate_timezone,
)

runner = CliRunner()

FRIDAY_A = int(datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc).timestamp())
FRIDAY_B = int(datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc).timestamp())
SATURDAY = int(datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc).timestamp())
UPCOMING = int(datetime(2030, 1, 1, 0, 0, tzinfo=timezone.utc).timestamp())
CHANNEL_URL = "https://www.youtube.com/@demo"
STREAMS_URL = "https://www.youtube.com/@demo/streams"


def test_validate_channel_target_rejects_videos_and_ssrf() -> None:
    parsed = validate_channel_target("@demo")
    assert parsed.handle == "@demo"
    assert channel_streams_url(parsed) == STREAMS_URL
    with pytest.raises(ValidationError):
        validate_channel_target("dQw4w9wgGcQ")
    with pytest.raises(ValidationError):
        validate_channel_target("https://youtu.be/dQw4w9wgGcQ")
    with pytest.raises(ValidationError):
        validate_channel_target("file:///etc/passwd")
    with pytest.raises(ValidationError):
        validate_channel_target("https://evil.example/@demo")


@pytest.mark.parametrize("value", ["UTC", "Asia/Taipei", "America/New_York", None, ""])
def test_validate_timezone_accepts_iana_names(value: str | None) -> None:
    assert validate_timezone(value) in {"UTC", "Asia/Taipei", "America/New_York"}


@pytest.mark.parametrize(
    "value",
    ["Not/AZone", "../UTC", "/etc/passwd", "UTC;rm", "Asia/Taipei/../UTC", "x" * 80],
)
def test_validate_timezone_rejects_invalid_names(value: str) -> None:
    with pytest.raises(ValidationError):
        validate_timezone(value)


def test_classify_live_status_from_ytdlp_fields() -> None:
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    assert classify_live_status(live_status="is_live") == "live_now"
    assert classify_live_status(is_live=True) == "live_now"
    assert classify_live_status(live_status="is_upcoming") == "upcoming"
    assert classify_live_status(live_status="was_live") == "past_live"
    assert classify_live_status(live_status="post_live") == "past_live"
    assert classify_live_status(was_live=True) == "past_live"
    assert classify_live_status(release_timestamp=UPCOMING, now=now) == "upcoming"
    assert classify_live_status(live_status="not_live", was_live=False) == "unknown"
    assert classify_live_status() == "unknown"


def _live_catalog() -> dict[str, dict[str, Any]]:
    return {
        CHANNEL_URL: {
            "id": "UCabcdefghijklmnopqrstuv",
            "channel_id": "UCabcdefghijklmnopqrstuv",
            "channel": "Demo Channel",
            "uploader_id": "@demo",
            "entries": [],
        },
        STREAMS_URL: {
            "entries": [
                {"id": "livepast001", "title": "Friday stream A", "view_count": 4000},
                {"id": "livepast002", "title": "Friday stream B", "view_count": 2000},
                {"id": "livesat0001", "title": "Saturday stream", "view_count": 900},
                {"id": "livenow0001", "title": "Live right now"},
                {"id": "livesoon001", "title": "Upcoming premiere"},
                {"id": "liveunkn001", "title": "Mystery stream"},
            ]
        },
        "https://www.youtube.com/@demo/videos": {
            "entries": [
                {"id": "long0000001", "title": "Deep Dive", "view_count": 1500, "duration": 720},
                {"id": "long0000002", "title": "Weekly Recap", "view_count": 1500, "duration": 540},
            ]
        },
        "https://www.youtube.com/watch?v=livepast001": {
            "id": "livepast001",
            "title": "Friday stream A",
            "view_count": 4000,
            "duration": 3600,
            "upload_date": "20261211",
            "timestamp": FRIDAY_A,
            "live_status": "was_live",
            "was_live": True,
            "concurrent_view_count": 9999,
        },
        "https://www.youtube.com/watch?v=livepast002": {
            "id": "livepast002",
            "title": "Friday stream B",
            "view_count": 2000,
            "duration": 1800,
            "upload_date": "20261204",
            "timestamp": FRIDAY_B,
            "live_status": "was_live",
            "was_live": True,
        },
        "https://www.youtube.com/watch?v=livesat0001": {
            "id": "livesat0001",
            "title": "Saturday stream",
            "view_count": 900,
            "duration": 2400,
            "upload_date": "20261212",
            "timestamp": SATURDAY,
            "live_status": "was_live",
            "was_live": True,
        },
        "https://www.youtube.com/watch?v=livenow0001": {
            "id": "livenow0001",
            "title": "Live right now",
            "view_count": 150,
            "live_status": "is_live",
            "is_live": True,
            "timestamp": SATURDAY,
        },
        "https://www.youtube.com/watch?v=livesoon001": {
            "id": "livesoon001",
            "title": "Upcoming premiere",
            "live_status": "is_upcoming",
            "release_timestamp": UPCOMING,
        },
        "https://www.youtube.com/watch?v=liveunkn001": {
            "id": "liveunkn001",
            "title": "Mystery stream",
            "view_count": 10,
            "duration": 60,
        },
    }


def test_engine_live_classifies_enriches_and_scores() -> None:
    FakeYDL.catalog = _live_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    result = engine.fetch_channel_live("@demo", limit=12, tz="UTC")
    assert result.available is True
    assert result.streams_url == STREAMS_URL
    assert [item.video_id for item in result.streams] == [
        "livepast001",
        "livepast002",
        "livesat0001",
        "livenow0001",
        "livesoon001",
        "liveunkn001",
    ]
    by_id = {item.video_id: item for item in result.streams}
    assert by_id["livepast001"].status == "past_live"
    assert by_id["livenow0001"].status == "live_now"
    assert by_id["livesoon001"].status == "upcoming"
    assert by_id["liveunkn001"].status == "unknown"
    assert by_id["livesoon001"].scheduled_at == "2030-01-01T00:00:00+00:00"
    assert result.past_live_count == 3
    assert result.live_now_count == 1
    assert result.upcoming_count == 1
    assert result.unknown_count == 1
    assert result.past_live_median_views == 2000
    assert result.regular_upload_median_views == 1500
    assert result.past_vs_regular_ratio == 1.33
    assert by_id["livepast001"].outlier_score == 2.0
    assert result.best_weekday is not None
    assert result.best_weekday.key == 5
    assert result.best_hour is not None
    assert result.best_hour.key == 20
    payload = result.to_dict()
    assert "concurrent_view_count" not in payload["streams"][0]
    assert "concurrent_viewers" not in payload
    assert "YouTube Studio" in (result.note or "")


def test_engine_live_timezone_changes_weekday_and_hour() -> None:
    FakeYDL.catalog = _live_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    result = engine.fetch_channel_live("@demo", tz="Asia/Taipei")
    assert result.tz == "Asia/Taipei"
    assert result.best_weekday is not None
    assert result.best_weekday.key == 6
    assert result.best_hour is not None
    assert result.best_hour.key == 4


def test_engine_live_limit_empty_unavailable_and_ssrf() -> None:
    FakeYDL.catalog = _live_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    limited = engine.fetch_channel_live("@demo", limit=2)
    assert [item.video_id for item in limited.streams] == ["livepast001", "livepast002"]

    FakeYDL.catalog = {
        CHANNEL_URL: {"id": "UCabcdefghijklmnopqrstuv", "channel": "Demo Channel", "entries": []},
        STREAMS_URL: {"entries": []},
        "https://www.youtube.com/@demo/videos": {"entries": []},
    }
    empty = engine.fetch_channel_live("@demo")
    assert empty.available is True
    assert empty.streams == []
    assert "no live streams" in (empty.note or "")

    FakeYDL.catalog = {CHANNEL_URL: {"id": "UCabcdefghijklmnopqrstuv", "entries": []}}
    missing = engine.fetch_channel_live("@demo")
    assert missing.available is False
    assert "unavailable" in (missing.note or "")

    FakeYDL.catalog = {}
    with pytest.raises(ValidationError):
        engine.fetch_channel_live("file:///etc/passwd")
    with pytest.raises(ValidationError):
        engine.fetch_channel_live("https://evil.example/@demo")
    with pytest.raises(ValidationError):
        engine.fetch_channel_live("dQw4w9wgGcQ")
    with pytest.raises(ValidationError):
        engine._extract("https://evil.example/@demo/streams", extract_flat=True)


class FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <yt:videoId>livepast001</yt:videoId>
    <link rel="alternate" href="https://www.youtube.com/watch?v=livepast001"/>
    <published>2026-12-11T20:00:00+00:00</published>
    <media:group>
      <media:community>
        <media:statistics views="4000"/>
      </media:community>
    </media:group>
  </entry>
</feed>
"""


def test_engine_live_rss_fallback_fills_missing_views() -> None:
    catalog = _live_catalog()
    catalog[STREAMS_URL]["entries"][0]["view_count"] = None
    catalog["https://www.youtube.com/watch?v=livepast001"] = {
        "id": "livepast001",
        "title": "Friday stream A",
        "live_status": "was_live",
        "was_live": True,
        "timestamp": FRIDAY_A,
        "duration": 3600,
    }
    FakeYDL.catalog = catalog

    def fake_urlopen(request: Any, timeout: int = 20) -> FakeResponse:
        url = request.full_url if hasattr(request, "full_url") else str(request)
        assert "feeds/videos.xml" in url
        assert "UCabcdefghijklmnopqrstuv" in url
        return FakeResponse(RSS_XML.encode("utf-8"))

    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="", urlopen=fake_urlopen)
    result = engine.fetch_channel_live("@demo")
    past = next(item for item in result.streams if item.video_id == "livepast001")
    assert past.view_count == 4000
    assert past.upload_date == "2026-12-11"
    assert past.status == "past_live"


def test_schedule_requires_two_dated_past_streams() -> None:
    streams = [
        LiveStreamItem(
            video_id="livepast001",
            title="Only one",
            url="https://www.youtube.com/watch?v=livepast001",
            status="past_live",
            view_count=1000,
            timestamp=FRIDAY_A,
        )
    ]
    best_weekday, best_hour, weekdays, hours = summarize_live_schedule(streams, "UTC")
    assert best_weekday is None
    assert best_hour is None
    assert weekdays[0].key == 5
    assert hours[0].key == 20


def test_cli_and_service_live(fake_engine) -> None:
    set_engine(fake_engine)
    payload = channel_live("@demo", tz="UTC")
    assert payload.handle == "@demo"
    assert payload.past_live_median_views == 3000
    assert payload.best_weekday is not None
    assert payload.best_weekday.key == 5

    json_result = runner.invoke(app, ["live", "@demo", "--json", "--tz", "UTC"])
    assert json_result.exit_code == 0, json_result.stdout + json_result.stderr
    assert '"status": "past_live"' in json_result.stdout
    assert '"status": "live_now"' in json_result.stdout
    assert '"status": "upcoming"' in json_result.stdout
    assert "concurrent_view" not in json_result.stdout

    markdown = runner.invoke(app, ["live", "@demo", "--markdown", "--lang", "zh-TW", "--tz", "Asia/Taipei"])
    assert markdown.exit_code == 0, markdown.stdout + markdown.stderr
    assert "直播與首播分析" in markdown.stdout
    assert "同時在線人數" in markdown.stdout

    text = runner.invoke(app, ["live", "@demo"])
    assert text.exit_code == 0, text.stdout + text.stderr
    assert "Past-stream median views" in text.stdout

    bad = runner.invoke(app, ["live", "file:///etc/passwd"])
    assert bad.exit_code != 0
    video = runner.invoke(app, ["live", "dQw4w9wgGcQ"])
    assert video.exit_code != 0
    tz = runner.invoke(app, ["live", "@demo", "--tz", "../UTC"])
    assert tz.exit_code != 0
