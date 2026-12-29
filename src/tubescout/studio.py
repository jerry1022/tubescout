"""Creator research using only sampled titles, upload dates and public views."""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from statistics import median
from typing import Any

from tubescout.analytics import parse_upload_date
from tubescout.models import ChannelStats, VideoMetrics
from tubescout.service import channel_stats, compare_channels
from tubescout.storage import channel_from_payload, resolve_db_path
from tubescout.validate import validate_youtube_target

STOP = set(
    "the a an in on to of with is for how this that and from your you shorts short video "
    "的是 如何 什麼 這個 一個".split()
)
DAYS = "一二三四五六日"


def terms(title: str) -> set[str]:
    text = unicodedata.normalize("NFKC", title).casefold()
    words = set(re.findall(r"[a-z][a-z0-9+]{1,}", text))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        for size in range(2, min(4, len(run)) + 1):
            words.update(run[i : i + size] for i in range(len(run) - size + 1))
    return words - STOP


def compact(groups: dict[str, list[int]]) -> list[str]:
    """Suppress shorter Chinese fragments with identical matching videos."""
    seen = defaultdict(list)
    output = []
    for term in sorted(groups, key=lambda t: (-len(t), t)):
        matches = tuple(groups[term])
        if not any(term in longer for longer in seen[matches]):
            seen[matches].append(term)
            output.append(term)
    return output


def patterns(videos: list[VideoMetrics]) -> dict[str, Any]:
    samples = [v for v in videos if v.view_count is not None]
    views = [v.view_count for v in samples]
    features: dict[str, list[int]] = {"number": [], "question": []}
    keywords = defaultdict(list)
    days = defaultdict(list)
    for i, v in enumerate(samples):
        if re.search(r"\d", v.title):
            features["number"].append(i)
        if re.search(r"[?？]", v.title):
            features["question"].append(i)
        for term in terms(v.title):
            keywords[term].append(i)
        date = parse_upload_date(v.upload_date)
        if date:
            days[date.isoweekday()].append(v.view_count)

    def contrast(label, indices):
        included = set(indices)
        yes = [views[i] for i in indices]
        no = [count for i, count in enumerate(views) if i not in included]
        return {
            "label": label,
            "count": len(yes),
            "median": median(yes) if yes else None,
            "other_count": len(no),
            "other_median": median(no) if no else None,
        }

    words = [contrast(word, keywords[word]) for word in compact(keywords) if 2 <= len(keywords[word]) < len(samples)]
    weekdays = [{"iso_day": d, "count": len(values), "median": median(values)} for d, values in days.items()]
    weekdays.sort(key=lambda r: (-r["median"], r["iso_day"]))
    return {
        "samples": len(samples),
        "features": [contrast(k, v) for k, v in features.items()],
        "keywords": sorted(words, key=lambda row: -row["median"])[:10],
        "weekdays": weekdays,
        "best_day": next((r["iso_day"] for r in weekdays if r["count"] >= 2), None),
    }


def gaps(own: list[VideoMetrics], rivals: list[ChannelStats], kind: str) -> list[dict[str, Any]]:
    if not own:
        return []
    covered = set().union(*(terms(v.title) for v in own))
    examples = []
    matches = defaultdict(list)
    for rival in rivals:
        videos = getattr(rival, kind)
        counts = [v.view_count for v in videos if v.view_count is not None]
        if len(counts) < 3 or median(counts) <= 0:
            continue
        baseline = median(counts)
        for v in videos:
            if v.view_count is None or v.view_count < 2 * baseline:
                continue
            for word in terms(v.title) - covered:
                matches[word].append(len(examples))
            examples.append(
                {
                    "channel": rival.handle or rival.title,
                    "title": v.title,
                    "url": v.url,
                    "multiple": round(v.view_count / baseline, 2),
                }
            )
    results = []
    for word in compact(matches):
        hits = [examples[i] for i in matches[word]]
        results.append({"term": word, "count": len(hits), "example": max(hits, key=lambda h: h["multiple"])})
    return sorted(results, key=lambda r: (-r["count"], -r["example"]["multiple"], -len(r["term"]), r["term"]))[:10]


def analyze(owner: ChannelStats, rivals: list[ChannelStats]) -> dict[str, Any]:
    unique = {}
    for c in [owner, *rivals]:
        unique.setdefault(c.channel_id or c.handle or c.url, c)
    others = list(unique.values())[1:]
    result = {"channel": owner.handle or owner.title, "rivals": [c.handle or c.title for c in others]}
    for kind in ("shorts", "long_form"):
        videos = getattr(owner, kind)
        result[kind] = {**patterns(videos), "gaps": gaps(videos, others, kind)}
    return result


def channel_key(target: str) -> str:
    parsed = validate_youtube_target(target)
    if parsed.channel_id:
        return parsed.channel_id
    if parsed.handle:
        return parsed.handle.casefold()
    raise ValueError("Use channel handles or UC IDs.")


def saved_channels(keys: list[str], limit: int, db: str | None) -> tuple[list[ChannelStats], dict[str, str]]:
    path = resolve_db_path(db)
    if not path.is_file():
        raise ValueError("No saved database. Run snapshot or watch run first.")
    channels = []
    times = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        for key in keys:
            if key.startswith("@"):
                row = conn.execute(
                    """SELECT captured_at,payload_json FROM channel_snapshots
                     WHERE channel_handle=? COLLATE NOCASE ORDER BY captured_at DESC,id DESC LIMIT 1""",
                    (key,),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT captured_at,payload_json FROM channel_snapshots
                     WHERE channel_id=? ORDER BY captured_at DESC,id DESC LIMIT 1""",
                    (key,),
                ).fetchone()
            if row is None:
                raise ValueError(f"No snapshot for {key}. Save one before using --offline.")
            payload = json.loads(row[1])
            for kind in ("shorts", "long_form"):
                payload[kind] = (payload.get(kind) or [])[:limit]
            channels.append(channel_from_payload(payload))
            times[key] = row[0]
    return channels, times


def render_html(data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    return Path(__file__).with_name("studio.html").read_text(encoding="utf-8").replace("STUDIO_DATA", payload)


def studio(targets: list[str], limit: int = 30, *, offline: bool = False, db: str | None = None) -> dict[str, Any]:
    if not 1 <= len(targets) <= 6 or not 1 <= limit <= 30:
        raise ValueError("Use 1–6 channels and a limit of 1–30.")
    keys = list(dict.fromkeys(channel_key(t) for t in targets))
    if offline:
        channels, times = saved_channels(keys, limit, db)
        return {**analyze(channels[0], channels[1:]), "snapshots": times}
    if db is not None:
        raise ValueError("Use --db with --offline.")
    channels = compare_channels(keys, limit) if len(keys) > 1 else [channel_stats(keys[0], limit)]
    return analyze(channels[0], channels[1:])


def render(data: dict[str, Any]) -> str:
    lines = [
        f"# {data['channel']} · 選題研究",
        "競品：" + ("、".join(data["rivals"]) or "未指定"),
        "依樣本累積觀看數比較，未校正影片上架天數。星期排名僅供參考。",
    ]
    for key, timestamp in data.get("snapshots", {}).items():
        lines.append(f"- {key} 快照：{timestamp}")
    for kind, name in [("shorts", "Shorts"), ("long_form", "長影片")]:
        group = data[kind]
        lines.append(f"\n## {name} · {group['samples']} 支有觀看數")
        day = group["best_day"]
        lines.append("觀看中位數最高的發片日：" + ("星期" + DAYS[day - 1] if day else "樣本不足（同日需兩支）"))
        for r in group["weekdays"]:
            lines.append(f"- 週{DAYS[r['iso_day'] - 1]}：{r['median']:,}（{r['count']} 支）")
        lines.append("### 標題特徵 · 有／無的觀看中位數（支數）")
        for r in group["features"] + group["keywords"]:
            label = {"number": "含數字", "question": "含問號"}.get(r["label"], r["label"])

            def show(prefix, r=r):
                n = r[prefix + "median"]
                return f"{n:,}（{r[prefix + 'count']}）" if n is not None else "—"

            lines.append(f"- {label}：{show('')} / {show('other_')}")
        if data["rivals"]:
            lines.append("### 競品達 2 倍中位數、己方樣本未見的標題詞")
            if not group["gaps"]:
                lines.append("無符合條件的詞或樣本不足。")
            for r in group["gaps"]:
                ex = r["example"]
                lines.append(
                    f"- {r['term']}（{r['count']} 支）· {ex['channel']} {ex['multiple']}× {ex['title']} {ex['url']}"
                )
    return "\n".join(lines)
