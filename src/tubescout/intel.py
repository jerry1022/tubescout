"""Weekly observed edits, public availability checks and disclosed partnerships."""

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone

from tubescout.discovery import instant
from tubescout.forecast import history, series
from tubescout.service import get_engine, video_details
from tubescout.storage import resolve_db_path
from tubescout.strategy import strategy
from tubescout.studio import terms


def pace(points):
    if len(points) < 2:
        return None
    (t, a), (u, b) = points
    return round((b - a) * 3600 / (u - t), 2) if u > t else None


def check_missing(ids):
    if not ids:
        return {}
    try:
        response = get_engine()._api_get("videos", {"part": "status", "id": ",".join(ids)})
        states = {v["id"]: v["status"].get("privacyStatus", "unknown") for v in response["items"]}
        return {v: states.get(v, "unavailable_or_private") for v in ids}
    except (KeyError, RuntimeError, OSError):
        return dict.fromkeys(ids, "check_failed")


def weekly(targets, db=None, online=False, *, samples=None, plan=None):
    samples = samples or history(targets, db)
    end = max((max(f) for f in samples.values() if f), default=0)
    start = end - 7 * 86400
    edits = []
    missing = {}
    changes = {}
    brands = defaultdict(list)
    groups = defaultdict(list)
    thumbnails = defaultdict(list)
    issues = []
    with closing(sqlite3.connect(resolve_db_path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='thumbnails'").fetchone():
            for vid, at, meta in conn.execute("SELECT video,at,features FROM thumbnails ORDER BY id"):
                thumbnails[vid].append((instant(at), json.loads(meta)["fingerprint"]))
    for key, frames in samples.items():
        if not frames:
            continue
        latest = frames[max(frames)]
        observed = series(frames)
        changes[key] = dict(videos=len(latest), last=max(frames), observed_delta=0, matched=0)
        for vid, points in observed.items():
            if vid not in latest and points[-1][0] >= start:
                missing[vid] = "outside_sample"
            counts = [(t, v["view_count"]) for t, v in points if v.get("view_count") is not None]
            window = [(t, n) for t, n in counts if t >= start]
            if len(window) > 1 and vid in latest:
                changes[key]["observed_delta"] += window[-1][1] - window[0][1]
                changes[key]["matched"] += 1
            for kind, versions in (("title", [(t, v["title"]) for t, v in points]), ("thumbnail", thumbnails[vid])):
                for (_, a), (at, b) in zip(versions, versions[1:], strict=False):
                    if a != b and at and start <= at <= end:
                        edits.append(
                            dict(
                                channel=key,
                                video=vid,
                                kind=kind,
                                at=at,
                                old=a,
                                new=b,
                                before_hourly=pace([p for p in counts if p[0] < at][-2:]),
                                after_hourly=pace([p for p in counts if p[0] >= at][:2]),
                            )
                        )
            v = points[-1][1]
            pub = instant(v.get("published_at"))
            if pub and start <= pub <= end:
                for word in terms(v["title"]):
                    groups[word].append((pub, key, vid))
        if online:
            for vid in list(latest)[:5]:
                try:
                    desc = video_details(vid).description or ""
                except RuntimeError:
                    issues.append(vid)
                    continue
                for label in re.findall(
                    r"(?:sponsored by|in partnership with|合作品牌|贊助商|合作頻道)\s*[:：]?\s*(@?[\w.-]+)", desc, re.I
                ):
                    brands[label.casefold()].append(dict(channel=key, video=vid))
    if online:
        missing.update(check_missing(list(missing)[:50]))
    sync = []
    for word, group in sorted(groups.items()):
        group.sort()
        for t, _, _ in group:
            hits = {key: vid for at, key, vid in group if t <= at <= t + 86400}
            if len(hits) > 1:
                sync.append(dict(topic=word, examples=hits))
                break
    return dict(
        week_ending=datetime.fromtimestamp(end, timezone.utc).isoformat(),
        channels=changes,
        edits=edits,
        availability=missing,
        disclosures=brands,
        unreadable=issues,
        simultaneous=sync,
        strategy=(plan or strategy(targets, db=db, samples=samples))["channels"],
    )
