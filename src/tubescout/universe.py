"""Sampled audience demand and a navigable graph of channel overlap."""

from collections import Counter
from html import escape
from itertools import combinations
from math import cos, log10, pi, sin
from urllib.parse import quote

from tubescout.discovery import discover, sample
from tubescout.service import search_videos, video_comments
from tubescout.studio import terms


def universe(targets, query=None, videos=None, db=None, *, battle=None):
    if len(videos or []) > 5:
        raise ValueError("Choose at most five videos")
    channels = list(sample(targets, db))
    known = {c.channel_id for _, c, _ in channels}
    if battle is None:
        battle = discover(targets, db=db)["battle"]
    supply = Counter()
    demand = Counter()
    nodes = []
    words = []
    for key, c, _ in channels:
        rows = [r for r in battle if r["channel"] == key]
        tokens = Counter()
        for v in c.shorts + c.long_form:
            tokens.update(terms(v.title))
        supply.update(tokens)
        words.append(set(tokens))
        changes = [r["hourly"] for r in rows if r["hourly"] is not None]
        nodes.append(
            dict(
                key=key,
                title=c.title,
                subscribers=c.subscriber_count,
                growth=round(sum(changes), 2) if changes else None,
                videos=[dict(video=v.video_id, title=v.title) for v in c.shorts + c.long_form],
            )
        )
    edges = [
        dict(a=a, b=b, similarity=round(len(words[a] & words[b]) / max(1, len(words[a] | words[b])), 4))
        for a, b in combinations(range(len(nodes)), 2)
    ]
    rivals = {}
    if query:
        for v in search_videos(query, limit=25):
            if v.channel_id and v.channel_id not in known:
                rival = rivals.setdefault(
                    v.channel_id, dict(channel=v.channel_id, title=v.channel_title, videos=0, views=0)
                )
                rival["videos"] += 1
                rival["views"] += v.view_count or 0
    missing = []
    for vid in dict.fromkeys(videos or []):
        try:
            for q in video_comments(vid).viewer_questions:
                demand.update(terms(q.text))
        except RuntimeError:
            missing.append(vid)
    gaps = [
        dict(topic=t, questions=n, titles=supply[t], ratio=round(n / (1 + supply[t]), 2)) for t, n in demand.items()
    ]
    return dict(
        nodes=nodes,
        comments_unavailable=missing,
        edges=edges,
        rivals=sorted(rivals.values(), key=lambda x: -x["views"]),
        demand=sorted(gaps, key=lambda x: (-x["ratio"], x["topic"]))[:30],
    )


def chart(data):
    nodes = data["nodes"]
    out = ['<svg viewBox="0 0 640 520" style="width:100%;max-width:740px;background:#102f33;border-radius:18px">']
    pos = [
        [320 + 225 * cos(i * 2 * pi / len(nodes)), 260 + 190 * sin(i * 2 * pi / len(nodes))] for i in range(len(nodes))
    ]
    if len(nodes) == 1:
        pos = [[320, 260]]
    for _ in range(120):
        for edge in data["edges"]:
            a, b = pos[edge["a"]], pos[edge["b"]]
            dx, dy = b[0] - a[0], b[1] - a[1]
            distance = max(1, (dx**2 + dy**2) ** 0.5)
            force = 0.05 * (distance - 380 + 245 * edge["similarity"]) / distance
            if distance < 120:
                force -= 0.4
            for node, sign in ((a, 1), (b, -1)):
                node[0] = min(545, max(95, node[0] + sign * dx * force))
                node[1] = min(440, max(65, node[1] + sign * dy * force))
    for edge in data["edges"]:
        (x, y), (u, v) = pos[edge["a"]], pos[edge["b"]]
        sim = edge["similarity"]
        out.append(
            f'<path d="M{x} {y} L{u} {v}" stroke="#728f91" stroke-width="{1 + 7 * sim}"><title>{sim:.1%}</title></path>'
        )
    for i, n in enumerate(nodes):
        x, y = pos[i]
        r = 12 + 4 * log10(1 + (n["subscribers"] or 0))
        g = n["growth"]
        color = "#9ce790" if g and g > 0 else "#ff9875" if g and g < 0 else "#b1bec9"
        out.append(
            f'<a href="#node{i}"><circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>'
            f'<text x="{x}" y="{y + r + 19}" fill="white" font-size="17" text-anchor="middle">'
            f"{escape(n['key'][:15])}</text></a>"
        )
    out.append("</svg>")
    for i, n in enumerate(nodes):
        out.append(
            f'<article id="node{i}"><h3>{escape(n["key"])} · {escape(n["title"] or "")}</h3>'
            f"<p>{n['subscribers'] if n['subscribers'] is not None else '—'} · "
            f"Δ {n['growth'] if n['growth'] is not None else '—'}/h</p>"
        )
        for v in n["videos"]:
            out.append(f'<a href="https://youtu.be/{quote(v["video"], safe="")}">{escape(v["title"])}</a><br>')
        out.append("</article>")
    return "".join(out)
