"""Opt-in local thumbnail library with phone previews, OCR and visual comparison."""

import base64
import io
import json
import shutil
from contextlib import closing
from html import escape
from pathlib import Path

from PIL import Image, ImageOps

from tubescout.discovery import discover
from tubescout.net import default_urlopen, fetch_https_bytes
from tubescout.storage import connect, resolve_db_path
from tubescout.validate import validate_video_target
from tubescout.visuals import check_thumbnail, metrics


def features(payload, lang="eng", detector=None, labels=None):
    result = metrics(payload)
    with Image.open(io.BytesIO(payload)) as src:
        img = ImageOps.fit(src.convert("RGB"), (640, 360))
    result.update(ocr=None, faces=None, objects=[], small_words=None)
    preview = io.BytesIO()
    img.resize((320, 180)).save(preview, "JPEG", quality=85)
    tips = []
    try:
        import cv2
        import numpy as np

        data = np.asarray(img)
        gray = cv2.cvtColor(data, cv2.COLOR_RGB2GRAY)
        m = cv2.moments(cv2.Canny(gray, 70, 140))
        result["focus_xy"] = (
            [round(m["m10"] / m["m00"] / 640, 2), round(m["m01"] / m["m00"] / 360, 2)] if m["m00"] else None
        )
        for name, kind in [
            ("frontalface_default", "face"),
            ("eye", "eye"),
            ("fullbody", "person"),
            ("frontalcatface", "cat"),
        ]:
            xml = Path(cv2.data.haarcascades) / f"haarcascade_{name}.xml"
            if not xml.is_file():
                continue
            cascade = cv2.CascadeClassifier(str(xml))
            if cascade.empty():
                continue
            boxes = cascade.detectMultiScale(gray, 1.15, 5, minSize=(18, 18))
            if kind == "face":
                result["faces"] = len(boxes)
            if len(boxes):
                result["objects"].append(dict(label=kind, count=len(boxes)))
        if detector and labels:
            classes = Path(labels).read_text(encoding="utf-8").splitlines()
            net = cv2.dnn_DetectionModel(detector)
            net.setInputParams(size=(320, 320), scale=1 / 255, swapRB=False)
            ids, scores, _ = net.detect(data, confThreshold=0.5, nmsThreshold=0.4)
            for i, score in zip(ids, scores, strict=True):
                result["objects"].append(dict(label=classes[int(i)], confidence=round(float(score), 3)))
    except ImportError:
        tips.append("Install creative extras for face and object detection")
    if shutil.which("tesseract"):
        try:
            import pytesseract

            tokens = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT, timeout=15)
            words = [(w, h) for w, h in zip(tokens["text"], tokens["height"], strict=True) if w.strip()]
            result["ocr"] = " ".join(w for w, h in words)
            result["small_words"] = sum(h < 22 for w, h in words)
            if result["small_words"]:
                tips.append("放大手機版文字至至少 11px")
        except (ImportError, RuntimeError):
            tips.append("Check OCR language pack")
    else:
        tips.append("Install Tesseract for OCR")
    if result["contrast"] < 45:
        tips.append("提高主體與背景的明暗對比")
    if result["center_edge_pct"] < 10:
        tips.append("測試將主要視覺移向中央")
    result["tips"] = tips or ["保留焦點，測試更精簡的標題"]
    return result, preview.getvalue()


def vision(video, db=None, lang="eng", html=None, channels=None, detector=None, labels=None):
    vid = validate_video_target(video).video_id
    url = check_thumbnail(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")
    payload = fetch_https_bytes(
        url,
        validator=check_thumbnail,
        urlopen=default_urlopen(check_thumbnail),
        max_bytes=2000000,
        error_cls=ValueError,
    )
    data, image = features(payload, lang, detector, labels)
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS vision(id INTEGER PRIMARY KEY,video TEXT,at TEXT
        DEFAULT CURRENT_TIMESTAMP,metrics TEXT,preview BLOB)""")
        prior = con.execute("SELECT metrics FROM vision WHERE video=? ORDER BY id DESC LIMIT 1", (vid,)).fetchone()
        if not prior or json.loads(prior[0])["fingerprint"] != data["fingerprint"]:
            con.execute("INSERT INTO vision(video,metrics,preview) VALUES(?,?,?)", (vid, json.dumps(data), image))
        images = con.execute("SELECT at,preview FROM vision WHERE video=? ORDER BY id DESC LIMIT 12", (vid,)).fetchall()
        others = con.execute("SELECT video,metrics FROM vision WHERE id IN (SELECT MAX(id) FROM vision GROUP BY video)")
        hits = {r["video"]: r for r in discover(channels, db=db)["battle"]} if channels else {}
        scores = []
        for other, raw in others:
            if other == vid:
                continue
            if channels and (
                (hits.get(other, {}).get("outlier") or 0) < 2 or hits[other]["kind"] != hits.get(vid, {}).get("kind")
            ):
                continue
            info = json.loads(raw)
            delta = sum(abs(data[k] - info[k]) for k in ("brightness", "contrast", "center_edge_pct"))
            scores.append(dict(video=other, distance=round(delta, 2)))
    if html:
        with Path(html).open("x", encoding="utf-8") as out:
            out.write("<meta charset=utf-8><title>TubeScout Vision</title><h1>" + escape(vid) + "</h1>")
            for at, preview in images:
                out.write(
                    '<figure style="display:inline-block"><img width="320" src="data:image/jpeg;base64,'
                    + base64.b64encode(preview).decode()
                    + '"><figcaption>'
                    + escape(at)
                    + " UTC</figcaption></figure>"
                )
    return dict(**data, versions=len(images), similar=sorted(scores, key=lambda x: x["distance"])[:8])
