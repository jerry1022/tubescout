from tubescout.models import ChannelLiveResult, LiveStreamItem


def test_broadcast(tmp_path, monkeypatch):
    from tubescout.broadcast import broadcast

    def fetch(key, tz):
        return ChannelLiveResult(
            None,
            key,
            key,
            "",
            "",
            tz,
            True,
            None,
            [LiveStreamItem(key[1:], "hello\nworld", "", "live_now", release_timestamp=100)],
        )

    monkeypatch.setattr("tubescout.broadcast.channel_live", fetch)
    out = tmp_path / "demo.ics"
    db = tmp_path / "db"
    data = broadcast(["@one", "@two"], db, ics=out)
    assert data["possible_overlap"] and "BEGIN:VEVENT" in out.read_text()
    assert not broadcast(["@one"], db)["started"]


def test_story(monkeypatch):
    from types import SimpleNamespace

    from tubescout.models import TranscriptSegment
    from tubescout.story import story

    cues = [TranscriptSegment(i, i + 10, s) for i, s in [(0, "How to edit?"), (10, "How to edit?"), (55, "Next audio")]]
    monkeypatch.setattr("tubescout.story.video_transcript", lambda _: SimpleNamespace(segments=cues))
    data = story(["a", "b"], "音效")
    assert len(data["matches"]) == 2 and data["matches"][0]["start"] == 55
    assert data["videos"]["a"]["chapters"][0]["repeated"] == 1


def test_vision(tmp_path, monkeypatch):
    import io

    from PIL import Image

    from tubescout import vision

    out = tmp_path / "out.html"
    for i in ["blue", "blue", "red"]:
        stream = io.BytesIO()
        Image.new("RGB", (640, 360), i).save(stream, "PNG")
        monkeypatch.setattr(vision, "fetch_https_bytes", lambda *args, stream=stream, **kw: stream.getvalue())
        data = vision.vision("short000001", tmp_path / "db", html=out if i == "red" else None)
    assert data["versions"] == 2 and out.read_text().count("<img") == 2
