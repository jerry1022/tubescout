"""Local SQLite snapshots with parameterized queries and restrictive permissions."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tubescout.models import ChannelStats, SnapshotResult, VideoDelta, VideoMetrics

DEFAULT_DB_PATH = Path.home() / ".tubescout" / "tubescout.db"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path:
        return Path(db_path).expanduser()
    env_path = os.environ.get("TUBESCOUT_DB")
    if env_path:
        return Path(env_path).expanduser()
    return DEFAULT_DB_PATH


def ensure_db_file(path: Path) -> Path:
    path = path.expanduser()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        path.touch()
    if os.name != "nt":
        os.chmod(path, 0o600)
    return path


def connect(path: Path) -> sqlite3.Connection:
    ensure_db_file(path)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys = ON")
    _init_schema(connection)
    return connection


def _init_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS channel_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id TEXT NOT NULL,
            channel_handle TEXT,
            channel_title TEXT,
            subscriber_count INTEGER,
            captured_at TEXT NOT NULL,
            payload_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_handle_time ON channel_snapshots(channel_handle COLLATE NOCASE,captured_at);
        CREATE INDEX IF NOT EXISTS idx_channel_snapshots_channel_time
            ON channel_snapshots(channel_id, captured_at);
        CREATE TABLE IF NOT EXISTS video_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_id INTEGER NOT NULL,
            video_id TEXT NOT NULL,
            title TEXT,
            content_type TEXT NOT NULL,
            view_count INTEGER,
            like_count INTEGER,
            comment_count INTEGER,
            duration_seconds INTEGER,
            upload_date TEXT,
            url TEXT,
            FOREIGN KEY(snapshot_id) REFERENCES channel_snapshots(id)
        );
        CREATE INDEX IF NOT EXISTS idx_vid_time ON video_snapshots(video_id,snapshot_id);
        CREATE INDEX IF NOT EXISTS idx_video_snapshots_snapshot
            ON video_snapshots(snapshot_id, video_id);
        """
    )
    connection.commit()


def save_snapshot(channel: ChannelStats, db_path: str | Path | None = None) -> SnapshotResult:
    path = resolve_db_path(db_path)
    captured_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    channel_id = channel.channel_id or channel.handle or channel.url
    payload = json.dumps(channel.to_dict(), ensure_ascii=False)

    with closing(connect(path)) as connection, connection:
        previous = _latest_snapshot(connection, channel_id)
        cursor = connection.execute(
            """
            INSERT INTO channel_snapshots (
                channel_id, channel_handle, channel_title, subscriber_count, captured_at, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                channel_id,
                channel.handle,
                channel.title,
                channel.subscriber_count,
                captured_at,
                payload,
            ),
        )
        snapshot_id = int(cursor.lastrowid)
        rows = [
            (
                snapshot_id,
                video.video_id,
                video.title,
                video.content_type,
                video.view_count,
                video.like_count,
                video.comment_count,
                video.duration_seconds,
                video.upload_date,
                video.url,
            )
            for video in [*channel.shorts, *channel.long_form]
        ]
        connection.executemany(
            """
            INSERT INTO video_snapshots (
                snapshot_id, video_id, title, content_type, view_count, like_count,
                comment_count, duration_seconds, upload_date, url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        connection.commit()

        previous_videos = _videos_for_snapshot(connection, previous["id"]) if previous else {}
        previous_captured = previous["captured_at"] if previous else None
        subscriber_delta = None
        if previous and previous["subscriber_count"] is not None and channel.subscriber_count is not None:
            subscriber_delta = channel.subscriber_count - int(previous["subscriber_count"])

    deltas = _compute_deltas(channel, previous_videos)
    return SnapshotResult(
        snapshot_id=snapshot_id,
        captured_at=captured_at,
        channel=channel,
        previous_captured_at=previous_captured,
        subscriber_delta=subscriber_delta,
        video_deltas=deltas,
    )


def delta_against_latest(
    channel: ChannelStats, db_path: str | Path | None = None, *, weekly: bool = False
) -> SnapshotResult | None:
    """Compare against the latest observation or the one closest to seven days ago."""
    path = resolve_db_path(db_path)
    if not path.exists():
        return None
    channel_id = channel.channel_id or channel.handle or channel.url
    with closing(connect(path)) as connection, connection:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        if weekly:
            latest = connection.execute(
                """SELECT id, captured_at, subscriber_count FROM channel_snapshots
                   WHERE channel_id = ? AND captured_at <= ?
                   ORDER BY abs(julianday(captured_at) - julianday(?)), id DESC LIMIT 1""",
                (channel_id, now.isoformat(), (now - timedelta(days=7)).isoformat()),
            ).fetchone()
        else:
            latest = _latest_snapshot(connection, channel_id)
        if not latest:
            return None
        previous_videos = _videos_for_snapshot(connection, latest["id"])
        subscriber_delta = None
        if latest["subscriber_count"] is not None and channel.subscriber_count is not None:
            subscriber_delta = channel.subscriber_count - int(latest["subscriber_count"])
        return SnapshotResult(
            snapshot_id=int(latest["id"]),
            captured_at=now.isoformat(),
            channel=channel,
            previous_captured_at=latest["captured_at"],
            subscriber_delta=subscriber_delta,
            video_deltas=_compute_deltas(channel, previous_videos),
        )


def load_latest_snapshot(
    channel_id: str, db_path: str | Path | None = None
) -> tuple[str, ChannelStats] | None:
    path = resolve_db_path(db_path)
    if not path.exists():
        return None
    with closing(connect(path)) as connection, connection:
        row = _latest_snapshot(connection, channel_id)
        if not row:
            return None
        payload = json.loads(row["payload_json"])
        return row["captured_at"], channel_from_payload(payload)


def load_previous_snapshot(
    channel_id: str, db_path: str | Path | None = None
) -> tuple[str, ChannelStats] | None:
    path = resolve_db_path(db_path)
    if not path.exists():
        return None
    with closing(connect(path)) as connection, connection:
        rows = connection.execute(
            """
            SELECT captured_at, payload_json
            FROM channel_snapshots
            WHERE channel_id = ?
            ORDER BY captured_at DESC, id DESC
            LIMIT 2
            """,
            (channel_id,),
        ).fetchall()
        if len(rows) < 2:
            return None
        payload = json.loads(rows[1]["payload_json"])
        return rows[1]["captured_at"], channel_from_payload(payload)


def channel_from_payload(payload: dict) -> ChannelStats:
    shorts = [_video_from_payload(item) for item in payload.get("shorts") or []]
    long_form = [_video_from_payload(item) for item in payload.get("long_form") or []]
    channel = ChannelStats(
        channel_id=payload.get("channel_id"),
        title=payload.get("title") or "",
        handle=payload.get("handle"),
        url=payload.get("url") or "",
        subscriber_count=payload.get("subscriber_count"),
        description=payload.get("description"),
        shorts=shorts,
        long_form=long_form,
    )
    from tubescout.analytics import enrich_channel_stats

    return enrich_channel_stats(channel)


def _video_from_payload(item: dict) -> VideoMetrics:
    return VideoMetrics(
        video_id=item["video_id"],
        title=item.get("title") or item["video_id"],
        url=item.get("url") or "",
        content_type=item.get("content_type") or "long",
        view_count=item.get("view_count"),
        like_count=item.get("like_count"),
        comment_count=item.get("comment_count"),
        duration_seconds=item.get("duration_seconds"),
        published_at=item.get("published_at"),
        upload_date=item.get("upload_date"),
        channel_id=item.get("channel_id"),
        channel_title=item.get("channel_title"),
        outlier_score=item.get("outlier_score"),
    )


def _latest_snapshot(connection: sqlite3.Connection, channel_id: str) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT id, channel_id, subscriber_count, captured_at, payload_json
        FROM channel_snapshots
        WHERE channel_id = ?
        ORDER BY captured_at DESC, id DESC
        LIMIT 1
        """,
        (channel_id,),
    ).fetchone()


def _videos_for_snapshot(
    connection: sqlite3.Connection, snapshot_id: int
) -> dict[str, sqlite3.Row]:
    rows = connection.execute(
        """
        SELECT video_id, title, content_type, view_count, like_count, comment_count
        FROM video_snapshots
        WHERE snapshot_id = ?
        """,
        (snapshot_id,),
    ).fetchall()
    return {row["video_id"]: row for row in rows}


def _compute_deltas(
    channel: ChannelStats, previous_videos: dict[str, sqlite3.Row]
) -> list[VideoDelta]:
    deltas: list[VideoDelta] = []
    for video in [*channel.shorts, *channel.long_form]:
        previous = previous_videos.get(video.video_id)
        if previous is None:
            deltas.append(
                VideoDelta(
                    video_id=video.video_id,
                    title=video.title,
                    content_type=video.content_type,
                    views_delta=None,
                    likes_delta=None,
                    comments_delta=None,
                    previous_views=None,
                    first_seen=True,
                    current_views=video.view_count,
                )
            )
            continue
        deltas.append(
            VideoDelta(
                video_id=video.video_id,
                title=video.title,
                content_type=video.content_type,
                views_delta=_delta(video.view_count, previous["view_count"]),
                likes_delta=_delta(video.like_count, previous["like_count"]),
                comments_delta=_delta(video.comment_count, previous["comment_count"]),
                previous_views=previous["view_count"],
                current_views=video.view_count,
            )
        )
    return deltas


def _delta(current: int | None, previous: int | None) -> int | None:
    if current is None or previous is None:
        return None
    return int(current) - int(previous)
