"""Compare actual observations without interpolating missing launch data."""

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from statistics import median

from tubescout.storage import resolve_db_path
from tubescout.studio import channel_key, saved_channels


def instant(value):
    if value:
        try:
            t = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if t.tzinfo:
                return t.timestamp()
        except ValueError:
            pass
    return None


def sample(targets, db):
    keys = list(dict.fromkeys(map(channel_key, targets)))
    if not 1 <= len(keys) <= 12:
        raise ValueError("Select 1–12 channels")
    channels, times = saved_channels(keys, 200, db)
    return {c.channel_id or k: (k, c, times[k]) for k, c in zip(keys, channels, strict=True)}.values()


def discover(targets, videos=None, ceiling=50000, db=None, hooks=None):
    rows = {}
    if videos and not 2 <= len(set(videos)) <= 12:
        raise ValueError("Select 2–12 distinct video IDs")
    channels = sample(targets, db)
    with closing(sqlite3.connect(resolve_db_path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for key, c, last in channels:
            history = defaultdict(dict)
            published = {}
            for at, payload in conn.execute(
                """SELECT captured_at,payload_json FROM channel_snapshots
             WHERE channel_id=? AND captured_at<=? ORDER BY captured_at DESC,id DESC LIMIT 500""",
                (c.channel_id or c.handle or c.url, last),
            ):
                captured = instant(at)
                if captured is None:
                    continue
                data = json.loads(payload)
                for v in data["shorts"] + data["long_form"]:
                    vid = v["video_id"]
                    if v.get("view_count") is not None:
                        history[vid].setdefault(captured, v["view_count"])
                    when = instant(v.get("published_at"))
                    if when is not None:
                        published.setdefault(vid, when)
            for group in (c.shorts, c.long_form):
                counts = [v.view_count for v in group if v.view_count is not None]
                base = median(counts) if counts else None
                for v in group:
                    vid = v.video_id
                    points = sorted((t, n) for t, n in history[vid].items() if t is not None)
                    curve = [
                        dict(at=t, views=n, hours=round((t - published[vid]) / 3600, 4) if vid in published else None)
                        for t, n in points
                    ]
                    milestones = {
                        str(h): min(
                            (p for p in curve if p["hours"] is not None and abs(p["hours"] - h) <= min(h / 4, 2)),
                            key=lambda p: abs(p["hours"] - h),
                            default=None,
                        )
                        for h in (1, 6, 24, 72)
                    }
                    rate = None
                    if len(points) > 1:
                        (t, a), (u, b) = points[-2:]
                        rate = round((b - a) * 3600 / (u - t), 2)
                    n = v.view_count
                    s = c.subscriber_count
                    rows[vid] = dict(
                        video=vid,
                        title=v.title,
                        upload_date=v.upload_date,
                        channel=key,
                        kind=v.content_type,
                        views=n,
                        subscribers=s,
                        views_per_sub=round(n / s, 3) if n is not None and s else None,
                        outlier=round(n / base, 3) if n is not None and base else None,
                        engagement_pct=round(100 * (v.like_count + v.comment_count) / n, 3)
                        if n and v.like_count is not None and v.comment_count is not None
                        else None,
                        hourly=rate,
                        milestones=milestones,
                        curve=curve,
                        hook=(hooks or {}).get(vid),
                    )
    if videos and set(videos) - rows.keys():
        raise ValueError("Video missing from latest sample")
    hits = [
        r
        for r in rows.values()
        if r["subscribers"]
        and r["subscribers"] <= ceiling
        and (r["views_per_sub"] or 0) >= 1
        and (r["outlier"] or 0) >= 2
    ]
    hits.sort(key=lambda r: (r["views_per_sub"], r["outlier"]), reverse=True)
    return dict(breakouts=[r["video"] for r in hits], battle=[rows[i] for i in dict.fromkeys(videos or rows)])
