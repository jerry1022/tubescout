from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from tests.helpers import sample_channel
from tubescout.storage import delta_against_latest, resolve_db_path, save_snapshot


def test_snapshot_delta_math(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "tubescout.db"
    first = sample_channel()
    result1 = save_snapshot(first, db_path=db_path)
    assert result1.previous_captured_at is None
    assert result1.video_deltas[0].views_delta is None

    second = sample_channel()
    second.subscriber_count = 12500
    second.shorts[0].view_count = 4000
    second.shorts[0].like_count = 260
    second.shorts[0].comment_count = 25
    result2 = save_snapshot(second, db_path=db_path)

    assert result2.previous_captured_at == result1.captured_at
    assert result2.subscriber_delta == 500
    breakout = next(delta for delta in result2.video_deltas if delta.video_id == "short000001")
    assert breakout.views_delta == 600
    assert breakout.likes_delta == 60
    assert breakout.comments_delta == 5


def test_live_delta_against_latest_snapshot(tmp_path: Path) -> None:
    db_path = tmp_path / "tubescout.db"
    save_snapshot(sample_channel(), db_path=db_path)
    live = sample_channel()
    live.shorts[0].view_count = 4400
    delta = delta_against_latest(live, db_path=db_path)
    assert delta is not None
    breakout = next(item for item in delta.video_deltas if item.video_id == "short000001")
    assert breakout.views_delta == 1000


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits only")
def test_db_file_permissions(tmp_path: Path) -> None:
    db_path = tmp_path / "secure" / "tubescout.db"
    save_snapshot(sample_channel(), db_path=db_path)
    mode = stat.S_IMODE(db_path.stat().st_mode)
    dir_mode = stat.S_IMODE(db_path.parent.stat().st_mode)
    assert mode == 0o600
    assert dir_mode == 0o700


def test_resolve_db_path_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    custom = tmp_path / "custom.db"
    monkeypatch.setenv("TUBESCOUT_DB", str(custom))
    assert resolve_db_path() == custom
    override = tmp_path / "override.db"
    assert resolve_db_path(override) == override
