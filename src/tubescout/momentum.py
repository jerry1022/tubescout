"""Offline channel replay from existing snapshots."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from tubescout.storage import resolve_db_path
from tubescout.validate import validate_youtube_target


def replay(target: str, db: str | Path | None = None, limit: int = 30) -> dict[str, Any]:
    """Read snapshots without creating a DB, changing permissions or contacting YouTube."""
    channel = validate_youtube_target(target)
    if not 2 <= limit <= 120:
        raise ValueError("Choose 2–120 snapshots.")
    path = resolve_db_path(db)
    if not path.is_file():
        raise ValueError("No snapshot database. Run tubescout snapshot first.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        cid = channel.channel_id
        if channel.handle:
            match = conn.execute(
                """SELECT channel_id FROM channel_snapshots WHERE channel_handle = ? COLLATE NOCASE
                ORDER BY captured_at DESC, id DESC LIMIT 1""",
                (channel.handle,),
            ).fetchone()
            cid = match[0] if match else None
        if not cid:
            raise ValueError("Use a saved channel @handle or UC ID.")
        snapshots = conn.execute(
            """SELECT id, captured_at, channel_title FROM channel_snapshots WHERE channel_id = ?
            ORDER BY captured_at DESC, id DESC LIMIT ?""",
            (cid, limit),
        ).fetchall()
        frames = []
        last = None
        for snap in snapshots:
            time = datetime.fromisoformat(snap["captured_at"])
            if last is not None and (last - time).total_seconds() < 3600:
                continue
            videos = conn.execute(
                """SELECT video_id,title,content_type,view_count,like_count,comment_count,upload_date
                   FROM video_snapshots
                WHERE snapshot_id = ?""",
                (snap["id"],),
            )
            frames.append({"at": snap["captured_at"], "videos": {r["video_id"]: dict(r) for r in videos}})
            last = time
    if len(frames) < 2:
        raise ValueError("Need two saved snapshots at least one hour apart. Try a larger --limit.")
    frames.reverse()
    for before, after in zip(frames, frames[1:], strict=False):
        span = datetime.fromisoformat(after["at"]) - datetime.fromisoformat(before["at"])
        for key, video in after["videos"].items():
            prev = before["videos"].get(key)
            if not prev or prev["view_count"] is None or video["view_count"] is None:
                continue
            rate = (video["view_count"] - prev["view_count"]) * 86400 / span.total_seconds()
            video["daily"] = round(rate, 1)
            if "daily" in prev:
                video["change"] = round(video["daily"] - prev["daily"], 1)
    return {"title": snapshots[0]["channel_title"] or cid, "channel_id": cid, "frames": frames}


def render_replay(data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    return Path(__file__).with_name("replay.html").read_text(encoding="utf-8").replace("REPLAY_DATA", payload)
