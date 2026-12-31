"""Optional infrastructure. Remote stores receive public snapshot data only."""

import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from tubescout.maintenance import maintain
from tubescout.storage import connect, resolve_db_path, save_snapshot
from tubescout.studio import channel_key, saved_channels
from tubescout.watch import refresh, watch


def name(value):
    if not re.fullmatch("[a-zA-Z0-9_-]{1,48}", value):
        raise ValueError("Use a simple workspace or group name")
    return value


def groups(group, targets=None, db=None):
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS channel_groups(label TEXT PRIMARY KEY, members TEXT)")
        if targets:
            keys = list(dict.fromkeys(map(channel_key, targets)))
            if len(keys) > 6:
                raise ValueError("Choose up to six channels")
            con.execute("INSERT OR REPLACE INTO channel_groups VALUES (?,?)", (name(group), json.dumps(keys)))
        row = con.execute("SELECT members FROM channel_groups WHERE label=?", (name(group),)).fetchone()
        if not row:
            raise ValueError("Unknown group")
        return json.loads(row[0])


def restore(archive, destination):
    path = Path(destination)
    if any(Path(str(path) + s).exists() for s in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        copy = Path(tmp) / "restored.db"
        with gzip.open(archive, "rb") as src, copy.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        copy.chmod(0o600)
        with closing(sqlite3.connect(copy.as_uri() + "?immutable=1", uri=True)) as con:
            con.execute("PRAGMA trusted_schema=OFF")
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Invalid backup")
            con.execute("SELECT payload_json FROM channel_snapshots LIMIT 1")
            con.execute("SELECT video_id FROM video_snapshots LIMIT 1")
        os.link(copy, path)
    return str(path)


def mirror(db):
    import psycopg

    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS replica(id INTEGER PRIMARY KEY, source TEXT)")
        con.execute("INSERT OR IGNORE INTO replica VALUES (1,hex(randomblob(16)))")
        source = con.execute("SELECT source FROM replica").fetchone()[0]
        con.commit()
        with psycopg.connect(os.environ["TUBESCOUT_POSTGRES"], connect_timeout=5) as pg:
            pg.execute("""CREATE TABLE IF NOT EXISTS tubescout_snapshots(source text,id bigint,
                captured_at timestamptz,payload jsonb,PRIMARY KEY(source,id))""")
            last = pg.execute(
                "SELECT coalesce(max(id),0) FROM tubescout_snapshots WHERE source=%s", (source,)
            ).fetchone()[0]
            count = 0
            for row in con.execute(
                "SELECT id,captured_at,payload_json FROM channel_snapshots WHERE id>? ORDER BY id", (last,)
            ):
                pg.execute(
                    "INSERT INTO tubescout_snapshots VALUES(%s,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING", (source, *row)
                )
                count += 1
            return count


def sync(db=None, group=None, backup=None, postgres=False):
    targets = groups(group, db=db) if group else watch("list", db=db)["targets"]
    if not targets:
        raise ValueError("Choose a nonempty group or watchlist")
    now = datetime.now(timezone.utc)
    result = {}
    for key in targets:
        try:
            channels, times = saved_channels([key], 30, db)
            age = (now - datetime.fromisoformat(times[key])).total_seconds()
            videos = channels[0].shorts + channels[0].long_form
            recent = any(v.upload_date and v.upload_date >= (now.date()).isoformat() for v in videos)
            ttl = 900 if recent else 21600
            if 0 <= age < ttl:
                result[key] = dict(next_seconds=int(ttl - age))
                continue
        except ValueError:
            pass
        try:
            result[key] = dict(snapshot=save_snapshot(refresh(key, 12), db).snapshot_id)
        except (ValueError, RuntimeError, OSError) as exc:
            result[key] = dict(error=type(exc).__name__)
    if backup:
        folder = Path(backup)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        archive = folder / (now.strftime("%Y%m%d-%H%M%S-%f") + ".db.gz")
        maintain(archive=archive, db=db)
        result["archive"] = str(archive)
    if postgres:
        result["mirrored"] = mirror(db)
    return result


def cached_atlas(targets, db):
    from tubescout.atlas import atlas

    url = os.getenv("TUBESCOUT_REDIS")
    if not url:
        return atlas(targets, db)
    try:
        import redis

        path = resolve_db_path(db).resolve()
        with closing(sqlite3.connect(path)) as con:
            revision = con.execute("SELECT count(*),max(id) FROM channel_snapshots").fetchone()
        identity = (str(path), path.stat().st_ino, targets, revision)
        key = "tubescout:atlas:" + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        cache = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
        value = cache.get(key)
        if value:
            return json.loads(value)
    except Exception:
        return atlas(targets, db)
    data = atlas(targets, db)
    try:
        cache.setex(key, 120, json.dumps(data))
    except Exception:
        return data
    return data


def metric(kind, operation, start, error=None):
    path = os.getenv("TUBESCOUT_METRICS")
    if not path:
        return
    try:
        with closing(connect(Path(path))) as con, con:
            con.execute("""CREATE TABLE IF NOT EXISTS usage(day TEXT,kind TEXT,operation TEXT,error TEXT,
                calls INTEGER,ms REAL,PRIMARY KEY(day,kind,operation,error))""")
            con.execute(
                """INSERT INTO usage VALUES(?,?,?,?,1,?) ON CONFLICT(day,kind,operation,error)
                DO UPDATE SET calls=calls+1,ms=ms+excluded.ms""",
                (
                    datetime.now(timezone.utc).date().isoformat(),
                    kind,
                    operation,
                    error or "",
                    1000 * (time.perf_counter() - start),
                ),
            )
    except (sqlite3.Error, OSError):
        return


def usage():
    path = os.getenv("TUBESCOUT_METRICS")
    if not path or not Path(path).is_file():
        return []
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='usage'").fetchone():
            return []
        return [
            dict(r)
            for r in con.execute("""SELECT day,kind,operation,error,calls,round(ms/calls,1) mean_ms,
            CASE WHEN kind='youtube' THEN calls*CASE WHEN operation='search' THEN 100 ELSE 1 END END estimated_units
            FROM usage ORDER BY day DESC LIMIT 500""")
        ]
