from __future__ import annotations

from tests.helpers import sample_channel
from tubescout.formatters import dumps, render_channel_markdown, render_weekly_report
from tubescout.storage import save_snapshot


def test_markdown_and_json_report_formatting(tmp_path) -> None:
    channel = sample_channel()
    markdown = render_weekly_report(channel, lang="en")
    assert "# TubeScout weekly review: Demo Channel" in markdown
    assert "Shorts" in markdown
    assert "Long-form" in markdown
    assert "3.4x" in markdown
    assert "Public metadata only" in markdown

    zh = render_weekly_report(channel, lang="zh-TW")
    assert "每週頻道回顧" in zh
    assert "Shorts 短影音" in zh
    assert "觀看次數中位數" in zh

    payload = dumps(channel.to_dict())
    assert '"median_views": 1000.0' in payload or '"median_views": 1000' in payload
    channel_md = render_channel_markdown(channel, lang="en")
    assert "Breakout Short" in channel_md

    db_path = tmp_path / "tubescout.db"
    save_snapshot(channel, db_path=db_path)
    live = sample_channel()
    live.shorts[0].view_count = 5000
    from tubescout.storage import delta_against_latest

    snapshot = delta_against_latest(live, db_path=db_path)
    report = render_weekly_report(live, lang="en", snapshot=snapshot)
    assert "Delta since last snapshot" in report
    assert "1,600" in report
