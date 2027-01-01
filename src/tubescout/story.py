"""Caption analysis and optional loopback semantic embeddings."""

import json
import math
import re
from collections import Counter
from contextlib import closing
from http.client import HTTPConnection

from tubescout.lab import breakdown
from tubescout.service import video_transcript
from tubescout.studio import terms


def embed(text, model=None):
    if not model:
        words = terms(text)
        for key, names in {
            "film": ["film", "video", "影片", "視頻", "動画"],
            "photo": ["photo", "相片", "照片", "写真"],
            "edit": ["剪輯", "editing", "編集"],
            "sound": ["音效", "聲音", "audio", "sound"],
        }.items():
            if words.intersection(names):
                words.add(key)
        return dict.fromkeys(words, 1)
    with closing(HTTPConnection("127.0.0.1", 11434, timeout=60)) as con:
        con.request(
            "POST", "/api/embed", json.dumps(dict(model=model, input=text)), {"Content-Type": "application/json"}
        )
        res = con.getresponse()
        if res.status != 200:
            raise ValueError("Local embedding model unavailable")
        values = json.loads(res.read(1000000))["embeddings"][0]
        return {str(i): v for i, v in enumerate(values)}


def cosine(a, b):
    norm = math.sqrt(sum(x * x for x in a.values()) * sum(x * x for x in b.values()))
    return round(sum(v * b.get(w, 0) for w, v in a.items()) / norm, 5) if norm else 0


def chapters(segments):
    chunks = []
    seen = set()
    for s in segments:
        text = s.text.strip()
        if not text:
            continue
        if (
            not chunks
            or s.start_seconds - chunks[-1]["start"] >= 90
            or (
                s.start_seconds - chunks[-1]["start"] >= 25
                and (
                    s.start_seconds - chunks[-1]["end"] > 3
                    or re.search(r"接下來|第二|最後|\b(next|finally|chapter)\b", text, re.I)
                )
            )
        ):
            chunks.append(dict(start=s.start_seconds, parts=[], repeated=0))
        row = chunks[-1]
        row["end"] = s.end_seconds or s.start_seconds
        row["parts"].append(text)
        key = re.sub(r"\s+", "", text.casefold())
        if key in seen:
            row["repeated"] += 1
        seen.add(key)
    for row in chunks:
        lines = row.pop("parts")
        text = " ".join(lines)
        seconds = max(1, row["end"] - row["start"])
        words = Counter(w for line in lines for w in sorted(terms(line)))
        row.update(
            text=text,
            title=" · ".join(w for w, _ in words.most_common(3)) or text[:45],
            chars_per_second=round(len(text) / seconds, 2),
            unique_terms_per_minute=round(60 * len(words) / seconds, 1),
            repeated_fraction=round(row["repeated"] / len(lines), 3),
        )
    return chunks


def story(videos, query="", model=None):
    if not 1 <= len(videos) <= 10:
        raise ValueError("Select 1–10 captioned videos")
    result = {}
    matches = []
    vector = embed(query, model) if query else {}
    for vid in dict.fromkeys(videos):
        cues = video_transcript(vid).segments
        rows = chapters(cues)
        first = " ".join(s.text for s in cues if s.start_seconds < 30)
        signals = [
            label
            for label, pattern in [
                ("question", "[?？]"),
                ("number", r"\d"),
                ("promise", r"學會|教你|結果|learn|show|reveal"),
            ]
            if re.search(pattern, first, re.I)
        ]
        result[vid] = dict(opening30=first[:700], signals=signals, chapters=rows, structure=breakdown(cues))
        if vector:
            for r in rows:
                score = cosine(vector, embed(r["text"], model))
                if score > 0:
                    matches.append(dict(video=vid, start=r["start"], score=score, text=r["text"][:300]))
    return dict(videos=result, matches=sorted(matches, key=lambda x: -x["score"])[:15])
