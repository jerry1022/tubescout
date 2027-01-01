"""Immutable first-issued forecasts and separately resolved outcomes."""

import json
from collections import defaultdict
from contextlib import closing
from statistics import median
from time import time

from tubescout.forecast import forecast
from tubescout.storage import connect, resolve_db_path
from tubescout.studio import channel_key


def ledger(targets, db=None, now=None):
    now = time() if now is None else now
    rows = forecast(targets, db)["launches"]
    keys = {channel_key(t) for t in targets}
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS predictions(channel TEXT,video TEXT,kind TEXT,issued REAL,
            due REAL,input TEXT,models TEXT, PRIMARY KEY(channel,video))""")
        con.execute("""CREATE TABLE IF NOT EXISTS outcomes(channel TEXT,video TEXT,at REAL,actual INTEGER,
            PRIMARY KEY(channel,video))""")
        for r in rows:
            key, vid = r["channel"], r["video"]
            if r["end"] and r["due"] <= now and r["end"] <= now:
                con.execute(
                    """INSERT OR IGNORE INTO outcomes SELECT channel,video,?,? FROM predictions
                WHERE channel=? AND video=? AND issued<?""",
                    (r["end"], r["actual"], key, vid, r["end"]),
                )
        records = [
            dict(x)
            for x in con.execute("""SELECT * FROM predictions JOIN outcomes USING(channel,video)
            ORDER BY at""")
            if x["channel"] in keys
        ]
        errors = defaultdict(list)
        ratios = defaultdict(list)
        for item in records:
            models = json.loads(item["models"])
            for name, pred in models.items():
                errors[item["channel"], name].append(abs(pred - item["actual"]) / max(1, item["actual"]))
            if models["median"]:
                ratios[item["channel"], item["kind"]].append(item["actual"] / models["median"])
        for r in rows:
            if not r["prediction"] or not r["at"] <= now <= r["due"] - 142 * 3600:
                continue
            base = r["prediction"]["expected"]
            calibration = ratios[r["channel"], r["kind"]][-20:]
            factor = max(0.5, min(2, median(calibration))) if len(calibration) >= 5 else 1
            models = dict(median=base, linear=7 * r["views24"], calibrated=round(base * factor))
            con.execute(
                "INSERT OR IGNORE INTO predictions VALUES(?,?,?,?,?,?,?)",
                (r["channel"], r["video"], r["kind"], now, r["due"], json.dumps(r), json.dumps(models)),
            )
        ledger_rows = [
            dict(x)
            for x in con.execute("""SELECT * FROM predictions LEFT JOIN outcomes USING(channel,video)
            ORDER BY issued DESC""")
            if x["channel"] in keys
        ]
    board = []
    for (channel, model), values in errors.items():
        drift = len(values) >= 10 and median(values[-5:]) > max(0.25, median(values[:-5]) * 1.5)
        board.append(
            dict(
                channel=channel,
                model=model,
                n=len(values),
                median_error_pct=round(100 * median(values), 2),
                drift=drift,
            )
        )
    return dict(
        records=ledger_rows,
        ranking=sorted(board, key=lambda x: x["median_error_pct"]),
        overdue=sum(r["actual"] is None and now > r["due"] + 21600 for r in ledger_rows),
    )
