from tests.helpers import sample_channel
from tubescout.discovery import discover
from tubescout.storage import connect, save_snapshot


def test_launch(tmp_path):
    db = tmp_path / "a"
    c = sample_channel()
    c.subscriber_count = 500
    c.shorts[0].published_at = "2026-02-01T00:00:00Z"
    for h in (1, 6):
        c.shorts[0].view_count = 3400 + h
        save_snapshot(c, db)
        with connect(db) as con:
            con.execute(
                "update channel_snapshots set captured_at=? where id=(select max(id) from channel_snapshots)",
                (f"2026-02-01T0{h}:00:00+00:00",),
            )
    report = discover(["@demo"], db=db)
    assert "short000001" in report["breakouts"]
    a, b = report["battle"][:2]
    assert a["hourly"] == 1 and a["milestones"]["6"]["views"] == 3406
    assert not b["milestones"]["1"] and not a["milestones"]["24"]


def test_topics(tmp_path):
    from tubescout.topics import topics

    db = tmp_path / "b"
    for i in (1, 2):
        c = sample_channel(i)
        v = c.shorts[0]
        v.video_id = str(i)
        v.title = "AI travel" if i == 1 else "人工智慧の旅"
        save_snapshot(c, db)
    row = next(r for r in topics(["@demo", "@rival"], db)["heatmap"] if r["topic"] == "ai")
    assert row["counts"][-1] == 2 and row["spreading"] and row["gap"]


def test_lab(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from tubescout import lab
    from tubescout.models import TranscriptSegment

    c = sample_channel()
    db = tmp_path / "c"
    save_snapshot(c, db)
    cues = [TranscriptSegment(i, i + 5, t) for i, t in zip((0, 5, 10), ("Why?", "But then", "Subscribe!"), strict=True)]
    monkeypatch.setattr(lab, "video_transcript", lambda _: SimpleNamespace(segments=cues))
    result = lab.lab(["@demo"], "Deep Dive", ["short000001"], db)
    script = result["scripts"]["short000001"]
    assert script["clips"][0]["end"] == 15 and script["turns"] and script["cta"]
    assert result["hits"]["hooks"] == {"question": 1}
    assert result["titles"][0]["similarity"] == 1
    assert "untrusted" in lab.prompt(result)
