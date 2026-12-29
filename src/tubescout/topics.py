"""Publication cohorts. Title scripts are hints, never audience geography."""

import re
from collections import Counter, defaultdict
from datetime import timedelta

from tubescout.analytics import parse_upload_date
from tubescout.discovery import sample
from tubescout.studio import compact, terms

ALIASES = {
    "ai": ["ai", "人工智慧", "人工智能", "知能", "chatgpt", "生成ai"],
    "travel": ["travel", "旅行", "旅遊", "観光"],
    "cooking": ["recipe", "料理", "食譜"],
    "editing": ["editing", "剪輯", "編集"],
    "fitness": ["fitness", "健身", "筋トレ"],
}


def language(title):
    if re.search("[ぁ-ヿ]", title):
        return "ja"
    if re.search("[一-鿿]", title):
        return "zh"
    return "latin" if re.search("[a-zA-Z]", title) else "other"


def topics(targets, db=None, aliases=None):
    groups = defaultdict(list)
    records = []
    seen = set()
    for key, c, _ in sample(targets, db):
        for v in c.shorts + c.long_form:
            date = parse_upload_date(v.upload_date)
            if not date or v.video_id in seen:
                continue
            seen.add(v.video_id)
            monday = date.date() - timedelta(days=date.weekday())
            words = terms(v.title)
            for label, names in {**ALIASES, **(aliases or {})}.items():
                if any(
                    n.casefold() in words or (not n.isascii() and n.casefold() in v.title.casefold()) for n in names
                ):
                    words.difference_update(map(str.casefold, names))
                    words.add(label)
            for word in words:
                groups[word].append(len(records))
            records.append((monday, key, language(v.title)))
    if not records:
        return dict(weeks=[], heatmap=[])
    end = max(r[0] for r in records)
    weeks = [end - timedelta(weeks=i) for i in reversed(range(8))]
    rows = []
    for word in compact({w: g for w, g in groups.items() if len(g) >= 2}):
        matches = [records[i] for i in groups[word] if records[i][0] >= weeks[0]]
        if len(matches) < 2:
            continue
        counts = Counter(r[0] for r in matches)
        channels = [sorted({k for d, k, _ in matches if d == w}) for w in weeks]
        abroad = [sum(d == w and lang in ("latin", "ja") for d, _, lang in matches) for w in weeks]
        local = sum(d >= weeks[-2] and lang == "zh" for d, _, lang in matches)
        rows.append(
            dict(
                topic=word,
                counts=[counts[w] for w in weeks],
                channels=channels,
                spreading=len(channels[-1]) > len(channels[-2]) and len(channels[-1]) >= 2,
                new_channels=sorted(set(channels[-1]) - set(channels[-2])),
                foreign=abroad,
                zh_recent=local,
                gap=sum(abroad[-2:]) >= 2 and sum(abroad[-2:]) > sum(abroad[-4:-2]) and local <= 1,
            )
        )
    rows.sort(key=lambda r: (not r["gap"], not r["spreading"], -sum(r["counts"]), r["topic"]))
    return dict(weeks=list(map(str, weeks)), heatmap=rows[:80])
