from __future__ import annotations

import pytest

from tubescout.validate import ValidationError, validate_search_query, validate_youtube_target


@pytest.mark.parametrize(
    "value",
    [
        "@demo",
        "@zh_tw.channel",
        "UCabcdefghijklmnopqrstuv",
        "https://www.youtube.com/@demo",
        "https://youtube.com/@demo/shorts",
        "https://m.youtube.com/channel/UCabcdefghijklmnopqrstuv/videos",
        "https://www.youtube.com/watch?v=dQw4w9wgGcQ",
        "https://youtu.be/dQw4w9wgGcQ",
        "https://www.youtube.com/shorts/dQw4w9wgGcQ",
        "https://www.youtube.com/c/CustomName",
        "https://www.youtube.com/user/LegacyName",
    ],
)
def test_accepts_valid_youtube_targets(value: str) -> None:
    parsed = validate_youtube_target(value)
    assert parsed.canonical_url.startswith("https://www.youtube.com/")


@pytest.mark.parametrize(
    "value",
    [
        "file:///etc/passwd",
        "http://www.youtube.com/@demo",
        "https://evil.example/@demo",
        "https://youtube.com.evil.example/@demo",
        "https://www.youtube.com/",
        "https://127.0.0.1/@demo",
        "https://www.youtube.com/watch?v=short",
        "javascript:alert(1)",
        "https://user:pass@www.youtube.com/@demo",
        "https://www.youtube.com:8443/@demo",
        "/etc/passwd",
        "https://www.youtube.com/redirect?q=https://evil.example",
        "",
        "@x",
        "not a handle",
    ],
)
def test_rejects_ssrf_and_invalid_targets(value: str) -> None:
    with pytest.raises(ValidationError):
        validate_youtube_target(value)


def test_search_query_rejects_urls_and_paths() -> None:
    assert validate_search_query("  AI Shorts  ") == "AI Shorts"
    with pytest.raises(ValidationError):
        validate_search_query("https://evil.example")
    with pytest.raises(ValidationError):
        validate_search_query("file:///etc/passwd")
    with pytest.raises(ValidationError):
        validate_search_query("   ")
