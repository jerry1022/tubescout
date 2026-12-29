import json
import sqlite3
from datetime import datetime, timedelta

from typer.testing import CliRunner

from tests.helpers import sample_channel
from tubescout.cli import app
from tubescout.dashboard import dashboard
from tubescout.engine import YoutubeEngine
from tubescout.formatters import render_weekly_report
from tubescout.insights import growth, ideas
from tubescout.models import VideoComment
from tubescout.storage import delta_against_latest, save_snapshot


def test_report_window(tmp_path):
    db = tmp_path / "test.db"
    channel = sample_channel()
    first = save_snapshot(channel, db)
    start = datetime.fromisoformat(first.captured_at) - timedelta(days=7)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE channel_snapshots SET captured_at=?", (start.isoformat(),))
    channel.shorts[0].view_count += 700
    channel.shorts[0].like_count = None
    save_snapshot(channel, db)
    assert growth(delta_against_latest(channel, db)) == []
    report = delta_against_latest(channel, db, weekly=True)
    assert report.snapshot_id == first.snapshot_id
    assert growth(report)[0]["views_per_day"] == 100
    md = render_weekly_report(channel, lang="zh-TW", snapshot=report)
    assert "成長雷達" in md and "本次才觀測到" not in md
    assert 'data-value="100.0"' in dashboard(channel, report, "en")


def test_ideas():
    qs = [
        VideoComment(None, None, None, text, like_count=likes)
        for text, likes in [("ＡＩ 怎麼用？", 3), ("ai  怎麼用?", 2), ("Why?", 20)]
    ]
    assert ideas(qs)[0] == {"question": "ＡＩ 怎麼用？", "likes": 5, "mentions": 2}


def test_html_escaping():
    channel = sample_channel()
    channel.shorts[0].title = "<b>Example</b>"
    assert "&lt;b&gt;Example" in dashboard(channel, None, "zh-TW")


def test_cli_insights(fake_engine, tmp_path):
    runner = CliRunner()
    html = runner.invoke(app, ["report", "@demo", "--db", str(tmp_path / "test.db"), "--html"])
    assert html.stdout.startswith("<!doctype html>")
    result = runner.invoke(app, ["comments", "dQw4w9wgGcQ", "--ideas", "--json"])
    assert json.loads(result.stdout)["ideas"]


def test_batch_deduplicates(monkeypatch):
    engine = YoutubeEngine(api_key="")
    calls = []

    def extract(url, **kwargs):
        calls.append(url)
        return {"title": "Demo"}

    monkeypatch.setattr(engine, "_extract", extract)
    ids = ["dQw4w9wgGcQ", "short000001", "dQw4w9wgGcQ"]
    assert [v.video_id for v in engine.fetch_videos(ids)] == ids
    assert len(calls) == 2


def test_existing_parent_permissions(tmp_path):
    folder = tmp_path / "existing"
    folder.mkdir(mode=0o755)
    before = folder.stat().st_mode
    save_snapshot(sample_channel(), folder / "demo.db")
    assert folder.stat().st_mode == before
