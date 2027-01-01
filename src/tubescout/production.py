"""Single-host production boards with revocable viewer/editor access."""

import hashlib
import secrets
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from tubescout.broadcast import calendar
from tubescout.forecast import history
from tubescout.operations import name
from tubescout.storage import connect, resolve_db_path

STAGES = ["idea", "script", "shoot", "edit", "published"]


def upgrade(db):
    path = resolve_db_path(db)
    if path.is_file():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as reader:
            if reader.execute("PRAGMA user_version").fetchone()[0] > 1:
                raise ValueError("Newer database version")
    with closing(connect(path)) as con, con:
        version = con.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            raise ValueError("Newer database version")
        if version == 0:
            con.executescript("""BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS members(name TEXT PRIMARY KEY,role TEXT,credential TEXT UNIQUE);
                CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY,title TEXT,stage TEXT,due TEXT,assignee TEXT,
                  revision INTEGER,updated_by TEXT);
                CREATE TABLE IF NOT EXISTS goals(channel TEXT,year INTEGER,target INTEGER,PRIMARY KEY(channel,year));
                PRAGMA user_version=1;
                COMMIT;""")
        return dict(
            version=1,
            integrity=con.execute("PRAGMA integrity_check").fetchone()[0],
            foreign_key_errors=len(con.execute("PRAGMA foreign_key_check").fetchall()),
        )


def grant(user, role, db):
    name(user)
    if role not in ("viewer", "editor", "revoke"):
        raise ValueError("Choose viewer, editor or revoke")
    upgrade(db)
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("DELETE FROM members WHERE name=?", (user,))
        if role == "revoke":
            return "revoked"
        value = secrets.token_urlsafe(32)
        con.execute("INSERT INTO members VALUES(?,?,?)", (user, role, hashlib.sha256(value.encode()).hexdigest()))
        return value


def board(db, credential, change=None):
    with closing(connect(resolve_db_path(db))) as con, con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='members'").fetchone():
            raise PermissionError
        who = con.execute(
            "SELECT name,role FROM members WHERE credential=?", (hashlib.sha256(credential.encode()).hexdigest(),)
        ).fetchone()
        if not who:
            raise PermissionError
        if change is not None:
            if who["role"] != "editor":
                raise PermissionError
            if not isinstance(change, dict):
                raise ValueError
            stage = change.get("stage", "idea")
            if stage not in STAGES:
                raise ValueError
            if "id" in change:
                cur = con.execute(
                    """UPDATE cards SET stage=?,revision=revision+1,updated_by=?
                    WHERE id=? AND revision=?""",
                    (stage, who["name"], int(change["id"]), int(change["revision"])),
                )
                if not cur.rowcount:
                    raise LookupError
            else:
                title = change["title"].strip()
                due = date.fromisoformat(change["due"]).isoformat()
                person = name(change.get("assignee") or who["name"])
                if not 1 <= len(title) <= 180:
                    raise ValueError
                con.execute(
                    """INSERT INTO cards(title,stage,due,assignee,revision,updated_by)
                    VALUES(?,?,?,?,1,?)""",
                    (title, stage, due, person, who["name"]),
                )
        return dict(
            role=who["role"], stages=STAGES, cards=[dict(r) for r in con.execute("SELECT * FROM cards ORDER BY due")]
        )


def board_routes(db):
    import json

    from starlette.concurrency import run_in_threadpool
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route

    async def endpoint(request):
        if request.headers.get("origin") != "http://" + request.headers["host"]:
            return Response(status_code=403)
        auth = request.headers.get("authorization", "")
        if not auth.startswith("Bearer "):
            return Response(status_code=403)
        try:
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 4096:
                    return Response(status_code=413)
            data = await run_in_threadpool(board, db, auth[7:], json.loads(body))
            return JSONResponse(data, headers={"Cache-Control": "no-store"})
        except PermissionError:
            return Response(status_code=403)
        except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
            return Response(status_code=400)
        except LookupError:
            return Response(status_code=409)

    return [Route("/api/board/state", endpoint, methods=["POST"])]


def schedule(db, ics=None, client=None):
    upgrade(db)
    with closing(connect(resolve_db_path(db))) as con:
        items = [dict(r) for r in con.execute("SELECT * FROM cards WHERE stage!='published' ORDER BY due")]
    events = []
    for r in items:
        dt = datetime.fromisoformat(r["due"]).replace(tzinfo=timezone.utc, hour=9)
        uid = hashlib.sha256(f"{r['id']}:{r['title']}:{r['due']}".encode()).hexdigest()
        events.append((uid, r["title"], int(dt.timestamp()), 3600))
    if ics:
        with Path(ics).open("xb") as out:
            out.write(calendar(events).encode())
    if client:
        from tubescout.owner import authorize

        with authorize(client, calendar_access=True) as session:
            for uid, title, ts, _ in events:
                day = datetime.fromtimestamp(ts, timezone.utc).date()
                response = session.post(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    params={"sendUpdates": "none"},
                    json=dict(
                        id=uid, summary=title, start=dict(date=str(day)), end=dict(date=str(day + timedelta(days=1)))
                    ),
                    timeout=20,
                    allow_redirects=False,
                )
                if response.status_code not in (200, 201, 409):
                    raise ValueError("Calendar import incomplete")
    return len(events)


def progress(targets, month, goal=None, db=None):
    start = date.fromisoformat(month + "-01")
    if goal is not None and goal <= 0:
        raise ValueError("Positive annual view goal required")
    upgrade(db)
    result = []
    for key, frames in history(targets, db).items():
        with closing(connect(resolve_db_path(db))) as con, con:
            if goal:
                con.execute("INSERT OR REPLACE INTO goals VALUES(?,?,?)", (key, start.year, goal))
            row = con.execute("SELECT target FROM goals WHERE channel=? AND year=?", (key, start.year)).fetchone()

        def delta(prefix, frames=frames):
            grouped = {}
            for t, f in frames.items():
                if not datetime.fromtimestamp(t, timezone.utc).date().isoformat().startswith(prefix):
                    continue
                for vid, v in f.items():
                    if v["view_count"] is not None:
                        grouped.setdefault(vid, []).append(v["view_count"])
            matched = [v[-1] - v[0] for v in grouped.values() if len(v) >= 2]
            return sum(matched) if matched else None, len(matched)

        annual, _ = delta(str(start.year))
        current, count = delta(month)
        result.append(
            dict(
                channel=key,
                month=month,
                views_delta=current,
                matched=count,
                annual=annual,
                target=row[0] if row else None,
                progress_pct=round(annual * 100 / row[0], 2) if row and annual is not None else None,
            )
        )
    return result


def deck(rows, path):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    doc = Presentation()
    for r in rows:
        slide = doc.slides.add_slide(doc.slide_layouts[6])
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor(15, 44, 50)

        def line(text, y, size, slide=slide):
            box = slide.shapes.add_textbox(Inches(0.7), Inches(y), Inches(8.7), Inches(0.9))
            p = box.text_frame.paragraphs[0]
            p.text = str(text)
            p.font.size = Pt(size)
            p.font.color.rgb = RGBColor(188, 245, 154) if size >= 32 else RGBColor(245, 250, 255)

        line("TubeScout    /    " + r["month"], 0.5, 18)
        line(r["channel"][:28], 1.3, 32)
        line("Monthly observed views change", 2.7, 18)
        line(f"{r['views_delta']:+,}" if r["matched"] else "Insufficient data", 3.2, 40)
        line(
            f"Annual progress    {r['progress_pct']}%" if r["progress_pct"] is not None else "Annual progress    —",
            4.9,
            22,
        )
        line(f"{r['matched']} matched videos. Sample changes only.", 6.3, 15)
    with Path(path).open("xb") as out:
        doc.save(out)
