from __future__ import annotations

from typing import Any

import pytest
from typer.testing import CliRunner

from tests.helpers import FakeYDL
from tubescout.analytics import playlist_sequence_insight, playlist_total_runtime
from tubescout.cli import app
from tubescout.engine import EngineError, YoutubeEngine
from tubescout.models import PlaylistVideo, VideoMetrics
from tubescout.service import playlist_videos, set_engine
from tubescout.validate import (
    ValidationError,
    playlist_canonical_url,
    validate_playlist_id,
    validate_playlist_target,
    validate_playlist_url,
)

runner = CliRunner()

PLAYLIST_ID = "PLdemoPlaylist01"
CANONICAL = f"https://www.youtube.com/playlist?list={PLAYLIST_ID}"


@pytest.mark.parametrize(
    "value",
    [
        PLAYLIST_ID,
        "UUabcdefghijklmnopqrstuv",
        "OLAK5uy_abcdefghijklmnopqr",
        "FLabcdefghijklmnopqrstuv",
        "RDdQw4w9wgGcQxx",
        "LLabcdefghijklmnopqrstuv",
        f"https://www.youtube.com/playlist?list={PLAYLIST_ID}",
        f"https://youtube.com/playlist?list={PLAYLIST_ID}",
        f"https://m.youtube.com/playlist?list={PLAYLIST_ID}",
        f"https://music.youtube.com/playlist?list={PLAYLIST_ID}",
        f"https://www.youtube.com/watch?v=dQw4w9wgGcQ&list={PLAYLIST_ID}",
    ],
)
def test_accepts_valid_playlist_targets(value: str) -> None:
    parsed = validate_playlist_target(value)
    assert parsed.kind == "playlist"
    assert parsed.playlist_id
    assert parsed.canonical_url == playlist_canonical_url(parsed.playlist_id)
    assert parsed.canonical_url.startswith("https://www.youtube.com/playlist?list=")


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "LL",
        "WL",
        "PLshort",
        "PLinvalid!idxxxx",
        "XXabcdefghijklm",
        "PL" + ("a" * 80),
        "file:///etc/passwd",
        "http://www.youtube.com/playlist?list=PLdemoPlaylist01",
        "https://evil.example/playlist?list=PLdemoPlaylist01",
        "https://youtube.com.evil.example/playlist?list=PLdemoPlaylist01",
        "https://www.youtube.com.evil.example/playlist?list=PLdemoPlaylist01",
        "https://user:pass@www.youtube.com/playlist?list=PLdemoPlaylist01",
        "https://www.youtube.com:8443/playlist?list=PLdemoPlaylist01",
        "https://127.0.0.1/playlist?list=PLdemoPlaylist01",
        "https://youtu.be/dQw4w9wgGcQ?list=PLdemoPlaylist01",
        "https://www.youtube.com/watch?v=dQw4w9wgGcQ",
        "https://www.youtube.com/playlist",
        "https://www.youtube.com/playlist?list=",
        "https://www.youtube.com/playlist?list=PLdemoPlaylist01&list=UUabcdefghijklmnopqrstuv",
        "https://%77%77%77.youtube.com/playlist?list=PLdemoPlaylist01",
        "https://www.youtube.com/playlist?list=PLdemoPlaylist01/../watch",
        "javascript:alert(1)",
        "/etc/passwd",
    ],
)
def test_rejects_ssrf_and_invalid_playlist_targets(value: str) -> None:
    with pytest.raises(ValidationError):
        validate_playlist_target(value)


def test_playlist_id_and_url_helpers() -> None:
    assert validate_playlist_id(f"  {PLAYLIST_ID}  ") == PLAYLIST_ID
    parsed = validate_playlist_url(CANONICAL)
    assert parsed.playlist_id == PLAYLIST_ID
    with pytest.raises(ValidationError):
        validate_playlist_url("https://evil.example/playlist?list=PLdemoPlaylist01")


def _playlist_catalog() -> dict[str, dict[str, Any]]:
    return {
        CANONICAL: {
            "id": PLAYLIST_ID,
            "title": "Demo Playlist",
            "channel": "Demo Channel",
            "channel_id": "UCabcdefghijklmnopqrstuv",
            "playlist_count": 4,
            "entries": [
                {
                    "id": "plistshort1",
                    "title": "Playlist Short A",
                    "url": "https://www.youtube.com/shorts/plistshort1",
                    "view_count": 3400,
                    "duration": 28,
                    "playlist_index": 1,
                },
                {
                    "id": "plistshort2",
                    "title": "Playlist Short B",
                    "url": "https://www.youtube.com/shorts/plistshort2",
                    "view_count": 1000,
                    "duration": 22,
                    "playlist_index": 2,
                },
                {
                    "id": "plistlong01",
                    "title": "Playlist Long A",
                    "url": "https://www.youtube.com/watch?v=plistlong01",
                    "view_count": 800,
                    "duration": 720,
                    "playlist_index": 3,
                },
                {
                    "id": "plistlong02",
                    "title": "Playlist Long B",
                    "url": "https://www.youtube.com/watch?v=plistlong02",
                    "view_count": 400,
                    "duration": 540,
                    "playlist_index": 4,
                },
            ],
        }
    }


def test_engine_playlist_flat_extract_medians_outliers_and_sequence() -> None:
    FakeYDL.catalog = _playlist_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    result = engine.fetch_playlist(
        f"https://music.youtube.com/playlist?list={PLAYLIST_ID}",
        limit=50,
    )
    assert result.url == CANONICAL
    assert result.title == "Demo Playlist"
    assert result.owner == "Demo Channel"
    assert result.item_count == 4
    assert [item.video.video_id for item in result.videos] == [
        "plistshort1",
        "plistshort2",
        "plistlong01",
        "plistlong02",
    ]
    assert [item.position for item in result.videos] == [1, 2, 3, 4]
    assert result.shorts_count == 2
    assert result.long_form_count == 2
    assert result.shorts_median_views == 2200
    assert result.long_form_median_views == 600
    assert result.median_views == 900
    assert result.total_runtime_seconds == 1310
    short = result.videos[0].video
    assert short.content_type == "short"
    assert short.outlier_score == 1.55
    assert result.sequence_insight.trend == "declining"
    assert result.sequence_insight.best_positions[0]["position"] == 1
    assert "public-data" in result.sequence_insight.note.lower() or "Public-data" in (
        result.sequence_insight.note
    )
    assert "YouTube Studio" in (result.note or "")


def test_engine_playlist_limit_and_empty() -> None:
    FakeYDL.catalog = _playlist_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    limited = engine.fetch_playlist(PLAYLIST_ID, limit=2)
    assert limited.sampled_count == 2
    assert [item.video.video_id for item in limited.videos] == ["plistshort1", "plistshort2"]

    FakeYDL.catalog = {CANONICAL: {"id": PLAYLIST_ID, "title": "Empty", "entries": []}}
    empty = engine.fetch_playlist(PLAYLIST_ID)
    assert empty.videos == []
    assert empty.sampled_count == 0
    assert "no videos" in (empty.note or "")


def test_engine_playlist_rejects_ssrf_before_ydl() -> None:
    FakeYDL.catalog = {}
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    with pytest.raises(ValidationError):
        engine.fetch_playlist("https://evil.example/playlist?list=PLdemoPlaylist01")
    with pytest.raises(ValidationError):
        engine.fetch_playlist("file:///etc/passwd")
    with pytest.raises(ValidationError):
        engine._extract("https://evil.example/playlist?list=PLdemoPlaylist01", extract_flat=True)
    with pytest.raises(ValidationError):
        engine._extract("https://www.youtube.com/playlist?list=PLshort", extract_flat=True)
    with pytest.raises(ValidationError):
        engine._extract("https://music.youtube.com/playlist?list=PLdemoPlaylist01", extract_flat=True)


def test_engine_playlist_unavailable_is_error() -> None:
    FakeYDL.catalog = {}
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    with pytest.raises(EngineError, match="public playlist"):
        engine.fetch_playlist(PLAYLIST_ID)


def test_playlist_runtime_and_sequence_helpers() -> None:
    videos = [
        VideoMetrics("a", "A", "https://www.youtube.com/watch?v=aaaaaaaaaaa", "long", 100, duration_seconds=10),
        VideoMetrics("b", "B", "https://www.youtube.com/watch?v=bbbbbbbbbbb", "long", 50, duration_seconds=20),
    ]
    assert playlist_total_runtime(videos) == 30
    items = [PlaylistVideo(position=index, video=video) for index, video in enumerate(videos, start=1)]
    insight = playlist_sequence_insight(items)
    assert insight.trend == "insufficient"
    assert insight.best_positions[0]["title"] == "A"


def test_cli_and_service_playlist(fake_engine) -> None:
    set_engine(fake_engine)
    payload = playlist_videos(PLAYLIST_ID, limit=50)
    assert payload.title == "Demo Playlist"
    assert payload.videos[0].video.outlier_score is not None

    json_result = runner.invoke(app, ["playlist", PLAYLIST_ID, "--json"])
    assert json_result.exit_code == 0, json_result.stdout + json_result.stderr
    assert '"playlist_id": "PLdemoPlaylist01"' in json_result.stdout
    assert '"position": 1' in json_result.stdout
    assert '"is_short": true' in json_result.stdout

    markdown = runner.invoke(
        app,
        ["playlist", f"https://www.youtube.com/playlist?list={PLAYLIST_ID}", "--markdown", "--lang", "zh-TW"],
    )
    assert markdown.exit_code == 0, markdown.stdout + markdown.stderr
    assert "播放清單分析" in markdown.stdout
    assert "公開中繼資料" in markdown.stdout

    text = runner.invoke(app, ["playlist", PLAYLIST_ID])
    assert text.exit_code == 0, text.stdout + text.stderr
    assert "Sequence insight" in text.stdout

    bad = runner.invoke(app, ["playlist", "https://evil.example/playlist?list=PLdemoPlaylist01"])
    assert bad.exit_code != 0
    too_long = runner.invoke(app, ["playlist", "PL" + ("a" * 80)])
    assert too_long.exit_code != 0
    userinfo = runner.invoke(
        app, ["playlist", "https://user:pass@www.youtube.com/playlist?list=PLdemoPlaylist01"]
    )
    assert userinfo.exit_code != 0
