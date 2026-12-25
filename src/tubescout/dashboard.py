"""Self-contained, offline weekly dashboard."""

from html import escape
from urllib.parse import quote

from tubescout.insights import growth
from tubescout.models import ChannelStats, SnapshotResult

STYLE = """
*{box-sizing:border-box}body{background:#101723;color:#f1f5fd;font:16px system-ui;margin:5vw auto;
width:min(94%,1040px)}header{color:#63e5c0;letter-spacing:3px;font-weight:bold}h1{font-size:clamp(28px,5vw,54px);
margin:.4em 0}p,th{color:#aec0d7}section{overflow:auto;border-radius:16px;background:#192437}
table{width:100%;border-collapse:collapse;text-align:right}th,td{padding:18px;border-bottom:1px solid #304055;
font-variant-numeric:tabular-nums}th:first-child,td:first-child{text-align:left;min-width:235px}
th{white-space:nowrap}button,select{font:inherit;color:inherit;background:#233651;border:0;padding:9px;
border-radius:8px;cursor:pointer}button:hover,select:hover{background:#365473}select{margin:12px 0}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}small{display:block;color:#63e5c0}
i{display:block;background:#63e5c0;height:4px;border-radius:8px;margin:6px 0 0 auto}
"""
SCRIPT = """
const body=document.querySelector('tbody');
document.querySelector('select').onchange=e=>{
 for(const r of body.rows)r.hidden=!!e.target.value && r.dataset.type!==e.target.value;
};
document.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{
 const sign=b.dataset.asc==='true'?1:-1;
 b.dataset.asc=sign===1?'false':'true';
 const rows=Array.from(body.rows);
 rows.sort((a,c)=>{
 const x=a.cells[i+1].dataset.value,y=c.cells[i+1].dataset.value;
 return x==='' || y==='' ? (x==='')-(y==='') : sign*(Number(x)-Number(y));
 });
 body.append(...rows);
});
"""


def dashboard(channel: ChannelStats, snapshot: SnapshotResult | None, lang: str) -> str:
    zh = lang == "zh-TW"
    labels = ["影片", "觀看", "爆發倍數", "日均增量"] if zh else ["Video", "Views", "Outlier ×", "Views/day"]
    speeds = {r["video_id"]: r["views_per_day"] for r in growth(snapshot)}
    peak = max([1, *map(abs, speeds.values())])
    title = escape(channel.title)
    note = (
        "需有至少相隔一小時的可比較觀看數，才能計算日均增量。"
        if zh
        else "Daily rates need comparable counts at least one hour apart."
    )
    if snapshot:
        note = f"{escape(snapshot.previous_captured_at or '')} → {escape(snapshot.captured_at)} · {note}"
    rows = []
    for v in channel.shorts + channel.long_form:
        url = "https://www.youtube.com/watch?v=" + quote(v.video_id, safe="")
        kind = "Shorts" if v.content_type == "short" else ("長影片" if zh else "Long")
        cells = f'<td><small>{kind}</small><a href="{url}">{escape(v.title)}</a></td>'
        speed = speeds.get(v.video_id)
        for index, value in enumerate((v.view_count, v.outlier_score, speed)):
            cells += '<td data-value="">' + "—" if value is None else f'<td data-value="{value}">{value:,}'
            if index == 2 and speed is not None:
                cells += f'<i style="width:{abs(speed) / peak * 100:.2f}%"></i>'
            cells += "</td>"
        rows.append(f'<tr data-type="{escape(v.content_type)}">{cells}</tr>')
    buttons = "".join(f"<th><button>{label} ↕</button></th>" for label in labels[1:])
    return f"""<!doctype html><html lang="{escape(lang)}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TubeScout · {title}</title><style>{STYLE}</style>
<header>TUBESCOUT / {"成長雷達" if zh else "GROWTH RADAR"}</header><h1>{title}</h1>
<p>{note}</p><select aria-label="Format"><option value="">{"所有類型" if zh else "All formats"}</option>
<option value="short">Shorts</option><option value="long">{"長影片" if zh else "Long"}</option></select>
<section><table><thead><tr><th>{labels[0]}</th>{buttons}</tr></thead><tbody>{"".join(rows)}</tbody></table></section>
<script>{SCRIPT}</script></html>"""
