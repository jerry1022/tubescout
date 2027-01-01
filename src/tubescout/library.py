"""Local research memory. Only the local CLI reads or writes private preferences."""

import json
from contextlib import closing

from tubescout.storage import connect, resolve_db_path
from tubescout.story import cosine, embed
from tubescout.validate import validate_video_target


def memory(action="list", text="", video=None, model=None, db=None):
    kinds = ("idea", "title", "thumbnail", "video", "published", "research", "preference")
    source = ""
    if video:
        vid = validate_video_target(video).video_id
        source = "https://youtu.be/" + vid
        if action == "thumbnail":
            source = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    if action in ("video", "thumbnail") and not source:
        raise ValueError("Supply --video")
    if action not in (*kinds, "search", "list"):
        raise ValueError("Unknown library action")
    text = text.strip()
    if action != "list" and not 1 <= len(text) <= 12000:
        raise ValueError("Supply 1–12000 characters")
    with closing(connect(resolve_db_path(db))) as con, con:
        con.execute("""CREATE TABLE IF NOT EXISTS library(id INTEGER PRIMARY KEY,kind TEXT,body TEXT,source TEXT,
            at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(kind,body,source))""")
        con.execute("""CREATE TABLE IF NOT EXISTS vectors(item INTEGER,model TEXT,data TEXT,PRIMARY KEY(item,model))""")
        if action in kinds:
            con.execute("INSERT OR IGNORE INTO library(kind,body,source) VALUES(?,?,?)", (action, text, source))
            return dict(
                con.execute(
                    "SELECT * FROM library WHERE kind=? AND body=? AND source=?", (action, text, source)
                ).fetchone()
            )
        rows = [dict(r) for r in con.execute("SELECT * FROM library ORDER BY id DESC")]
        if action == "list":
            return rows
        name = "ollama:" + model if model else "terms-v1"
        q = embed(text, model)
        for r in rows:
            saved = con.execute("SELECT data FROM vectors WHERE item=? AND model=?", (r["id"], name)).fetchone()
            if saved:
                v = json.loads(saved[0])
            else:
                v = embed(r["body"], model)
                con.execute("INSERT OR IGNORE INTO vectors VALUES(?,?,?)", (r["id"], name, json.dumps(v)))
            r["similarity"] = cosine(q, v)
    return sorted([r for r in rows if r["similarity"] > 0], key=lambda r: -r["similarity"])[:20]


def personalize(ideas, db, model=None):
    rows = memory(db=db)
    published = [r for r in rows if r["kind"] == "published"]
    vectors = [embed(r["body"], model) for r in published]
    kept = []
    excluded = []
    for idea in dict.fromkeys(ideas):
        vector = embed(idea, model)
        for r, v in zip(published, vectors, strict=True):
            if idea.casefold() == r["body"].casefold() or cosine(vector, v) >= 0.8:
                excluded.append(dict(topic=idea, reference=r["id"]))
                break
        else:
            kept.append(idea)
    return dict(topics=kept, excluded=excluded, preferences=[r for r in rows if r["kind"] == "preference"][:10])
