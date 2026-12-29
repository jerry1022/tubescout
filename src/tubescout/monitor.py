"""Explicitly enabled, local polling and notification delivery."""

import json
import os
import re
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPSConnection

from tubescout.radar import radar
from tubescout.storage import connect, resolve_db_path
from tubescout.watch import watch


def deliver(kind, message):
    if kind == "telegram":
        token = os.environ.get("TUBESCOUT_TELEGRAM_TOKEN", "")
        chat = os.environ.get("TUBESCOUT_TELEGRAM_CHAT", "")
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not chat:
            raise ValueError("Configure Telegram credentials")
        host = "api.telegram.org"
        path = f"/bot{token}/sendMessage"
        payload = dict(chat_id=chat, text=message)
    elif kind == "discord":
        host = "discord.com"
        url = os.environ.get("TUBESCOUT_DISCORD_WEBHOOK", "")
        if not re.fullmatch(r"https://discord\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+", url):
            raise ValueError("Configure a discord.com webhook")
        path = url.removeprefix("https://discord.com")
        payload = dict(content=message, allowed_mentions={"parse": []})
    else:
        raise ValueError("Choose telegram or discord")
    try:
        with closing(HTTPSConnection(host, timeout=10)) as con:
            con.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
            if not 200 <= con.getresponse().status < 300:
                raise OSError
    except Exception:
        raise ValueError("Notification delivery failed") from None


def alerts(report):
    events = []
    for c in report["channels"]:
        for v in c["videos"]:
            if v["phase"] in ("breakout", "revival", "first_seen"):
                events.append(
                    dict(channel=c["channel"], video=v["video_id"], event=v["phase"], at=c["at"], title=v["title"])
                )
        for edit in c["edits"]:
            if edit["at"] == c["at"]:
                events.append(
                    dict(channel=c["channel"], video=edit["video_id"], event="retitled", at=c["at"], title=edit["new"])
                )
    return events


def cycle(db=None, notify=None, ttl=3600, floor=100, visual=False):
    run = watch("run", db=db, ttl=ttl)
    report = radar(run["targets"], floor, db)
    events = [e for e in alerts(report) if e["channel"] not in run["errors"]]
    if visual:
        from tubescout.visuals import portfolio

        for update in run["updates"]:
            if update.get("cached"):
                continue
            sampled = portfolio(update["target"], 3, db)
            for row in sampled["videos"]:
                if row["changed"]:
                    events.append(
                        dict(
                            channel=update["target"],
                            video=row["video_id"],
                            event="thumbnail",
                            at=row["checked_at"],
                            title=row["title"],
                        )
                    )
    sent = []
    failures = []
    if notify:
        with closing(connect(resolve_db_path(db))) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS delivered(key TEXT PRIMARY KEY, sent TEXT)")
            for kind in set(notify):
                fresh = []
                for e in events:
                    key = json.dumps([kind, e["channel"], e["video"], e["event"]])
                    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
                    if not conn.execute("SELECT 1 FROM delivered WHERE key=? AND sent>?", (key, cutoff)).fetchone():
                        fresh.append((key, e))
                if not fresh:
                    continue
                lines = [
                    f"{e['channel']} · {e['event']} · {e['title'][:55]} https://youtu.be/{e['video']}"
                    for _, e in fresh[:6]
                ]
                try:
                    deliver(kind, "TubeScout\n" + "\n".join(lines))
                except ValueError as exc:
                    failures.append(f"{kind}: {exc}")
                    continue
                now = datetime.now(timezone.utc).isoformat()
                conn.executemany("INSERT OR REPLACE INTO delivered VALUES (?,?)", [(k, now) for k, _ in fresh[:6]])
                conn.commit()
                sent.append(kind)
    return dict(events=events, sent=sent, failures=failures, errors=run["errors"], history_errors=report["errors"])


def monitor(interval, **options):
    while True:
        yield cycle(**options)
        if not interval:
            return
        time.sleep(interval)
