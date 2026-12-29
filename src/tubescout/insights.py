"""Local rankings based only on observed data."""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Any

from tubescout.models import SnapshotResult, VideoComment


def growth(snapshot: SnapshotResult | None) -> list[dict[str, Any]]:
    if not snapshot or not snapshot.previous_captured_at:
        return []
    elapsed = datetime.fromisoformat(snapshot.captured_at) - datetime.fromisoformat(snapshot.previous_captured_at)
    hours = elapsed.total_seconds() / 3600
    if hours < 1:
        return []
    rows = [
        dict(
            video_id=d.video_id,
            title=d.title,
            content_type=d.content_type,
            views_per_day=round(d.views_delta * 24 / hours, 1),
        )
        for d in snapshot.video_deltas
        if d.views_delta is not None
    ]
    return sorted(rows, key=lambda row: row["views_per_day"], reverse=True)


def ideas(questions: list[VideoComment]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for q in questions:
        key = " ".join(unicodedata.normalize("NFKC", q.text).casefold().split()).rstrip("?!。 ").strip()
        if not key:
            continue
        group = groups.setdefault(key, dict(question=q.text, mentions=0, likes=0))
        group["mentions"] += 1
        group["likes"] += q.like_count or 0
    return sorted(groups.values(), key=lambda row: (row["mentions"], row["likes"]), reverse=True)
