"""Public schedules, transitions and replay growth."""

from contextlib import closing
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from tubescout.monitor import deliver
from tubescout.service import channel_live
from tubescout.storage import connect, resolve_db_path


def stamp(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def calendar(items):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TubeScout//Schedule//EN"]
    for uid, title, ts, duration in items:
        clean = (
            title.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\r", " ").replace("\n", " ")
        )
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@tubescout",
            f"DTSTAMP:{stamp(datetime.now(timezone.utc).timestamp())}",
            f"DTSTART:{stamp(ts)}",
            f"DTEND:{stamp(ts + duration)}",
            f"SUMMARY:{clean}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    out = []
    for line in lines:
        part = ""
        for char in line:
            if len((part + char).encode()) > 74:
                out.append(part)
                part = " "
            part += char
        out.append(part)
    return "\r\n".join(out) + "\r\n"


def broadcast(targets, db=None, tz="UTC", ics=None, notify=None):
    result = {}
    events = {}
    alerts = []
    now = int(datetime.now(timezone.utc).timestamp())
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS broadcasts(id INTEGER PRIMARY KEY,video TEXT,at INTEGER,
            status TEXT, views INTEGER)""")
        con.execute("CREATE INDEX IF NOT EXISTS broadcasts_video ON broadcasts(video,id)")
        for key in dict.fromkeys(targets):
            try:
                data = channel_live(key, tz=tz)
            except RuntimeError:
                result[key] = {"error": "unavailable"}
                continue
            result[key] = data.to_dict()
            growth = result[key]["replays"] = {}
            for s in data.streams:
                vid = s.video_id
                prior = con.execute(
                    "SELECT status,views,at FROM broadcasts WHERE video=? ORDER BY id DESC LIMIT 1", (vid,)
                ).fetchone()
                if s.status == "live_now" and (not prior or prior[0] != "live_now"):
                    alerts.append(f"{key} · {s.title[:140]} https://youtu.be/{vid}")
                if (
                    s.status == "past_live"
                    and prior
                    and prior[0] == "past_live"
                    and None not in (s.view_count, prior[1])
                ):
                    growth[vid] = dict(delta=s.view_count - prior[1], seconds=now - prior[2])
                con.execute(
                    "INSERT INTO broadcasts(video,at,status,views) VALUES(?,?,?,?)", (vid, now, s.status, s.view_count)
                )
                if s.status in ("upcoming", "live_now") and s.release_timestamp:
                    events[vid] = (vid, key + " " + s.title, s.release_timestamp, s.duration_seconds or 3600, key)
    overlaps = [
        (a[0], b[0])
        for a, b in combinations(events.values(), 2)
        if a[4] != b[4] and max(a[2], b[2]) < min(a[2] + a[3], b[2] + b[3])
    ]
    if ics:
        with Path(ics).open("xb") as f:
            f.write(calendar(e[:4] for e in events.values()).encode())
    if notify and alerts:
        deliver(notify, "\n".join(alerts)[:1800])
    return dict(channels=result, possible_overlap=overlaps, started=alerts)
