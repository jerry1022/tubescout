"""Durable, single-process dashboard jobs."""

import sqlite3
from contextlib import closing
from time import time

from tubescout.storage import connect, resolve_db_path, save_snapshot
from tubescout.watch import refresh, watch


def jobs(db, enqueue=False, recover=False):
    targets = watch("list", db=db)["targets"] if enqueue else []
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,target TEXT,
            state TEXT, attempts INTEGER, ready REAL, error TEXT)""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_queue ON jobs(state,ready)")
        if recover:
            con.execute("UPDATE jobs SET state='pending' WHERE state='running'")
        for key in targets:
            con.execute(
                """INSERT INTO jobs(target,state,attempts,ready)
              SELECT ?,'pending',0,0 WHERE NOT EXISTS(SELECT 1 FROM jobs
              WHERE target=? AND state IN ('pending','running'))""",
                (key, key),
            )
        return [dict(row) for row in con.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 50")]


def step(db):
    with closing(connect(resolve_db_path(db))) as con:
        with con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT * FROM jobs WHERE state='pending' AND ready<=? ORDER BY id LIMIT 1", (time(),)
            ).fetchone()
            if not row:
                return False
            con.execute("UPDATE jobs SET state='running',attempts=attempts+1 WHERE id=?", (row["id"],))
        error = None
        try:
            state = "cancelled"
            if row["target"] in watch("list", db=db)["targets"]:
                save_snapshot(refresh(row["target"], 12), db)
                state = "done"
        except Exception as exc:
            error = type(exc).__name__
            state = "pending" if row["attempts"] < 2 else "failed"
        with con:
            con.execute(
                "UPDATE jobs SET state=?,ready=?,error=? WHERE id=?",
                (state, time() + min(300, 5 * 2 ** row["attempts"]), error, row["id"]),
            )
        return True


def worker(db, stop, lock):
    with closing(sqlite3.connect(resolve_db_path(db))) as reader:
        while not stop.wait(0.5):
            try:
                if reader.execute(
                    "SELECT 1 FROM jobs WHERE state='pending' AND ready<=? LIMIT 1", (time(),)
                ).fetchone():
                    with lock:
                        step(db)
            except sqlite3.OperationalError:
                stop.wait(2)
