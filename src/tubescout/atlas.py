"""Reconstruct the latest available public snapshot at each point in time."""

from tubescout.forecast import history
from tubescout.studio import terms


def atlas(targets, db=None):
    frames = []
    videos = {}
    for key, items in history(targets, db).items():
        for at, rows in items.items():
            points = []
            for vid, v in rows.items():
                version = (vid, v["title"], v.get("upload_date"))
                if version not in videos:
                    videos[version] = dict(
                        index=len(videos),
                        title=v["title"],
                        date=v.get("upload_date"),
                        words=sorted(terms(v["title"]))[:40],
                        id=vid,
                    )
                points.append([videos[version]["index"], v.get("view_count")])
            frames.append(dict(at=at, key=key, points=points))
    return dict(frames=sorted(frames, key=lambda f: f["at"]), videos=list(videos.values()))
