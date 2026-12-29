"""Compare observed growth without extrapolating missing observations."""

from statistics import median

from tubescout.momentum import replay
from tubescout.studio import channel_key, terms


def lifecycle(history, floor):
    recent = history[-1]
    if recent is None or recent < 0:
        return "unknown"
    if len(history) < 2 or history[-2] is None or history[-2] < 0:
        return "tracking"
    previous = history[-2]
    if recent >= floor and recent >= 2 * previous and recent > previous:
        if len(history) >= 3 and history[-3] is not None and history[-3] >= floor and previous <= history[-3] / 2:
            return "revival"
        return "breakout"
    if previous > 0 and recent <= previous / 2:
        return "cooling"
    return "steady"


def radar(targets: list[str], floor: int = 100, db=None):
    if not 1 <= len(targets) <= 6 or floor < 1:
        raise ValueError("Use 1–6 channels and a positive daily threshold.")
    board = []
    errors = {}
    for key in dict.fromkeys(channel_key(t) for t in targets):
        try:
            data = replay(key, db)
        except ValueError as exc:
            errors[key] = str(exc)
            continue
        frames = data["frames"]
        if any(c["id"] == data["channel_id"] for c in board):
            continue
        videos = []
        changes = []
        for index, (before, after) in enumerate(zip(frames, frames[1:], strict=False)):
            for vid, v in after["videos"].items():
                old = before["videos"].get(vid)
                if old and old["title"] != v["title"]:
                    changes.append(
                        dict(
                            at=after["at"],
                            video_id=vid,
                            old=old["title"],
                            new=v["title"],
                            daily_before=old.get("daily"),
                            daily_during=v.get("daily"),
                            daily_after=frames[index + 2]["videos"].get(vid, {}).get("daily")
                            if index + 2 < len(frames)
                            else None,
                        )
                    )
        for vid, v in frames[-1]["videos"].items():
            series = [frame["videos"].get(vid, {}).get("daily") for frame in frames[1:]]
            state = lifecycle(series, floor)
            if all(vid not in frame["videos"] for frame in frames[:-1]):
                state = "first_seen"
            engagement = None
            if v["view_count"] and v["like_count"] is not None and v["comment_count"] is not None:
                engagement = round(100 * (v["like_count"] + v["comment_count"]) / v["view_count"], 2)
            videos.append(dict(**v, phase=state, engagement_pct=engagement))
        rates = [v["daily"] for v in videos if "daily" in v]
        engagement = [v["engagement_pct"] for v in videos if v["engagement_pct"] is not None]
        board.append(
            dict(
                id=data["channel_id"],
                channel=key,
                at=frames[-1]["at"],
                since=frames[-2]["at"],
                coverage_pct=round(100 * len(rates) / len(videos)) if videos else 0,
                median_daily=median(rates) if rates else None,
                engagement_pct=median(engagement) if engagement else None,
                videos=videos,
                edits=changes,
            )
        )
    board.sort(key=lambda c: (c["median_daily"] is not None, c["median_daily"] or 0), reverse=True)
    topics = {}
    for channel in board:
        for v in channel["videos"]:
            if "change" not in v:
                continue
            for word in terms(v["title"]):
                row = topics.setdefault(word, dict(term=word, count=0, change=0))
                row["count"] += 1
                row["change"] = round(row["change"] + v["change"], 1)
    return dict(
        channels=board,
        errors=errors,
        threshold=floor,
        trends=sorted(topics.values(), key=lambda t: (-abs(t["change"]), t["term"]))[:30],
    )
