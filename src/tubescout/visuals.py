"""Capture bounded public thumbnails and retain derived features, never image files."""

import hashlib
import io
import json
import re
from contextlib import closing
from datetime import datetime, timezone
from statistics import median
from time import sleep

from PIL import Image, ImageFilter, ImageStat

from tubescout.net import default_urlopen, fetch_https_bytes
from tubescout.storage import connect, resolve_db_path
from tubescout.studio import channel_key, saved_channels
from tubescout.validate import validate_video_target


def check_thumbnail(url):
    if not re.fullmatch(r"https://i\.ytimg\.com/vi/[a-zA-Z0-9_-]{11}/hqdefault\.jpg", url):
        raise ValueError("Invalid thumbnail URL")
    return url


def metrics(payload):
    with Image.open(io.BytesIO(payload), formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > 4000000:
            raise ValueError("Image too large")
        image = source.convert("RGB").resize((96, 72))
    gray = image.convert("L")
    colors = image.quantize(colors=5).convert("RGB").getcolors()
    dominant = max(colors)[1]
    edges = gray.filter(ImageFilter.FIND_EDGES).crop((1, 1, 95, 71))
    center = ImageStat.Stat(edges.crop((23, 17, 70, 52))).sum[0]
    return dict(
        fingerprint=hashlib.sha256(image.tobytes()).hexdigest(),
        dominant="#" + bytes(dominant).hex(),
        brightness=round(ImageStat.Stat(gray).mean[0], 1),
        contrast=round(ImageStat.Stat(gray).stddev[0], 1),
        center_edge_pct=round(100 * center / max(1, ImageStat.Stat(edges).sum[0]), 1),
    )


def capture(video, db=None, opener=None):
    vid = validate_video_target(video).video_id
    url = check_thumbnail(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")
    payload = fetch_https_bytes(
        url,
        validator=check_thumbnail,
        urlopen=opener or default_urlopen(check_thumbnail),
        max_bytes=2000000,
        error_cls=ValueError,
    )
    result = metrics(payload)
    at = datetime.now(timezone.utc).isoformat()
    with closing(connect(resolve_db_path(db))) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS thumbnails(
        id INTEGER PRIMARY KEY, video TEXT NOT NULL, at TEXT NOT NULL, features TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS thumb_idx ON thumbnails(video,id)")
        conn.execute("BEGIN IMMEDIATE")
        old = conn.execute(
            "SELECT at,features FROM thumbnails WHERE video=? ORDER BY id DESC LIMIT 1", (vid,)
        ).fetchone()
        changed = old is not None and json.loads(old["features"])["fingerprint"] != result["fingerprint"]
        if not old or changed:
            conn.execute("INSERT INTO thumbnails(video,at,features) VALUES(?,?,?)", (vid, at, json.dumps(result)))
        rows = conn.execute(
            "SELECT at,features FROM thumbnails WHERE video=? ORDER BY id DESC LIMIT 12", (vid,)
        ).fetchall()
    return dict(
        video_id=vid,
        checked_at=at,
        changed=changed,
        **result,
        history=[dict(at=row["at"], **json.loads(row["features"])) for row in rows],
    )


def portfolio(target, limit=5, db=None):
    if not 1 <= limit <= 15:
        raise ValueError("Choose 1–15 videos per format.")
    saved, times = saved_channels([channel_key(target)], limit, db)
    rows = []
    errors = []
    groups = {}
    for kind in ("shorts", "long_form"):
        for v in getattr(saved[0], kind):
            if rows or errors:
                sleep(0.3)
            try:
                row = capture(v.video_id, db)
            except (ValueError, OSError, Image.DecompressionBombError):
                errors.append(v.video_id)
                continue
            rows.append(dict(**row, title=v.title, format=kind, views=v.view_count))
            if v.view_count is not None:
                key = kind + ("/bright" if row["brightness"] >= 128 else "/dark")
                groups.setdefault(key, []).append(v.view_count)
    return dict(
        snapshots=times,
        videos=rows,
        errors=errors,
        comparisons={k: dict(count=len(v), median_views=median(v)) for k, v in groups.items()},
    )
