"""Aggregate public feedback without collecting author identities."""

import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

from tubescout.creative import sentiment
from tubescout.discovery import instant
from tubescout.service import video_comments
from tubescout.studio import terms
from tubescout.validate import validate_video_target


def audience(videos):
    if not 1 <= len(videos) <= 10:
        raise ValueError("Choose 1–10 videos")
    seen = set()
    duplicates = spam = 0
    tones = defaultdict(Counter)
    clusters = defaultdict(set)
    sources = defaultdict(set)
    needs = []
    questions = []
    examples = []
    errors = []
    for vid in dict.fromkeys(validate_video_target(v).video_id for v in videos):
        try:
            comments = video_comments(vid, limit=50, sort="newest").comments
        except RuntimeError:
            errors.append(vid)
            continue
        for c in comments:
            text = unicodedata.normalize("NFKC", c.text).strip()
            norm = re.sub(r"\W+", "", text.casefold())
            if not norm:
                norm = text
            if norm in seen:
                duplicates += 1
                continue
            seen.add(norm)
            if re.search(r"whatsapp|telegram|免費領取|送幣|(?:https?://.*){2}", text, re.I):
                spam += 1
                continue
            when = c.timestamp or instant(c.published_at)
            week = datetime.fromtimestamp(when, timezone.utc).strftime("%G-W%V") if when else "undated"
            tone = sentiment(text)
            tones[week][tone] += 1
            i = len(examples)
            examples.append(dict(video=vid, text=text[:180]))
            if c.is_question or "?" in text:
                questions.append(i)
            if tone in ("negative", "mixed") or re.search(
                r"希望|想看|下集|please|next episode|wish|could you", text, re.I
            ):
                needs.append(i)
            for word in terms(text):
                clusters[word].add(i)
                sources[word].add(vid)
    rows = []
    covered = set()
    for word, ids in sorted(clusters.items(), key=lambda pair: (-len(pair[1]), -len(pair[0]), pair[0])):
        key = frozenset(ids)
        if len(ids) < 2 or key in covered:
            continue
        covered.add(key)
        demand = len(ids.intersection(needs))
        asks = sorted(ids.intersection(questions))
        rows.append(
            dict(
                topic=word,
                mentions=len(ids),
                videos=sorted(sources[word]),
                requests=demand,
                questions=len(asks),
                example=examples[asks[0] if asks else min(ids)],
            )
        )
    rows.sort(key=lambda r: (-r["requests"], -r["questions"], -len(r["videos"])))
    return dict(
        weeks=tones,
        duplicates=duplicates,
        suspected_spam=spam,
        errors=errors,
        clusters=rows[:30],
        complaints_and_requests=[examples[i] for i in needs[:12]],
        faq=[
            dict(
                question=r["example"]["text"],
                video=r["example"]["video"],
                count=r["questions"],
                outline=[f"為什麼需要{r['topic']}？", "操作示範", "常見錯誤", "回應觀眾追問"],
            )
            for r in rows
            if r["questions"]
        ][:8],
        next_episode=next((r for r in rows if r["requests"] or r["questions"]), None),
    )
