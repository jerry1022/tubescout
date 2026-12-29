"""Archive first, then expire old snapshots, retaining the most recent per channel."""

import gzip
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from tubescout.storage import connect, resolve_db_path


def maintain(days=180, archive=None, apply=False, db=None):
    path = resolve_db_path(db)
    if not path.is_file() or not 1 <= days <= 36500 or (apply and not archive):
        raise ValueError("Existing DB and positive retention required. Applying also requires a new archive path.")
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with closing(connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """CREATE TEMP TABLE expired AS SELECT id FROM (
            SELECT id,captured_at,row_number() OVER(PARTITION BY channel_id ORDER BY captured_at DESC,id DESC) seq
            FROM channel_snapshots) WHERE seq>1 AND captured_at<?""",
            (cutoff,),
        )
        count = conn.execute("SELECT count(*) FROM expired").fetchone()[0]
        if archive:
            with TemporaryDirectory() as folder:
                copy = Path(folder) / "backup.db"
                with closing(sqlite3.connect(path)) as reader, closing(sqlite3.connect(copy)) as backup:
                    reader.backup(backup)
                    if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("Corrupt backup")
                with open(archive, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as out:
                    with copy.open("rb") as src, gzip.GzipFile(fileobj=out, mode="wb") as compressed:
                        shutil.copyfileobj(src, compressed)
                    out.flush()
                    os.fsync(out.fileno())
                with gzip.open(archive, "rb") as check, copy.open("rb") as src:
                    while block := src.read(1048576):
                        if check.read(len(block)) != block:
                            raise ValueError("Archive mismatch")
                    if check.read(1):
                        raise ValueError("Unexpected trailing data")
        if apply:
            conn.execute("DELETE FROM video_snapshots WHERE snapshot_id IN (SELECT id FROM expired)")
            conn.execute("DELETE FROM channel_snapshots WHERE id IN (SELECT id FROM expired)")
            conn.execute("PRAGMA optimize")
        return dict(eligible=count, deleted=count if apply else 0, cutoff=cutoff)
