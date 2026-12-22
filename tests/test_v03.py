from __future__ import annotations

from typing import Any

import pytest
from typer.testing import CliRunner

from tests.helpers import FakeYDL
from tubescout.analytics import extract_hashtags_from_text, top_co_hashtags
from tubescout.cli import app
from tubescout.engine import YoutubeEngine
from tubescout.service import hashtag_videos, set_engine
from tubescout.validate import (
    ValidationError,
    hashtag_feed_url,
    validate_hashtag,
    validate_hashtag_feed_url,
)

runner = CliRunner()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("#AI", "AI"),
        ("AI", "AI"),
        ("ai台灣", "ai台灣"),
        ("  #Shorts_TW  ", "Shorts_TW"),
        ("機器學習", "機器學習"),
    ],
)
def test_validate_hashtag_accepts_good_tags(raw: str, expected: str) -> None:
    assert validate_hashtag(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "#",
        "../etc/passwd",
        "..",
        "foo/bar",
        "foo?bar",
        "foo bar",
        "https://evil.example/hashtag/AI",
        "https://www.youtube.com/hashtag/AI",
        "file:///etc/passwd",
        "AI#Shorts",
        "tag!",
        "a" * 101,
        "foo\\bar",
        "%2e%2e",
        "AI/../secret",
    ],
)
def test_validate_hashtag_rejects_bad_tags(raw: str) -> None:
    with pytest.raises(ValidationError):
        validate_hashtag(raw)


def test_hashtag_url_construction_is_allowlisted_and_encoded() -> None:
    assert hashtag_feed_url("#AI") == "https://www.youtube.com/hashtag/AI"
    encoded = hashtag_feed_url("ai台灣")
    assert encoded == "https://www.youtube.com/hashtag/ai%E5%8F%B0%E7%81%A3"
    assert validate_hashtag_feed_url(encoded) == encoded
    with pytest.raises(ValidationError):
        validate_hashtag_feed_url("https://evil.example/hashtag/AI")
    with pytest.raises(ValidationError):
        validate_hashtag_feed_url("http://www.youtube.com/hashtag/AI")
    with pytest.raises(ValidationError):
        validate_hashtag_feed_url("https://www.youtube.com/hashtag/AI/../watch")
    with pytest.raises(ValidationError):
        validate_hashtag_feed_url("https://www.youtube.com/hashtag/AI?x=1")
    with pytest.raises(ValidationError):
        validate_hashtag_feed_url("https://youtube.com/hashtag/AI")


def test_co_hashtags_and_extraction() -> None:
    assert extract_hashtags_from_text("Hello #AI and #台灣_1") == ["AI", "台灣_1"]
    ranked = top_co_hashtags(
        [
            "Clip #AI #Shorts #台灣",
            "Another #Shorts #Podcast",
            "Long #Podcast #Shorts",
        ],
        "AI",
    )
    assert [(item.tag, item.count) for item in ranked[:2]] == [("Shorts", 3), ("Podcast", 2)]
    assert all(item.tag.casefold() != "ai" for item in ranked)


def _hashtag_catalog(url: str) -> dict[str, dict[str, Any]]:
    return {
        url: {
            "id": "AI",
            "title": "#AI",
            "entries": [
                {
                    "id": "hashshort01",
                    "title": "AI demo #Shorts #台灣",
                    "description": "Public short #Shorts",
                    "url": "https://www.youtube.com/shorts/hashshort01",
                    "view_count": 3400,
                    "like_count": 200,
                    "comment_count": 20,
                    "duration": 28,
                    "upload_date": "20261218",
                    "channel": "Demo Channel",
                },
                {
                    "id": "hashshort02",
                    "title": "Quiet AI clip #Shorts",
                    "url": "https://www.youtube.com/shorts/hashshort02",
                    "view_count": 1000,
                    "like_count": 80,
                    "comment_count": 8,
                    "duration": 22,
                    "upload_date": "20261210",
                    "channel": "Demo Channel",
                },
                {
                    "id": "hashlong001",
                    "title": "AI long interview #Podcast",
                    "description": "Studio talk #Podcast",
                    "url": "https://www.youtube.com/watch?v=hashlong001",
                    "view_count": 5000,
                    "like_count": 300,
                    "comment_count": 40,
                    "duration": 720,
                    "upload_date": "20261212",
                    "channel": "Demo Channel",
                },
                {
                    "id": "hashlong002",
                    "title": "Weekly AI recap #Podcast",
                    "url": "https://www.youtube.com/watch?v=hashlong002",
                    "view_count": 2000,
                    "like_count": 120,
                    "comment_count": 15,
                    "duration": 540,
                    "upload_date": "20261205",
                    "channel": "Demo Channel",
                },
            ],
        }
    }


def test_engine_hashtag_feed_splits_shorts_outliers_and_co_tags() -> None:
    url = hashtag_feed_url("#AI")
    FakeYDL.catalog = _hashtag_catalog(url)
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    result = engine.fetch_hashtag_feed("#AI", limit=30)
    assert result.url == url
    assert result.available is True
    assert [video.video_id for video in result.videos] == [
        "hashshort01",
        "hashshort02",
        "hashlong001",
        "hashlong002",
    ]
    assert result.shorts_count == 2
    assert result.long_form_count == 2
    assert result.shorts_median_views == 2200
    assert result.long_form_median_views == 3500
    short = next(video for video in result.videos if video.video_id == "hashshort01")
    assert short.content_type == "short"
    assert short.outlier_score == 1.55
    tags = {item.tag: item.count for item in result.co_hashtags}
    assert tags["Shorts"] == 2
    assert tags["Podcast"] == 2
    assert tags["台灣"] == 1
    assert "public, partial" in (result.note or "")


def test_engine_hashtag_unicode_url_and_shorts_filter() -> None:
    url = hashtag_feed_url("ai台灣")
    FakeYDL.catalog = _hashtag_catalog(url)
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    result = engine.fetch_hashtag_feed("ai台灣", limit=10, content_filter="shorts")
    assert result.url == "https://www.youtube.com/hashtag/ai%E5%8F%B0%E7%81%A3"
    assert all(video.content_type == "short" for video in result.videos)
    assert result.long_form_count == 0


def test_engine_hashtag_empty_and_unavailable_are_graceful() -> None:
    url = hashtag_feed_url("MissingTag")
    FakeYDL.catalog = {url: {"id": "MissingTag", "title": "#MissingTag", "entries": []}}
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    empty = engine.fetch_hashtag_feed("MissingTag")
    assert empty.available is True
    assert empty.videos == []
    assert empty.shorts_count == 0
    assert "no videos" in (empty.note or "")

    FakeYDL.catalog = {}
    unavailable = engine.fetch_hashtag_feed("MissingTag")
    assert unavailable.available is False
    assert unavailable.videos == []
    assert "unavailable" in (unavailable.note or "").lower()


def test_engine_hashtag_rejects_ssrf_before_ydl() -> None:
    FakeYDL.catalog = {}
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    with pytest.raises(ValidationError):
        engine.fetch_hashtag_feed("https://evil.example/hashtag/AI")
    with pytest.raises(ValidationError):
        engine.fetch_hashtag_feed("../etc/passwd")
    with pytest.raises(ValidationError):
        engine._extract("https://evil.example/hashtag/AI", extract_flat=True)
    with pytest.raises(ValidationError):
        engine._extract("https://www.youtube.com/hashtag/AI/../watch", extract_flat=True)


def test_cli_and_service_hashtag(fake_engine) -> None:
    payload = hashtag_videos("#AI", sort="outlier")
    assert payload.videos[0].outlier_score is not None
    assert payload.sort == "outlier"

    json_result = runner.invoke(app, ["hashtag", "#AI", "--json"])
    assert json_result.exit_code == 0, json_result.stdout + json_result.stderr
    assert '"hashtag": "AI"' in json_result.stdout
    assert '"is_short": true' in json_result.stdout
    assert "Shorts" in json_result.stdout

    shorts = runner.invoke(app, ["hashtag", "AI", "--shorts", "--sort", "views", "--json"])
    assert shorts.exit_code == 0, shorts.stdout + shorts.stderr
    assert "hashlong001" not in shorts.stdout
    assert "hashshort01" in shorts.stdout

    markdown = runner.invoke(app, ["hashtag", "ai台灣", "--markdown", "--lang", "zh-TW"])
    assert markdown.exit_code == 0, markdown.stdout + markdown.stderr
    assert "Hashtag 主題標籤動態" in markdown.stdout
    assert "公開、不完整" in markdown.stdout

    bad = runner.invoke(app, ["hashtag", "../etc/passwd"])
    assert bad.exit_code != 0
    spaced = runner.invoke(app, ["hashtag", "foo bar"])
    assert spaced.exit_code != 0
    too_long = runner.invoke(app, ["hashtag", "a" * 101])
    assert too_long.exit_code != 0


def test_service_hashtag_sort_recent(fake_engine) -> None:
    set_engine(fake_engine)
    recent = hashtag_videos("AI", sort="recent")
    dates = [video.upload_date or "" for video in recent.videos]
    assert dates == sorted(dates, reverse=True)
