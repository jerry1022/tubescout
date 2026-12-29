"""A persistent, manually refreshed channel watchlist."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from time import sleep
from typing import Any

from tubescout.engine import EngineError
from tubescout.service import channel_stats
from tubescout.storage import connect, resolve_db_path, save_snapshot
from tubescout.studio import analyze, channel_key, render, saved_channels


def refresh(target, limit):
    for attempt in range(3):
        try:
            return channel_stats(channel_key(target), limit)
        except EngineError as exc:
            if attempt == 2 or not any(w in str(exc).lower() for w in ("429", "503", "timed out", "timeout")):
                raise
            sleep(2**attempt)


def watch(
    action: str, targets: list[str] | None = None, limit: int = 12, db: str | None = None, ttl: int = 0
) -> dict[str, Any]:
    if ttl < 0:
        raise ValueError("TTL must be non-negative.")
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
    requested = False
    for target in saved:
        cached = None
        if ttl:
            try:
                items, times = saved_channels([target], limit, db)
                age = datetime.now(timezone.utc) - datetime.fromisoformat(times[target])
                if 0 <= age.total_seconds() < ttl:
                    cached = items[0]
            except ValueError:
                pass
        try:
            if not cached and requested:
                sleep(0.3)
            requested = requested or not cached
            channel = cached or refresh(target, limit)
        except (EngineError, ValueError) as exc:
            errors[target] = str(exc)
            continue
        identity = channel.channel_id or channel.handle or channel.url
        if identity in channels:
            continue
        channels[identity] = channel
        if cached:
            updates.append(
                dict(
                    target=target,
                    at=times[target],
                    subscribers=channel.subscriber_count,
                    subscriber_delta=None,
                    previous=None,
                    cached=True,
                )
            )
            continue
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
        if row.get("cached"):
            change = "快取"
        lines.append(f"- {row['target']} · {row['at']} · 訂閱變化 {change}")
    for key, reason in data.get("errors", {}).items():
        lines.append(f"- {key} · 更新失敗：{reason}")
    if "studio" in data:
        lines.append(render(data["studio"]))
    return "\n".join(lines)
