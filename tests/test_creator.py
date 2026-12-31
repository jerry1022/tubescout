from contextlib import closing
from datetime import datetime, timedelta, timezone

from tests.helpers import sample_channel
from tubescout.forecast import forecast
from tubescout.storage import connect, save_snapshot


def cohort(db):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for i in range(7):
        c = sample_channel()
        c.long_form = []
        c.shorts = c.shorts[:1]
        v = c.shorts[0]
        v.video_id = f"short{i:06}"
        pub = start + timedelta(days=i * 10)
        v.published_at = pub.isoformat()
        v.upload_date = pub.date().isoformat()
        for day in (1, 7):
            v.view_count = (100 + i) * (1 if day == 1 else 3)
            snap = save_snapshot(c, db)
            with closing(connect(db)) as conn, conn:
                conn.execute(
                    "UPDATE channel_snapshots SET captured_at=? WHERE id=?",
                    ((pub + timedelta(days=day)).isoformat(), snap.snapshot_id),
                )


def test_rolling(tmp_path):
    db = tmp_path / "db"
    cohort(db)
    result = forecast(["@demo"], db)
    assert result["backtest"] == {"n": 2, "mae": 0, "coverage": 1}
    assert result["launches"][4]["prediction"] is None
    assert result["launches"][5]["prediction"]["n"] == 5


def test_strategy(tmp_path):
    from tubescout.strategy import strategy

    db = tmp_path / "db"
    cohort(db)
    plan = strategy(["@demo"], "頻率", 7, 28, db)
    assert len(plan["calendar"]) == 30
    assert plan["channels"][0]["scenario"]["views_per_batch"] == 7 * 309


def test_atlas(tmp_path):
    from tubescout.atlas import atlas

    db = tmp_path / "db"
    cohort(db)
    data = atlas(["@demo"], db)
    assert len(data["frames"]) == 14 and len(data["videos"]) == 7
    assert data["frames"][0]["points"] == [[0, 100]]


def test_intel(tmp_path, monkeypatch):
    from tests.test_replay import history
    from tubescout.intel import check_missing, weekly

    db = tmp_path / "db"
    history(db)
    report = weekly(["@demo"], db)
    assert report["channels"]["@demo"]["matched"] > 0
    from types import SimpleNamespace

    monkeypatch.setattr("tubescout.intel.get_engine", lambda: SimpleNamespace(_api_get=lambda *_: {"items": []}))
    assert check_missing(["a"])["a"] == "unavailable_or_private"


def test_feedback(monkeypatch):
    from types import SimpleNamespace

    from tubescout.audience import audience
    from tubescout.models import VideoComment

    def fetch(vid, **kwargs):
        texts = (
            ["Please explain cameras?", "telegram", "Please explain cameras?"]
            if vid.endswith("1")
            else ["Cameras next episode?"]
        )
        return SimpleNamespace(comments=[VideoComment(None, None, None, t) for t in texts])

    monkeypatch.setattr("tubescout.audience.video_comments", fetch)
    data = audience(["short000001", "short000002"])
    assert data["duplicates"] == data["suspected_spam"] == 1
    assert data["next_episode"]["topic"] == "cameras" and data["faq"][0]["count"] == 2


def test_experiment(tmp_path):
    from tubescout.experiments import contrast, experiments

    db = tmp_path / "db"
    cohort(db)
    assert contrast(20, 1, 20, 9)["outcome"] == "insufficient"
    assert contrast(500, 30, 500, 31)["outcome"] == "inconclusive"
    for i in range(4, 7):
        result = experiments("@demo", f"short{i:06}", "title", "old", "number", "idea", [1000, 60, 1000, 150], db)
    assert len(result["knowledge"]) == 3
    assert result["repeat_winners"][0]["label"] == "number"
    assert result["records"][0]["historical"]["n"] == 6


def test_group_cli(tmp_path, monkeypatch):
    import json

    from typer.testing import CliRunner

    from tubescout.cli import app

    monkeypatch.setenv("HOME", str(tmp_path))
    db = str(tmp_path / "db")
    runner = CliRunner()
    for args in (["@demo", "@rival"], []):
        result = runner.invoke(app, ["group", "peers", *args, "--db", db])
        assert result.exit_code == 0, result.output
        assert json.loads(result.output) == ["@demo", "@rival"]


def test_operations(tmp_path, monkeypatch):
    import time

    import pytest

    from tubescout.maintenance import maintain
    from tubescout.operations import groups, metric, restore, usage

    db = tmp_path / "d"
    cohort(db)
    assert groups("demo", ["@demo"], db) == groups("demo", db=db)
    backup = tmp_path / "a.gz"
    maintain(archive=backup, db=db)
    copy = tmp_path / "copy"
    restore(backup, copy)
    assert forecast(["@demo"], db) == forecast(["@demo"], copy)
    with pytest.raises(FileExistsError):
        restore(backup, copy)
    monkeypatch.setenv("TUBESCOUT_METRICS", str(tmp_path / "metrics"))
    metric("youtube", "search", time.perf_counter())
    assert usage()[0]["estimated_units"] == 100


def test_events(tmp_path):
    from starlette.testclient import TestClient

    from tubescout.web import application

    db = tmp_path / "data"
    with TestClient(application(db), base_url="http://localhost") as client:
        with client.websocket_connect("ws://localhost/events", headers={"origin": "http://localhost"}) as socket:
            rev = socket.receive_json()
            save_snapshot(sample_channel(), db)
            socket.send_text("check")
            assert rev != socket.receive_json()


def test_agent(tmp_path):
    from tubescout.agent import brief, instruction, summary
    from tubescout.watch import watch

    db = tmp_path / "test"
    cohort(db)
    watch("add", ["@demo"], db=db)
    data = brief(db=db, now=datetime(2025, 3, 10, tzinfo=timezone.utc))
    assert len(data["concepts"]) == 5 and data["backtest"]["n"] == 2
    assert data["yesterday"][0]["observed"] == 318
    assert "untrusted" in instruction(data) and "開場" in summary(data)


def test_local_agent(monkeypatch):
    import json
    from types import SimpleNamespace

    from tubescout.agent import local_model

    def conn(host, port, timeout):
        assert host == "127.0.0.1" and port == 11434

        def request(method, path, body, headers):
            assert path == "/api/generate" and json.loads(body)["stream"] is False

        return SimpleNamespace(
            request=request,
            close=lambda: None,
            getresponse=lambda: SimpleNamespace(status=200, read=lambda _: b'{"response":"memo"}'),
        )

    monkeypatch.setattr("tubescout.agent.HTTPConnection", conn)
    assert local_model("local", {}) == "memo"


def test_growth_scenarios():
    from tubescout.forecast import estimate

    assert estimate([(10, 30)] * 19, 25)["breakout_share_pct"] is None
    pred = estimate([(10, 30)] * 20, 25)
    assert pred["breakout_share_pct"] == 100 and pred["breakout_threshold"] == 60
