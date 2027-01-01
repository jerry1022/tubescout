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


def test_ledger(tmp_path, monkeypatch):
    from tubescout import ledger

    db = tmp_path / "l"
    r = dict(
        channel="@demo",
        video="v",
        kind="long",
        at=86400,
        due=604800,
        views24=100,
        prediction=dict(expected=200),
        end=None,
    )
    monkeypatch.setattr(ledger, "forecast", lambda *_: {"launches": [r]})
    ledger.ledger(["@demo"], db, 86400)
    r["prediction"]["expected"] = 999
    ledger.ledger(["@demo"], db, 86500)
    r.update(end=604800, actual=200)
    data = ledger.ledger(["@demo"], db, 604801)
    assert len(data["records"]) == 1 and data["ranking"][0]["median_error_pct"] == 0
    assert "999" not in data["records"][0]["models"]


def test_market(tmp_path):
    from tubescout.markets import market

    source = tmp_path / "chart.csv"
    source.write_text(
        "region,video_id,title,date\nUS,1,AI News,2026-01-01\nUS,2,AI Art,2026-01-02\nTW,3,AI </script>,2026-01-04"
    )
    out = tmp_path / "map.html"
    trends = tmp_path / "trends.csv"
    trends.write_text("Week,AI\n1,40\n2,50")
    result = market(tmp_path / "db", ["TW", "US"], source, trends, html=out)
    assert result["topics"][0]["lag_days"] == 3 and result["trends"]["AI"]["change"] == 10
    assert "AI </script>" not in out.read_text()
