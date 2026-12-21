from __future__ import annotations

import json
from typing import Any

import pytest
from typer.testing import CliRunner

from tests.helpers import FakeYDL
from tubescout.captions import CaptionParseError, parse_caption_payload, segments_to_text
from tubescout.cli import app
from tubescout.engine import EngineError, YoutubeEngine
from tubescout.questions import is_viewer_question
from tubescout.suggest import parse_suggest_payload
from tubescout.validate import (
    ValidationError,
    validate_caption_url,
    validate_suggest_url,
    validate_video_target,
)

runner = CliRunner()

WATCH_URL = "https://www.youtube.com/watch?v=dQw4w9wgGcQ"
SHORT_URL = "https://www.youtube.com/watch?v=short000001"
CAPTION_URL = "https://www.youtube.com/api/timedtext?v=dQw4w9wgGcQ&lang=en&fmt=vtt"
EVIL_CAPTION_URL = "https://evil.example/captions.vtt"

VTT_PAYLOAD = """WEBVTT

00:00:00.000 --> 00:00:01.500
Welcome back

00:00:01.500 --> 00:00:03.000
Today we mine viewer questions
"""

JSON3_PAYLOAD = {
    "events": [
        {"tStartMs": 0, "dDurationMs": 1500, "segs": [{"utf8": "Welcome back"}]},
        {"tStartMs": 1500, "dDurationMs": 1500, "segs": [{"utf8": "Next topic?"}]},
    ]
}

SRV3_PAYLOAD = """<?xml version="1.0" encoding="utf-8"?>
<timedtext>
  <body>
    <p t="0" d="1500">Welcome back</p>
    <p t="1500" d="1200">請問這個怎麼做？</p>
  </body>
</timedtext>
"""

SUGGEST_PAYLOAD = '["AI Shorts",["AI Shorts tutorial","AI Shorts 台灣","AI Shorts ideas"]]'


class FakeResponse:
    def __init__(self, payload: bytes, url: str) -> None:
        self._payload = payload
        self._url = url

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            return self._payload
        return self._payload[:size]

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _video_info(video_id: str, *, short: bool = False) -> dict[str, Any]:
    return {
        "id": video_id,
        "title": "Breakout Short" if short else "Never Gonna Give You Up",
        "webpage_url": (
            f"https://www.youtube.com/shorts/{video_id}"
            if short
            else f"https://www.youtube.com/watch?v={video_id}"
        ),
        "view_count": 3400 if short else 1_000_000,
        "like_count": 200 if short else 10_000,
        "comment_count": 20 if short else 500,
        "duration": 28 if short else 213,
        "upload_date": "20261214",
        "channel_id": "UCabcdefghijklmnopqrstuv",
        "channel": "Demo Channel",
        "uploader_id": "@demo",
        "channel_url": "https://www.youtube.com/channel/UCabcdefghijklmnopqrstuv",
        "description": "Public demo video",
        "tags": ["analytics", "shorts"] if short else ["music"],
        "categories": ["Education"] if short else ["Music"],
        "media_type": "short" if short else "video",
        "language": "en",
        "subtitles": {
            "en": [{"ext": "vtt", "url": CAPTION_URL, "name": "English"}],
        },
        "automatic_captions": {
            "zh-TW": [
                {
                    "ext": "json3",
                    "url": "https://www.youtube.com/api/timedtext?v=dQw4w9wgGcQ&lang=zh-TW&fmt=json3",
                    "name": "Chinese (Taiwan)",
                }
            ]
        },
        "comments": [
            {
                "id": "c1",
                "parent": "root",
                "author": "Ada",
                "author_url": "https://www.youtube.com/@ada",
                "text": "How to pick the next Short topic?",
                "like_count": 12,
                "timestamp": 1767000000,
                "_time_text": "1 day ago",
            },
            {
                "id": "c1r",
                "parent": "c1",
                "author": "Demo Channel",
                "text": "Glad it helped",
                "like_count": 1,
            },
            {
                "id": "c2",
                "parent": "root",
                "author": "Bo",
                "author_url": "https://www.youtube.com/@bo",
                "text": "Great breakdown, thanks!",
                "like_count": 4,
                "timestamp": 1767000100,
            },
            {
                "id": "c3",
                "parent": "root",
                "author": "Chen",
                "author_url": "https://www.youtube.com/@chen",
                "text": "請問這個怎麼做？",
                "like_count": 8,
                "timestamp": 1767000200,
            },
        ],
    }


def test_validate_video_id_and_urls() -> None:
    parsed = validate_video_target("dQw4w9wgGcQ")
    assert parsed.video_id == "dQw4w9wgGcQ"
    assert parsed.canonical_url == WATCH_URL
    shorts = validate_video_target("https://www.youtube.com/shorts/dQw4w9wgGcQ")
    assert shorts.video_id == "dQw4w9wgGcQ"
    with pytest.raises(ValidationError):
        validate_video_target("@demo")
    with pytest.raises(ValidationError):
        validate_video_target("file:///etc/passwd")


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/api/timedtext?v=dQw4w9wgGcQ&lang=en",
        "https://r1---sn-abc.googlevideo.com/timedtext?v=dQw4w9wgGcQ",
        "https://youtube.googleapis.com/youtubei/v1/player",
    ],
)
def test_caption_url_allowlist_accepts_youtube_google(url: str) -> None:
    assert validate_caption_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "http://www.youtube.com/api/timedtext?v=dQw4w9wgGcQ",
        "https://evil.example/api/timedtext",
        "https://youtube.com.evil.example/api/timedtext",
        "https://127.0.0.1/api/timedtext",
        "https://[::1]/api/timedtext",
        "file:///etc/passwd",
        "https://user:pass@www.youtube.com/api/timedtext",
        "https://www.youtube.com:8443/api/timedtext",
        "https://suggestqueries.google.com/complete/search?q=test",
    ],
)
def test_caption_url_allowlist_rejects_ssrf(url: str) -> None:
    with pytest.raises(ValidationError):
        validate_caption_url(url)


def test_suggest_url_is_pinned() -> None:
    safe = "https://suggestqueries.google.com/complete/search?client=youtube&ds=yt&q=AI"
    assert validate_suggest_url(safe) == safe
    with pytest.raises(ValidationError):
        validate_suggest_url("https://evil.example/complete/search?q=AI")
    with pytest.raises(ValidationError):
        validate_suggest_url("http://suggestqueries.google.com/complete/search?q=AI")


def test_parse_caption_formats() -> None:
    vtt = parse_caption_payload(VTT_PAYLOAD, "vtt")
    assert [segment.text for segment in vtt] == [
        "Welcome back",
        "Today we mine viewer questions",
    ]
    json3 = parse_caption_payload(json.dumps(JSON3_PAYLOAD), "json3")
    assert json3[1].text == "Next topic?"
    srv = parse_caption_payload(SRV3_PAYLOAD, "srv3")
    assert srv[1].text == "請問這個怎麼做？"
    assert "Welcome back" in segments_to_text(vtt)
    with pytest.raises(CaptionParseError):
        parse_caption_payload("<!DOCTYPE foo [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]><timedtext/>", "srv3")


def test_question_heuristics_en_and_zh() -> None:
    assert is_viewer_question("How to pick the next Short topic?")
    assert is_viewer_question("Can you cover retention next?")
    assert is_viewer_question("請問這個怎麼做？")
    assert is_viewer_question("為什麼 Shorts 比較容易爆？")
    assert is_viewer_question("這是真的嗎")
    assert not is_viewer_question("Great breakdown, thanks!")
    assert not is_viewer_question("這支影片很實用。")


def test_suggest_payload_parsing() -> None:
    assert parse_suggest_payload(SUGGEST_PAYLOAD) == [
        "AI Shorts tutorial",
        "AI Shorts 台灣",
        "AI Shorts ideas",
    ]
    jsonp = 'window.google.ac.h(["q",[["one",0],["two",0]]])'
    assert parse_suggest_payload(jsonp) == ["one", "two"]


def test_engine_video_details_and_batch() -> None:
    FakeYDL.catalog = {
        WATCH_URL: _video_info("dQw4w9wgGcQ"),
        SHORT_URL: _video_info("short000001", short=True),
    }
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    details = engine.fetch_video("https://youtu.be/dQw4w9wgGcQ")
    assert details.video_id == "dQw4w9wgGcQ"
    assert details.view_count == 1_000_000
    assert details.like_count == 10_000
    assert details.tags == ["music"]
    assert details.categories == ["Music"]
    assert details.channel_handle == "@demo"
    assert details.is_short is False
    batch = engine.fetch_videos(["dQw4w9wgGcQ", "short000001"])
    assert batch[1].is_short is True
    assert batch[1].canonical_url.endswith("/shorts/short000001")
    with pytest.raises(ValidationError):
        engine.fetch_videos(["dQw4w9wgGcQ"] * 51)


def test_engine_transcript_fetches_allowlisted_caption_url() -> None:
    FakeYDL.catalog = {WATCH_URL: _video_info("dQw4w9wgGcQ")}
    seen: list[str] = []

    def fake_urlopen(request: Any, timeout: int = 20) -> FakeResponse:
        url = request.full_url if hasattr(request, "full_url") else str(request)
        seen.append(url)
        return FakeResponse(VTT_PAYLOAD.encode("utf-8"), url)

    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="", urlopen=fake_urlopen)
    result = engine.fetch_transcript("dQw4w9wgGcQ", lang="en", kind="manual")
    assert result.language == "en"
    assert result.kind == "manual"
    assert "viewer questions" in result.text
    assert seen == [CAPTION_URL]


def test_engine_transcript_rejects_ssrf_caption_host() -> None:
    info = _video_info("dQw4w9wgGcQ")
    info["subtitles"] = {"en": [{"ext": "vtt", "url": EVIL_CAPTION_URL}]}
    FakeYDL.catalog = {WATCH_URL: info}
    seen: list[str] = []

    def fake_urlopen(request: Any, timeout: int = 20) -> FakeResponse:
        url = request.full_url if hasattr(request, "full_url") else str(request)
        seen.append(url)
        return FakeResponse(b"nope", url)

    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="", urlopen=fake_urlopen)
    with pytest.raises((ValidationError, EngineError)):
        engine.fetch_transcript("dQw4w9wgGcQ", lang="en", kind="manual")
    assert seen == []


def test_engine_comments_extract_questions() -> None:
    FakeYDL.catalog = {WATCH_URL: _video_info("dQw4w9wgGcQ")}
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    result = engine.fetch_comments("dQw4w9wgGcQ", limit=30, sort="top")
    assert [comment.author_handle for comment in result.comments] == ["@ada", "@bo", "@chen"]
    assert result.comments[0].reply_count == 1
    questions = [comment.text for comment in result.viewer_questions]
    assert "How to pick the next Short topic?" in questions
    assert "請問這個怎麼做？" in questions
    only = engine.fetch_comments("dQw4w9wgGcQ", questions_only=True)
    assert all(comment.is_question for comment in only.comments)


def test_engine_suggest_uses_pinned_host() -> None:
    seen: list[str] = []

    def fake_urlopen(request: Any, timeout: int = 20) -> FakeResponse:
        url = request.full_url if hasattr(request, "full_url") else str(request)
        seen.append(url)
        return FakeResponse(SUGGEST_PAYLOAD.encode("utf-8"), url)

    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="", urlopen=fake_urlopen)
    result = engine.search_suggest("AI Shorts", lang="zh-TW", region="TW")
    assert result.suggestions[1] == "AI Shorts 台灣"
    assert seen
    assert seen[0].startswith("https://suggestqueries.google.com/complete/search?")
    assert "client=youtube" in seen[0]
    assert "hl=zh-TW" in seen[0]
    assert "gl=TW" in seen[0]
    with pytest.raises(ValidationError):
        engine.search_suggest("https://evil.example")


def test_cli_v02_commands(fake_engine) -> None:
    resolved = runner.invoke(app, ["resolve", "https://youtu.be/dQw4w9wgGcQ", "--json"])
    assert resolved.exit_code == 0, resolved.stdout + resolved.stderr
    assert '"video_id": "dQw4w9wgGcQ"' in resolved.stdout

    video = runner.invoke(app, ["video", "dQw4w9wgGcQ", "--json"])
    assert video.exit_code == 0, video.stdout + video.stderr
    assert '"is_short": false' in video.stdout

    batch = runner.invoke(app, ["video", "dQw4w9wgGcQ", "short000001", "--markdown"])
    assert batch.exit_code == 0, batch.stdout + batch.stderr
    assert "Video details" in batch.stdout

    transcript = runner.invoke(app, ["transcript", "dQw4w9wgGcQ", "--format", "timestamps"])
    assert transcript.exit_code == 0, transcript.stdout + transcript.stderr
    assert "[00:00:00.000] Welcome back" in transcript.stdout

    comments = runner.invoke(app, ["comments", "dQw4w9wgGcQ", "--json"])
    assert comments.exit_code == 0, comments.stdout + comments.stderr
    assert "viewer_questions" in comments.stdout
    assert "請問這個怎麼做？" in comments.stdout

    questions = runner.invoke(app, ["comments", "dQw4w9wgGcQ", "--questions-only"])
    assert questions.exit_code == 0, questions.stdout + questions.stderr
    assert "How to pick the next Short topic?" in questions.stdout
    assert "Great breakdown" not in questions.stdout

    suggest = runner.invoke(app, ["suggest", "AI Shorts", "--lang", "zh-TW", "--region", "TW", "--json"])
    assert suggest.exit_code == 0, suggest.stdout + suggest.stderr
    assert "AI Shorts 教學" in suggest.stdout


def test_cli_snapshot_db_flag_still_works(fake_engine, tmp_path) -> None:
    db_path = tmp_path / "cli.db"
    result = runner.invoke(app, ["snapshot", "@demo", "--db", str(db_path), "--json"])
    assert result.exit_code == 0, result.stdout + result.stderr
    assert db_path.exists()
