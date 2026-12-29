"""Portable reports. Untrusted labels must never turn into spreadsheet formulas."""

import csv
import io
import re


def safe(value):
    if not isinstance(value, str):
        return value
    clean = re.sub(r"[\x00-\x1f]", " ", value)
    if clean.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        clean = "'" + clean
    return clean[:32767]


def export(report, kind):
    tables = {
        "Channels": [["channel", "from", "to", "coverage_pct", "median_daily", "engagement_pct"]],
        "Videos": [
            [
                "channel",
                "as_of",
                "video_id",
                "title",
                "content_type",
                "view_count",
                "daily",
                "change",
                "phase",
                "engagement_pct",
            ]
        ],
        "Trends": [["term", "count", "change"]],
        "Title edits": [["channel", "at", "video_id", "old", "new", "daily_before", "daily_during", "daily_after"]],
        "Issues": [["channel", "reason"]],
    }
    for c in report["channels"]:
        tables["Channels"].append(
            [c[k] for k in ["channel", "since", "at", "coverage_pct", "median_daily", "engagement_pct"]]
        )
        for v in c["videos"]:
            tables["Videos"].append([c["channel"], c["at"]] + [v.get(k) for k in tables["Videos"][0][2:]])
        for e in c["edits"]:
            tables["Title edits"].append([c["channel"]] + [e.get(k) for k in tables["Title edits"][0][1:]])
    for t in report["trends"]:
        tables["Trends"].append([t[k] for k in tables["Trends"][0]])
    tables["Issues"].extend(report["errors"].items())
    if kind == "csv":
        out = io.StringIO(newline="")
        csv.writer(out).writerows([safe(v) for v in row] for row in tables["Videos"])
        return out.getvalue().encode("utf-8-sig")
    if kind != "xlsx":
        raise ValueError("Choose csv or xlsx.")
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    for name, rows in tables.items():
        ws = book.create_sheet(name)
        for row in rows:
            ws.append([safe(v) for v in row])
        for i, cell in enumerate(ws[1], 1):
            cell.fill = PatternFill("solid", fgColor="174638")
            cell.font = Font(color="FFFFFF", bold=True)
            ws.column_dimensions[get_column_letter(i)].width = min(
                65, max(16, max(len(str(r[i - 1])) for r in rows) + 5)
            )
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()
