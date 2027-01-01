"""Loopback dashboard. No filesystem paths or remote URLs accepted from clients."""

import sqlite3
from pathlib import Path
from threading import Lock

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Route

from tubescout.exports import export
from tubescout.momentum import render_replay, replay
from tubescout.radar import radar
from tubescout.studio import render_html, studio
from tubescout.watch import watch


def application(db=None):
    lock = Lock()

    def index(request):
        return HTMLResponse(
            Path(__file__).with_name("home.html").read_text(encoding="utf-8"),
            headers={
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "frame-ancestors 'none'; base-uri 'none'",
            },
        )

    def api(request):
        action = request.path_params["action"]
        targets = request.query_params.getlist("channel")
        if request.method == "POST":
            if (
                request.headers.get("x-tubescout") != "1"
                or request.headers.get("origin") != f"http://{request.headers['host']}"
            ):
                return PlainTextResponse("Forbidden", 403)
            if action not in ("add", "remove", "run"):
                return PlainTextResponse("Unknown action", 404)
        elif action not in ("status", "studio", "replay", "csv", "xlsx"):
            return PlainTextResponse("Method not allowed", 405)
        try:
            if action == "replay":
                if not targets:
                    raise ValueError("Choose a channel")
                return HTMLResponse(render_replay(replay(targets[0], db)))
            if request.method == "POST":
                if not lock.acquire(blocking=False):
                    return PlainTextResponse("Update already running", 409)
                try:
                    updated = watch(action, targets, db=db)
                finally:
                    lock.release()
            else:
                updated = watch("list", db=db)
            keys = updated["targets"]
            if action == "studio":
                return HTMLResponse(render_html(studio(keys, offline=True, db=db)))
            data = radar(keys, db=db) if keys else dict(channels=[], errors={}, trends=[])
            if action in ("csv", "xlsx"):
                if not data["channels"]:
                    return PlainTextResponse("需要至少兩次快照，間隔一小時。", 400)
                return Response(
                    export(data, action),
                    media_type="application/octet-stream",
                    headers={
                        "Content-Disposition": f'attachment; filename="tubescout.{action}"',
                        "Cache-Control": "no-store",
                    },
                )
            return JSONResponse(
                dict(**data, targets=keys, failures=updated.get("errors", {})), headers={"Cache-Control": "no-store"}
            )
        except ValueError as exc:
            return PlainTextResponse(str(exc), 400)
        except (sqlite3.Error, OSError):
            return PlainTextResponse("Snapshot storage unavailable", 503)

    from tubescout.platform_api import platform
    from tubescout.production import board_routes

    lifespan, extra = platform(db, lock)
    return Starlette(
        lifespan=lifespan,
        routes=[*board_routes(db), *extra, Route("/", index), Route("/api/{action}", api, methods=["GET", "POST"])],
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])],
    )
