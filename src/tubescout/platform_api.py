"""Local-only JSON research endpoints and application shell."""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread

from starlette.responses import JSONResponse, Response
from starlette.routing import Route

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
            elif action == "discovery":
                result = discover(targets, videos, db=db)
            elif action == "atlas":
                from tubescout.atlas import atlas

                result = atlas(targets, db)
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
        "/atlas": ("atlas.html", "text/html"),
        "/sw.js": ("sw.js", "text/javascript"),
        "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
        "/192.png": ("192.png", "image/png"),
        "/512.png": ("512.png", "image/png"),
    }

    def asset(request):
        name, mime = assets[request.url.path]
        return Response(
            Path(__file__).with_name(name).read_bytes(),
            media_type=mime,
            headers={
                "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
            },
        )

    return lifespan, [Route(k, asset) for k in assets] + [Route("/api/v1/{action}", endpoint, methods=["GET", "POST"])]
