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


def test_business(tmp_path):
    from types import SimpleNamespace

    from tests.helpers import sample_channel
    from tubescout.business import business, revenue
    from tubescout.storage import save_snapshot

    db = tmp_path / "d"
    for i in (1, 2):
        save_snapshot(sample_channel(i), db)
    rows = business(["@demo", "@rival"], db=db)["formats"]
    assert rows[0]["suggested_usd"] == 40 and len(rows) == 4

    def get(url, params, **kwargs):
        assert params["ids"] == "channel==MINE"
        return SimpleNamespace(
            status_code=200, json=lambda: dict(columnHeaders=[dict(name="estimatedRevenue")], rows=[[5]])
        )

    assert revenue(SimpleNamespace(get=get), "2025-01-01", "2025-01-02")["estimated_usd"] == 5


def test_companion(tmp_path):
    from starlette.testclient import TestClient

    from tests.helpers import sample_channel
    from tubescout.storage import save_snapshot
    from tubescout.watch import watch
    from tubescout.web import application

    db = tmp_path / "d"
    save_snapshot(sample_channel(), db)
    watch("add", ["@demo"], db=db)
    with TestClient(application(db), base_url="http://localhost") as client:
        r = client.get("/api/v1/companion?video=short000001").json()
        assert r["outlier"] == 3.4 and "curve" not in r
        assert client.get("/api/v1/companion?video=unknown0001").json()["missing"]


def test_memory(tmp_path):
    from tubescout.library import memory, personalize

    db = tmp_path / "notes"
    memory("published", "photo", "short000001", db=db)
    memory("preference", "quick", db=db)
    assert memory("search", "照片", db=db)[0]["source"].endswith("short000001")
    p = personalize(["photo", "other"], db)
    assert p["topics"] == ["other"] and p["preferences"][0]["body"] == "quick"


def test_board(tmp_path):
    import pytest
    from starlette.testclient import TestClient

    from tubescout.production import board, grant, schedule
    from tubescout.web import application

    db = tmp_path / "board"
    editor = grant("ed", "editor", db)
    reader = grant("read", "viewer", db)
    with pytest.raises(PermissionError):
        board(db, reader, {"title": "x"})
    data = board(db, editor, dict(title="demo", due="2027-01-01"))
    assert data["cards"][0]["stage"] == "idea"
    change = dict(id=1, revision=1, stage="shoot")
    with TestClient(application(db), base_url="http://localhost") as client:
        headers = {"Origin": "http://localhost", "Authorization": "Bearer " + editor}
        assert client.post("/api/board/state", json=change, headers=headers).status_code == 200
        assert client.post("/api/board/state", json=change, headers=headers).status_code == 409
    assert schedule(db, tmp_path / "a.ics") == 1
    grant("ed", "revoke", db)
    with pytest.raises(PermissionError):
        board(db, editor)


def test_kpi(tmp_path):
    from tests.test_creator import cohort
    from tubescout.production import progress

    db = tmp_path / "metric"
    cohort(db)
    row = progress(["@demo"], "2025-01", 1000, db)[0]
    assert row["matched"] == 3 and row["views_delta"] == 606


def test_crew(tmp_path, monkeypatch):
    from tests.helpers import sample_channel
    from tubescout import crew
    from tubescout.library import memory
    from tubescout.storage import save_snapshot

    db = tmp_path / "db"
    save_snapshot(sample_channel(), db)
    memory("preference", "concise", db=db)
    calls = []

    def model(name, context, task):
        assert list(context["prior"]) == list(crew.ROLES)[: len(calls)]
        calls.append(task(context))
        return "draft <script>"

    monkeypatch.setattr(crew, "local_model", model)
    data = crew.plan(["@demo"], "AI <script>", db=db, model="fixture")
    assert len(calls) == 8 and len(data["episodes"]) == 10
    assert data["preferences"] and memory(db=db)[0]["kind"] == "research"
    out = tmp_path / "plan.html"
    crew.render(data, out)
    assert "<script>" not in out.read_text()
    assert not crew.plan(["@demo"], "AI", db=db, private=False)["preferences"]


def test_calendar_export(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from tubescout.production import board, grant, schedule

    db = tmp_path / "d"
    credential = grant("ed", "editor", db)
    board(db, credential, dict(title="企劃", due="2027-01-05"))
    ids = []

    def post(url, params, json, **kwargs):
        assert url.startswith("https://www.googleapis.com/calendar/") and params["sendUpdates"] == "none"
        assert json["end"]["date"] == "2027-01-06"
        ids.append(json["id"])
        return SimpleNamespace(status_code=201 if len(ids) == 1 else 409)

    def auth(path, calendar_access):
        assert calendar_access
        return nullcontext(SimpleNamespace(post=post))

    monkeypatch.setattr("tubescout.owner.authorize", auth)
    for _ in range(2):
        assert schedule(db, client="fixture") == 1
    assert ids[0] == ids[1]


def test_library_private(tmp_path):
    from tests.helpers import sample_channel
    from tubescout.crew import plan
    from tubescout.library import memory
    from tubescout.storage import save_snapshot

    db = tmp_path / "d"
    save_snapshot(sample_channel(), db)
    memory("preference", "do not share", db=db)
    data = plan(["@demo"], "photo", db=db, private=False)
    assert "do not share" not in str(data) and len(memory(db=db)) == 1
