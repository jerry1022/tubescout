"""Local-only JSON research endpoints and application shell."""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread

from starlette.responses import JSONResponse, Response
from starlette.routing import Route, WebSocketRoute

from tubescout.discovery import discover
from tubescout.jobs import jobs, worker
from tubescout.lab import lab
from tubescout.topics import topics
from tubescout.universe import chart, universe
from tubescout.watch import watch


def research_batch(targets, idea=None, videos=None, query=None, db=None):
    discovery = discover(targets, db=db)
    rows = discovery["battle"]
    result = dict(
        discovery=discovery, trends=topics(targets, db), network=universe(targets, query, videos, db, battle=rows)
    )
    if idea:
        result["lab"] = lab(targets, idea, videos, db, battle=rows)
        for row in rows:
            row["hook"] = result["lab"]["scripts"].get(row["video"], {}).get("hook")
    return result


def platform(db, lock):
    @asynccontextmanager
    async def lifespan(app):
        jobs(db, recover=True)
        stop = Event()
        thread = Thread(target=worker, args=(db, stop, lock), daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join(timeout=2)

    def endpoint(request):
        action = request.path_params["action"]
        q = request.query_params
        post = request.method == "POST"
        if post and (
            request.headers.get("origin") != "http://" + request.headers["host"]
            or request.headers.get("x-tubescout") != "1"
        ):
            return Response(status_code=403)
        if post != (action in ("refresh", "research")):
            return Response(status_code=405)
        try:
            targets = q.getlist("channel") or watch("list", db=db)["targets"]
            videos = q.getlist("video")
            if action in ("refresh", "jobs"):
                result = jobs(db, enqueue=post)
            elif action == "timeline":
                from tubescout.creator import timeline

                result = timeline(db, int(q.get("after", 0)))
            elif action == "companion":
                from tubescout.forecast import forecast
                from tubescout.validate import validate_video_target

                vid = validate_video_target(q.get("video", "")).video_id
                result = {"missing": True}
                for target in targets:
                    try:
                        item = next((r for r in discover([target], db=db)["battle"] if r["video"] == vid), None)
                    except ValueError:
                        continue
                    if item:
                        result = {k: item[k] for k in ("channel", "video", "hourly", "views_per_sub", "outlier")}
                        result["score"] = next(
                            (
                                r["prediction"]["score"]
                                for r in forecast([target], db)["launches"]
                                if r["video"] == vid and r["prediction"]
                            ),
                            None,
                        )
                        break
            elif action == "brief":
                from tubescout.agent import brief

                result = brief(targets, db=db)
            elif action == "discovery":
                result = discover(targets, videos, db=db)
            elif action == "atlas":
                from tubescout.operations import cached_atlas as atlas

                result = atlas(targets, db)
            elif action == "usage":
                from tubescout.operations import usage

                result = usage()
            elif action == "topics":
                result = topics(targets, db)
            elif action == "network":
                result = universe(targets, db=db)
            elif action == "summary":
                result = research_batch(targets, db=db)
                result["chart"] = chart(result["network"])
            elif action == "research":
                result = research_batch(targets, q.get("idea"), videos, q.get("query"), db)
            else:
                return Response(status_code=404)
            return JSONResponse(
                result, status_code=202 if action == "refresh" else 200, headers={"Cache-Control": "no-store"}
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, 400)
        except (RuntimeError, OSError, sqlite3.Error):
            return JSONResponse({"error": "Research unavailable"}, 503)

    assets = {
        "/app": ("app.html", "text/html"),
        "/creator": ("creator.html", "text/html"),
        "/creator.js": ("creator.js", "text/javascript"),
        "/ops": ("ops.html", "text/html"),
        "/board": ("board.html", "text/html"),
        "/brief": ("brief.html", "text/html"),
        "/atlas": ("atlas.html", "text/html"),
        "/sw.js": ("sw.js", "text/javascript"),
        "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
        "/192.png": ("192.png", "image/png"),
        "/512.png": ("512.png", "image/png"),
    }

    async def events(ws):
        import asyncio

        from starlette.websockets import WebSocketDisconnect

        from tubescout.storage import resolve_db_path

        if ws.headers.get("origin") != "http://" + ws.headers["host"]:
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            from contextlib import closing

            with closing(sqlite3.connect(resolve_db_path(db))) as reader:
                last = None
                while True:
                    rev = reader.execute("PRAGMA data_version").fetchone()[0]
                    if rev != last:
                        await ws.send_json(dict(revision=rev))
                        last = rev
                    try:
                        await asyncio.wait_for(ws.receive_text(), timeout=1)
                    except asyncio.TimeoutError:
                        pass
        except (WebSocketDisconnect, OSError):
            return

    def asset(request):
        name, mime = assets[request.url.path]
        return Response(
            Path(__file__).with_name(name).read_bytes(),
            media_type=mime,
            headers={
                "Content-Security-Policy": "default-src 'self'; "
                "connect-src 'self' ws://localhost:* ws://127.0.0.1:*; "
                "style-src 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
            },
        )

    return lifespan, [WebSocketRoute("/events", events), *[Route(k, asset) for k in assets]] + [
        Route("/api/v1/{action}", endpoint, methods=["GET", "POST"])
    ]
