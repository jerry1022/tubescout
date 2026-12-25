"""A persistent, manually refreshed channel watchlist."""

from __future__ import annotations

from contextlib import closing
from typing import Any

from tubescout.engine import EngineError
from tubescout.service import channel_stats
from tubescout.storage import connect, resolve_db_path, save_snapshot
from tubescout.studio import analyze, channel_key, render


def watch(action: str, targets: list[str] | None = None, limit: int = 12, db: str | None = None) -> dict[str, Any]:
    if action not in ("add", "remove", "list", "run") or not 1 <= limit <= 30:
        raise ValueError("Use add, remove, list or run and a limit of 1–30.")
    if bool(targets) != (action in ("add", "remove")):
        raise ValueError("Only add and remove require targets.")
    keys = [channel_key(t) for t in targets or []]
    with closing(connect(resolve_db_path(db))) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS watchlist (target TEXT PRIMARY KEY)")
        if action == "add":
            conn.executemany("INSERT OR IGNORE INTO watchlist VALUES (?)", [(k,) for k in keys])
        elif action == "remove":
            conn.executemany("DELETE FROM watchlist WHERE target=?", [(k,) for k in keys])
        saved = [row[0] for row in conn.execute("SELECT target FROM watchlist ORDER BY rowid")]
        if len(saved) > 6:
            raise ValueError("The watchlist supports up to six channels.")
    result: dict[str, Any] = {"targets": saved}
    if action != "run":
        return result
    if not saved:
        raise ValueError("Use watch add before watch run.")
    channels = {}
    updates = []
    errors = {}
    for target in saved:
        try:
            channel = channel_stats(channel_key(target), limit)
        except (EngineError, ValueError) as exc:
            errors[target] = str(exc)
            continue
        identity = channel.channel_id or channel.handle or channel.url
        if identity in channels:
            continue
        channels[identity] = channel
        snapshot = save_snapshot(channel, db)
        updates.append(
            {
                "target": target,
                "at": snapshot.captured_at,
                "subscribers": channel.subscriber_count,
                "subscriber_delta": snapshot.subscriber_delta,
                "previous": snapshot.previous_captured_at,
            }
        )
    result.update(updates=updates, errors=errors)
    if saved[0] not in errors:
        owner, *rivals = channels.values()
        result["studio"] = analyze(owner, rivals)
    return result


def render_watch(data: dict[str, Any]) -> str:
    lines = ["追蹤清單（第一個為主頻道）：" + ("、".join(data["targets"]) or "空白")]
    for row in data.get("updates", []):
        delta = row["subscriber_delta"]
        change = f"{delta:+,}" if delta is not None else "—"
        lines.append(f"- {row['target']} · {row['at']} · 訂閱變化 {change}")
    for key, reason in data.get("errors", {}).items():
        lines.append(f"- {key} · 更新失敗：{reason}")
    if "studio" in data:
        lines.append(render(data["studio"]))
    return "\n".join(lines)
