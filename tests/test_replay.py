import json
import sqlite3

import pytest
from typer.testing import CliRunner

from tests.helpers import sample_channel
from tubescout.cli import app
from tubescout.momentum import render_replay, replay
from tubescout.storage import save_snapshot


def history(db):
    channel = sample_channel()
    for date, views in [("01T00", 100), ("02T00", 150), ("02T12", 225), ("02T12", 250)]:
        channel.shorts[0].view_count = views
        channel.shorts[1].view_count = None if views == 150 else 99
        channel.long_form[0].title = "</script><b>title</b>"
        saved = save_snapshot(channel, db)
        with sqlite3.connect(db) as conn:
            conn.execute(
                "UPDATE channel_snapshots SET captured_at=? WHERE id=?",
                (f"2026-12-{date}:00:00+00:00", saved.snapshot_id),
            )


def test_rate_changes_and_missing_values(tmp_path):
    db = tmp_path / "data.db"
    history(db)
    before = db.read_bytes()
    data = replay("@demo", db)
    assert data == replay(sample_channel().channel_id, db)
    assert len(data["frames"]) == 3
    videos = data["frames"][-1]["videos"]
    assert videos["short000001"]["daily"] == 200
    assert videos["short000001"]["change"] == 150
    assert "change" not in videos["short000002"]
    assert "</script><b>" not in render_replay(data)
    assert db.read_bytes() == before


def test_cli(tmp_path):
    db = tmp_path / "demo.db"
    args = ["replay", "@demo", "--db", str(db)]
    runner = CliRunner()
    assert runner.invoke(app, args).exit_code != 0
    assert not db.exists()
    history(db)
    assert "加速榜" in runner.invoke(app, args).stdout
    assert len(json.loads(runner.invoke(app, [*args, "--json"]).stdout)["frames"]) == 3
    with pytest.raises(ValueError, match="hour"):
        replay("@demo", db, 2)
