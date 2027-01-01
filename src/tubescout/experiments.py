"""User-recorded Studio experiments and age-matched observational comparisons."""

from contextlib import closing
from datetime import datetime, timezone
from math import sqrt
from statistics import median

from tubescout.forecast import forecast
from tubescout.storage import connect, resolve_db_path
from tubescout.studio import channel_key
from tubescout.validate import validate_video_target


def interval(n, k):
    p = k / n
    z = 1.96
    center = p + z * z / (2 * n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((center - half) / (1 + z * z / n), (center + half) / (1 + z * z / n))


def contrast(a, ac, b, bc):
    if not (a > 0 and b > 0 and 0 <= ac <= a and 0 <= bc <= b):
        raise ValueError("Check clicks and impressions")
    low, high = interval(a, ac)
    lo, hi = interval(b, bc)
    delta = bc / b - ac / a
    bounds = [
        delta - sqrt((bc / b - lo) ** 2 + (high - ac / a) ** 2),
        delta + sqrt((hi - bc / b) ** 2 + (ac / a - low) ** 2),
    ]
    outcome = "inconclusive"
    if min(ac, bc, a - ac, b - bc) < 10:
        outcome = "insufficient"
    elif bounds[0] > 0:
        outcome = "B"
    elif bounds[1] < 0:
        outcome = "A"
    return dict(delta_pp=round(100 * delta, 3), interval95_pp=[round(100 * x, 3) for x in bounds], outcome=outcome)


def experiments(target, video=None, kind="title", control="", variant="", idea="", counts=None, db=None):
    key = channel_key(target)
    if video:
        video = validate_video_target(video).video_id
        if kind not in ("title", "thumbnail") or not control or not variant or variant == control:
            raise ValueError("Supply distinct control and variant labels with title or thumbnail")
        if counts is not None:
            contrast(*counts)
    elif any((counts, control, variant, idea)):
        raise ValueError("Choose a video to record")
    launches = forecast([key], db)["launches"]
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS experiments(id INTEGER PRIMARY KEY,channel TEXT,video TEXT,
        kind TEXT,control TEXT,variant TEXT,idea TEXT,a INTEGER,ac INTEGER,b INTEGER,bc INTEGER,recorded TEXT)""")
        if video:
            con.execute(
                """INSERT INTO experiments(channel,video,kind,control,variant,idea,a,ac,b,bc,recorded)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    key,
                    video,
                    kind,
                    control,
                    variant,
                    idea,
                    *(counts or [None] * 4),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
        records = [dict(r) for r in con.execute("SELECT * FROM experiments WHERE channel=? ORDER BY id DESC", (key,))]
    winners = []
    for r in records:
        if r["a"] is not None:
            r.update(contrast(r["a"], r["ac"], r["b"], r["bc"]))
            if r["outcome"] in ("A", "B"):
                winners.append(
                    dict(
                        test=r["id"],
                        kind=r["kind"],
                        video=r["video"],
                        idea=r["idea"],
                        winner=r["variant"] if r["outcome"] == "B" else r["control"],
                        lift_pp=abs(r["delta_pp"]),
                    )
                )
        matched = next((p for p in launches if p["video"] == r["video"]), None)
        if matched:
            prior = [v["views24"] for v in launches if v["kind"] == matched["kind"] and v["at"] < matched["at"]]
            r["historical"] = dict(
                n=len(prior), views24=matched["views24"], median24=median(prior) if len(prior) >= 5 else None
            )
    rules = []
    for kind in ("title", "thumbnail"):
        for label in sorted({w["winner"] for w in winners if w["kind"] == kind}):
            trials = [r for r in records if r["kind"] == kind and label in (r["control"], r["variant"]) and r["a"]]
            wins = [w for w in winners if w["kind"] == kind and w["winner"] == label]
            if len({w["video"] for w in wins}) >= 3 and len(wins) == len(trials):
                rules.append(
                    dict(kind=kind, label=label, tests=len(trials), median_lift_pp=median(w["lift_pp"] for w in wins))
                )
    return dict(records=records, knowledge=winners, repeat_winners=rules)
