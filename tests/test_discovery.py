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


def test_universe(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from tubescout import universe

    c = sample_channel(title="<script>")
    db = tmp_path / "u"
    save_snapshot(c, db)
    save_snapshot(sample_channel(2), db)
    a, b = c.shorts[:2]
    a.channel_id = c.channel_id
    b.channel_id = "candidate"
    monkeypatch.setattr(universe, "search_videos", lambda *args, **kwargs: [a, b])
    monkeypatch.setattr(
        universe, "video_comments", lambda _: SimpleNamespace(viewer_questions=[SimpleNamespace(text="Cats?")])
    )
    data = universe.universe(["@demo", "@rival"], "foo", ["short000001"], db)
    assert data["edges"][0]["similarity"] == 1
    assert len(data["rivals"]) == 1 and data["demand"][0]["titles"] == 0
    assert "<script>" not in universe.chart(data)


def test_jobs(tmp_path, monkeypatch):
    from tubescout import jobs
    from tubescout.watch import watch

    db = tmp_path / "jobs"
    watch("add", ["@demo"], db=db)
    jobs.jobs(db, True)
    assert len(jobs.jobs(db, True)) == 1
    monkeypatch.setattr(jobs, "refresh", lambda *_: 1 / 0)
    jobs.step(db)
    assert jobs.jobs(db)[0]["state"] == "pending"
    with connect(db) as c:
        c.execute("UPDATE jobs SET state='running',ready=0")
    jobs.jobs(db, recover=True)
    monkeypatch.setattr(jobs, "refresh", lambda *_: sample_channel())
    jobs.step(db)
    assert jobs.jobs(db)[0]["state"] == "done"


def test_pwa(tmp_path):
    from starlette.testclient import TestClient

    from tubescout.web import application

    db = tmp_path / "pwa"
    save_snapshot(sample_channel(), db)
    with TestClient(application(db), base_url="http://localhost") as client:
        for asset in ("app", "manifest.webmanifest", "192.png", "512.png", "sw.js"):
            assert client.get("/" + asset).status_code == 200
        assert client.post("/api/v1/refresh").status_code == 403
        assert client.get("/api/v1/summary?channel=@demo").json()["network"]["nodes"]


def test_archive(tmp_path):
    import gzip
    import sqlite3

    import pytest

    from tubescout.maintenance import maintain

    db = tmp_path / "db"
    for _ in range(2):
        save_snapshot(sample_channel(), db)
    with connect(db) as con:
        con.execute("UPDATE channel_snapshots SET captured_at='2000-01-01'")
    out = tmp_path / "db.gz"
    assert maintain(db=db)["eligible"] == 1
    assert maintain(90, out, True, db)["deleted"] == 1
    with pytest.raises(FileExistsError):
        maintain(90, out, True, db)
    copy = tmp_path / "copy"
    copy.write_bytes(gzip.decompress(out.read_bytes()))
    with sqlite3.connect(copy) as reader:
        assert reader.execute("SELECT count(*) FROM video_snapshots").fetchone()[0] == 12
    with connect(db) as reader:
        assert reader.execute("SELECT count(*) FROM video_snapshots").fetchone()[0] == 6


def test_official(monkeypatch):
    from tubescout.engine import YoutubeEngine

    monkeypatch.setenv("TUBESCOUT_SOURCE", "official")
    engine = YoutubeEngine(api_key="demo")
    data = {
        "channels": {"id": "x", "snippet": {"title": "X"}, "contentDetails": {"relatedPlaylists": {"uploads": "u"}}},
        "playlistItems": {"contentDetails": {"videoId": "xyz"}},
        "videos": {
            "id": "xyz",
            "snippet": {"title": "Y", "publishedAt": "2026-01-01T00:00:00Z"},
            "contentDetails": {"duration": "PT30S"},
        },
    }
    monkeypatch.setattr(engine, "_api_get", lambda k, p: {"items": [data[k]]})
    result = engine.fetch_channel("@demo")
    assert result.shorts[0].published_at and result.subscriber_count is None
