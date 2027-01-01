"""Point-in-time launch forecasts using prior completed cohorts only."""

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from statistics import median

from tubescout.discovery import instant
from tubescout.storage import resolve_db_path
from tubescout.studio import channel_key
from tubescout.topics import topics


def history(targets, db=None):
    keys = list(dict.fromkeys(map(channel_key, targets)))
    if not 1 <= len(keys) <= 12:
        raise ValueError("Choose 1–12 saved channels")
    path = resolve_db_path(db)
    if not path.exists():
        raise ValueError("Save snapshots first")
    result = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        con.execute("BEGIN")
        for key in keys:
            row = con.execute(
                """SELECT channel_id FROM channel_snapshots WHERE
                (channel_handle=? COLLATE NOCASE OR channel_id=?) ORDER BY captured_at DESC,id DESC LIMIT 1""",
                (key, key),
            ).fetchone()
            if not row:
                raise ValueError(f"No snapshots for {key}")
            if row[0] in result:
                continue
            frames = {}
            for at, payload in con.execute(
                """SELECT captured_at,payload_json FROM channel_snapshots
                WHERE channel_id=? ORDER BY captured_at DESC,id DESC LIMIT 1500""",
                (row[0],),
            ):
                t = instant(at)
                if t is None or t in frames:
                    continue
                data = json.loads(payload)
                frames[t] = {v["video_id"]: v for v in data["shorts"] + data["long_form"]}
            result[row[0]] = (key, dict(sorted(frames.items())))
    return dict(result.values())


def series(frames):
    items = defaultdict(list)
    for t, frame in frames.items():
        for vid, v in frame.items():
            items[vid].append((t, v))
    return items


def estimate(prior, early):
    if len(prior) < 5 or not early:
        return None
    ratios = sorted(b / a for a, b in prior)
    threshold = 2 * median(b for _, b in prior)
    # Empirical order statistics, not a model confidence interval.
    return dict(
        n=len(prior),
        breakout_threshold=threshold,
        breakout_share_pct=round(100 * sum(early * r >= threshold for r in ratios) / len(prior), 1)
        if len(prior) >= 20 and threshold > 0
        else None,
        score=round(100 * sum(a < early for a, _ in prior) / len(prior)),
        low=round(early * ratios[len(ratios) // 10]),
        expected=round(early * median(ratios)),
        high=round(early * ratios[-1 - len(ratios) // 10]),
        confidence="limited" if len(prior) < 20 else "empirical",
    )


def forecast(targets, db=None, *, samples=None):
    rows = []
    revivals = []
    missing = 0
    for key, frames in (samples or history(targets, db)).items():
        for vid, points in series(frames).items():
            known = [(t, v["view_count"]) for t, v in points if v.get("view_count") is not None]
            rates = [
                (b - a) * 3600 / (u - t) for (t, a), (u, b) in zip(known, known[1:], strict=False) if u - t >= 3600
            ]
            if len(rates) >= 3 and rates[-1] >= max(10, 2 * rates[-2]) and rates[-2] <= rates[-3] * 0.5:
                revivals.append(dict(channel=key, video=vid, hourly=round(rates[-1], 2), at=known[-1][0]))
            pub = next((instant(v.get("published_at")) for _, v in points if instant(v.get("published_at"))), None)
            if not pub:
                missing += 1
                continue

            def nearest(h, tol, pub=pub, known=known):
                return min(
                    ((t, n) for t, n in known if abs(t - pub - h * 3600) <= tol * 3600),
                    key=lambda p: abs(p[0] - pub - h * 3600),
                    default=(None, None),
                )

            at, early = nearest(24, 2)
            end, actual = nearest(168, 6)
            if not early:
                missing += 1
                continue
            rows.append(
                dict(
                    channel=key,
                    kind=points[0][1]["content_type"],
                    video=vid,
                    at=at,
                    views24=early,
                    end=end,
                    actual=actual,
                    due=pub + 168 * 3600,
                )
            )
    errors = []
    covered = []
    for row in rows:
        prior = [
            (r["views24"], r["actual"])
            for r in rows
            if r["channel"] == row["channel"] and r["kind"] == row["kind"] and r["end"] and r["end"] < row["at"]
        ]
        pred = row["prediction"] = estimate(prior, row["views24"])
        if pred and row["end"]:
            errors.append(abs(pred["expected"] - row["actual"]))
            covered.append(pred["low"] <= row["actual"] <= pred["high"])
    heat = topics(targets, db)["heatmap"]
    supply = [
        dict(
            topic=r["topic"],
            recent=sum(r["counts"][-2:]),
            previous=sum(r["counts"][-4:-2]),
            active_channels=len(set(sum(r["channels"][-2:], []))),
        )
        for r in heat
    ]
    return dict(
        launches=rows,
        insufficient=missing,
        revivals=revivals,
        saturation=sorted(supply, key=lambda x: (-x["active_channels"], -x["recent"])),
        backtest=dict(
            n=len(errors),
            mae=round(sum(errors) / len(errors), 1) if errors else None,
            coverage=round(sum(covered) / len(covered), 3) if covered else None,
        ),
    )
