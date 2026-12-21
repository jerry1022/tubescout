from __future__ import annotations

from typing import Any

import pytest

from tests.helpers import FakeYDL
from tubescout.engine import YoutubeEngine
from tubescout.validate import ValidationError


def _channel_catalog() -> dict[str, dict[str, Any]]:
    return {
        "https://www.youtube.com/@demo": {
            "id": "UCabcdefghijklmnopqrstuv",
            "channel_id": "UCabcdefghijklmnopqrstuv",
            "channel": "Demo Channel",
            "uploader_id": "@demo",
            "channel_follower_count": 12000,
            "description": "Public demo",
            "entries": [],
        },
        "https://www.youtube.com/@demo/shorts": {
            "entries": [
                {
                    "id": "short000001",
                    "title": "Breakout Short",
                    "url": "https://www.youtube.com/shorts/short000001",
                    "view_count": 3400,
                },
                {
                    "id": "short000002",
                    "title": "Typical Short",
                    "url": "https://www.youtube.com/shorts/short000002",
                    "view_count": 1000,
                },
            ]
        },
        "https://www.youtube.com/@demo/videos": {
            "entries": [
                {
                    "id": "long0000001",
                    "title": "Deep Dive",
                    "url": "https://www.youtube.com/watch?v=long0000001",
                    "view_count": 5000,
                },
                {
                    "id": "long0000002",
                    "title": "Weekly Recap",
                    "url": "https://www.youtube.com/watch?v=long0000002",
                    "view_count": 2000,
                },
            ]
        },
        "https://www.youtube.com/shorts/short000001": {
            "id": "short000001",
            "title": "Breakout Short",
            "webpage_url": "https://www.youtube.com/shorts/short000001",
            "view_count": 3400,
            "like_count": 200,
            "comment_count": 20,
            "duration": 28,
            "upload_date": "20261214",
            "channel_id": "UCabcdefghijklmnopqrstuv",
        },
        "https://www.youtube.com/shorts/short000002": {
            "id": "short000002",
            "title": "Typical Short",
            "webpage_url": "https://www.youtube.com/shorts/short000002",
            "view_count": 1000,
            "like_count": 80,
            "comment_count": 8,
            "duration": 22,
            "upload_date": "20261210",
            "channel_id": "UCabcdefghijklmnopqrstuv",
        },
        "https://www.youtube.com/watch?v=long0000001": {
            "id": "long0000001",
            "title": "Deep Dive",
            "webpage_url": "https://www.youtube.com/watch?v=long0000001",
            "view_count": 5000,
            "like_count": 300,
            "comment_count": 40,
            "duration": 720,
            "upload_date": "20261212",
            "channel_id": "UCabcdefghijklmnopqrstuv",
        },
        "https://www.youtube.com/watch?v=long0000002": {
            "id": "long0000002",
            "title": "Weekly Recap",
            "webpage_url": "https://www.youtube.com/watch?v=long0000002",
            "view_count": 2000,
            "like_count": 120,
            "comment_count": 15,
            "duration": 540,
            "upload_date": "20261205",
            "channel_id": "UCabcdefghijklmnopqrstuv",
        },
        "ytsearch2:AI Shorts": {
            "entries": [
                {
                    "id": "search00001",
                    "title": "AI Shorts TW",
                    "url": "https://www.youtube.com/shorts/search00001",
                    "view_count": 9000,
                    "duration": 35,
                }
            ]
        },
        "https://www.youtube.com/shorts/search00001": {
            "id": "search00001",
            "title": "AI Shorts TW",
            "webpage_url": "https://www.youtube.com/shorts/search00001",
            "view_count": 9000,
            "like_count": 400,
            "comment_count": 50,
            "duration": 35,
            "upload_date": "20261218",
        },
    }


def test_engine_separates_shorts_and_long_form() -> None:
    FakeYDL.catalog = _channel_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    channel = engine.fetch_channel("@demo", limit=12)
    assert [video.video_id for video in channel.shorts] == ["short000001", "short000002"]
    assert [video.video_id for video in channel.long_form] == ["long0000001", "long0000002"]
    assert channel.shorts[0].like_count == 200
    assert channel.shorts_stats.median_views == 2200
    assert channel.shorts[0].outlier_score == 1.55


def test_engine_search_uses_ytsearch_not_raw_url() -> None:
    FakeYDL.catalog = _channel_catalog()
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    videos = engine.search_videos("AI Shorts", limit=2, content_filter="shorts")
    assert len(videos) == 1
    assert videos[0].content_type == "short"


def test_engine_rejects_ssrf_before_ydl() -> None:
    FakeYDL.catalog = {}
    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="")
    with pytest.raises(ValidationError):
        engine.fetch_channel("file:///etc/passwd")
    with pytest.raises(ValidationError):
        engine.fetch_channel("https://evil.example/watch?v=dQw4w9wgGcQ")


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
    <yt:videoId>short000001</yt:videoId>
    <link rel="alternate" href="https://www.youtube.com/shorts/short000001"/>
    <published>2026-12-14T00:00:00+00:00</published>
    <media:group>
      <media:community>
        <media:statistics views="3400"/>
      </media:community>
    </media:group>
  </entry>
</feed>
"""


def test_rss_fallback_fills_missing_public_views() -> None:
    catalog = _channel_catalog()
    catalog["https://www.youtube.com/@demo/shorts"]["entries"][0]["view_count"] = None
    catalog["https://www.youtube.com/shorts/short000001"] = {
        "id": "short000001",
        "title": "Breakout Short",
        "webpage_url": "https://www.youtube.com/shorts/short000001",
    }
    FakeYDL.catalog = catalog

    def fake_urlopen(request: Any, timeout: int = 20) -> FakeResponse:
        url = request.full_url if hasattr(request, "full_url") else str(request)
        assert "feeds/videos.xml" in url
        assert "UCabcdefghijklmnopqrstuv" in url
        return FakeResponse(RSS_XML.encode("utf-8"))

    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="", urlopen=fake_urlopen)
    channel = engine.fetch_channel("@demo", limit=12)
    assert channel.shorts[0].view_count == 3400
    assert channel.shorts[0].upload_date == "2026-12-14"


def test_optional_api_lookup_never_requires_key_and_redacts(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeYDL.catalog = _channel_catalog()
    seen_urls: list[str] = []

    def fake_urlopen(request: Any, timeout: int = 20) -> FakeResponse:
        url = request.full_url if hasattr(request, "full_url") else str(request)
        seen_urls.append(url)
        body = {
            "items": [
                {
                    "id": "short000001",
                    "snippet": {
                        "title": "Breakout Short",
                        "publishedAt": "2026-12-14T00:00:00Z",
                        "channelId": "UCabcdefghijklmnopqrstuv",
                        "channelTitle": "Demo Channel",
                    },
                    "statistics": {"viewCount": "3400", "likeCount": "200", "commentCount": "20"},
                    "contentDetails": {"duration": "PT28S"},
                },
                {
                    "id": "short000002",
                    "snippet": {
                        "title": "Typical Short",
                        "publishedAt": "2026-12-10T00:00:00Z",
                        "channelId": "UCabcdefghijklmnopqrstuv",
                    },
                    "statistics": {"viewCount": "1000", "likeCount": "80", "commentCount": "8"},
                    "contentDetails": {"duration": "PT22S"},
                },
                {
                    "id": "long0000001",
                    "snippet": {"title": "Deep Dive", "publishedAt": "2026-12-12T00:00:00Z"},
                    "statistics": {"viewCount": "5000", "likeCount": "300", "commentCount": "40"},
                    "contentDetails": {"duration": "PT12M"},
                },
                {
                    "id": "long0000002",
                    "snippet": {"title": "Weekly Recap", "publishedAt": "2026-12-05T00:00:00Z"},
                    "statistics": {"viewCount": "2000", "likeCount": "120", "commentCount": "15"},
                    "contentDetails": {"duration": "PT9M"},
                },
            ]
        }
        import json

        return FakeResponse(json.dumps(body).encode("utf-8"))

    engine = YoutubeEngine(ydl_cls=FakeYDL, api_key="SECRETKEY", urlopen=fake_urlopen)
    channel = engine.fetch_channel("@demo")
    assert channel.shorts[0].duration_seconds == 28
    assert seen_urls
    assert all("SECRETKEY" in url for url in seen_urls)
    redacted = engine._redact("failed key=SECRETKEY")
    assert "SECRETKEY" not in redacted
    assert "***" in redacted
