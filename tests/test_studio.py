import json
import sqlite3

import pytest
from typer.testing import CliRunner

from tests.helpers import sample_channel
from tubescout.cli import app
from tubescout.engine import EngineError
from tubescout.studio import analyze, render, studio
from tubescout.watch import watch


def test_patterns_and_gaps():
    own = sample_channel()
    rival = sample_channel(2)
    own.shorts[0].title = "剪輯 ３ 招？"
    own.shorts[1].title = "剪輯技巧"
    own.shorts[0].upload_date = "2026-12-17"
    rival.shorts[0].title = "剪輯 航拍 教程"
    report = analyze(own, [own, rival, rival])
    assert report["rivals"] == ["@rival"]
    short = report["shorts"]
    assert short["keywords"][0]["label"] == "剪輯"
    assert short["features"][0]["median"] == 3400
    assert short["features"][1]["other_median"] == 900
    assert short["best_day"] == 4
    assert {g["term"] for g in short["gaps"]} == {"航拍", "教程"}
    assert short["gaps"][0]["example"]["multiple"] == 3.4
    assert "星期四" in render(report)
    rival.shorts[1].view_count = None
    own.shorts[1].upload_date = "bad"
    own.shorts[2].view_count = None
    result = analyze(own, [rival])["shorts"]
    assert result["gaps"] == []
    assert result["best_day"] is None
    assert result["samples"] == 2


def test_studio_cli(fake_engine):
    data = studio(["@demo", "@demo", "@rival"])
    result = CliRunner().invoke(app, ["studio", "@demo", "@rival", "--json"])
    assert json.loads(result.stdout) == data
    with pytest.raises(ValueError):
        studio(["@demo"] * 7)


def test_watchlist(fake_engine, tmp_path):
    db = str(tmp_path / "watch.db")
    assert watch("add", ["@demo", "@DEMO", "@rival"], db=db)["targets"] == ["@demo", "@rival"]
    with pytest.raises(ValueError):
        watch("add", ["@aaa", "@bbb", "@ccc", "@ddd", "@eee"], db=db)
    assert len(watch("list", db=db)["targets"]) == 2
    first = watch("run", db=db)
    assert first["studio"]["channel"] == "@demo"
    assert len(first["updates"]) == 2
    assert watch("run", db=db)["updates"][0]["subscriber_delta"] == 0
    assert watch("remove", ["@demo"], db=db)["targets"] == ["@rival"]
    with sqlite3.connect(db) as conn:
        assert conn.execute("select count(*) from channel_snapshots").fetchone()[0] == 4


def test_watch_failure(fake_engine, monkeypatch, tmp_path):
    original = fake_engine.fetch_channel

    def fetch(target, limit):
        if target == "@demo":
            raise EngineError("offline")
        return original(target, limit)

    monkeypatch.setattr(fake_engine, "fetch_channel", fetch)
    runner = CliRunner()
    options = ["--db", str(tmp_path / "watch.db"), "--json"]
    assert runner.invoke(app, ["watch", "add", "@demo", "@rival", *options]).exit_code == 0
    result = runner.invoke(app, ["watch", "run", *options])
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert "studio" not in data
    assert data["errors"] == {"@demo": "offline"}
    assert data["updates"][0]["target"] == "@rival"


def test_offline_board(tmp_path, monkeypatch):
    from tubescout.storage import save_snapshot
    from tubescout.studio import render_html

    db = tmp_path / "studio.db"
    own = sample_channel()
    rival = sample_channel(2)
    rival.shorts[0].title = "夜景 攝影 </script><b>"
    save_snapshot(own, db)
    save_snapshot(rival, db)
    own.shorts[0].title = "剪輯 7 招？"
    save_snapshot(own, db)
    before = db.read_bytes()
    monkeypatch.setattr("tubescout.studio.compare_channels", lambda *_: pytest.fail("network"))
    data = studio(["@DEMO", rival.channel_id], offline=True, db=str(db))
    assert data["shorts"]["features"][0]["count"] == 1
    assert len(data["snapshots"]) == 2
    assert "</script><b>" not in render_html(data)
    assert studio(["@demo"], 1, offline=True, db=str(db))["shorts"]["samples"] == 1
    result = CliRunner().invoke(app, ["studio", "@demo", "@rival", "--offline", "--html", "--db", str(db)])
    assert result.exit_code == 0 and "選題工作室" in result.stdout
    assert db.read_bytes() == before


def test_offline_missing_snapshot(tmp_path):
    from tubescout.storage import save_snapshot

    db = tmp_path / "missing.db"
    with pytest.raises(ValueError, match="database"):
        studio(["@demo"], offline=True, db=str(db))
    assert not db.exists()
    save_snapshot(sample_channel(), db)
    with pytest.raises(ValueError, match="@rival"):
        studio(["@demo", "@rival"], offline=True, db=str(db))
    assert CliRunner().invoke(app, ["studio", "@demo", "--html", "--json"]).exit_code == 1
