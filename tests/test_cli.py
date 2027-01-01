from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from tubescout.cli import app

runner = CliRunner()


def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in (
        "channel",
        "outlier",
        "search",
        "compare",
        "snapshot",
        "report",
        "mcp",
        "resolve",
        "video",
        "transcript",
        "comments",
        "suggest",
        "hashtag",
        "playlist",
        "live",
    ):
        assert command in result.stdout


def test_cli_channel_json(fake_engine) -> None:
    result = runner.invoke(app, ["channel", "@demo", "--json"])
    assert result.exit_code == 0, result.stdout + result.stderr
    assert '"handle": "@demo"' in result.stdout
    assert '"median_views"' in result.stdout
    assert "Breakout Short" in result.stdout


def test_cli_outlier_and_search(fake_engine) -> None:
    outlier = runner.invoke(app, ["outlier", "@demo", "--json"])
    assert outlier.exit_code == 0, outlier.stdout + outlier.stderr
    assert "3.4" in outlier.stdout

    search = runner.invoke(app, ["search", "AI Shorts", "--shorts", "--sort", "views", "--json"])
    assert search.exit_code == 0, search.stdout + search.stderr
    assert "AI Shorts TW" in search.stdout
    assert "Long interview" not in search.stdout


def test_cli_compare_snapshot_report(fake_engine, tmp_path: Path) -> None:
    compare = runner.invoke(app, ["compare", "@demo", "@rival", "--markdown"])
    assert compare.exit_code == 0, compare.stdout + compare.stderr
    assert "Channel comparison" in compare.stdout

    db_path = tmp_path / "tubescout.db"
    first = runner.invoke(app, ["snapshot", "@demo", "--db", str(db_path), "--json"])
    assert first.exit_code == 0, first.stdout + first.stderr
    second = runner.invoke(app, ["snapshot", "@demo", "--db", str(db_path)])
    assert second.exit_code == 0, second.stdout + second.stderr
    assert "Previous snapshot" in second.stdout

    report = runner.invoke(app, ["report", "@demo", "--db", str(db_path), "--lang", "zh-TW"])
    assert report.exit_code == 0, report.stdout + report.stderr
    assert "每週頻道回顧" in report.stdout
    assert "與上次快照的成長" in report.stdout


def test_cli_rejects_ssrf(fake_engine) -> None:
    result = runner.invoke(app, ["channel", "file:///etc/passwd"])
    assert result.exit_code != 0
    combined = result.stdout + result.stderr
    assert "https://" in combined or "Target must be" in combined or "YouTube" in combined
