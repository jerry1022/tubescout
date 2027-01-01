"""Commercial scenarios and a separate private monetary report."""

from datetime import date
from math import isfinite
from pathlib import Path
from statistics import median

from tubescout.discovery import discover
from tubescout.intel import weekly


def revenue(session, start, end):
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Invalid date range")
    try:
        res = session.get(
            "https://youtubeanalytics.googleapis.com/v2/reports",
            params=dict(
                ids="channel==MINE",
                startDate=start,
                endDate=end,
                metrics="views,estimatedRevenue",
                dimensions="day",
                currency="USD",
            ),
            allow_redirects=False,
            timeout=25,
        )
        if res.status_code != 200:
            raise ValueError
        data = res.json()
        rows = [dict(zip([k["name"] for k in data["columnHeaders"]], r, strict=True)) for r in data.get("rows", [])]
        return dict(daily=rows, estimated_usd=round(sum(r["estimatedRevenue"] for r in rows), 2) if rows else None)
    except Exception:
        raise ValueError("Owner revenue unavailable. Check account, dates and monetary permission.") from None


def business(targets, low=1, high=5, cpm=20, cost=0, online=False, db=None):
    if not all(isfinite(n) and n >= 0 for n in [low, high, cpm, cost]) or low > high:
        raise ValueError("Check USD assumptions")
    report = dict(battle=[row for target in dict.fromkeys(targets) for row in discover([target], db=db)["battle"]])
    edges = weekly(targets, db, True)["disclosures"] if online else {}
    tagged = {x["video"] for group in edges.values() for x in group}
    rows = []
    for key in dict.fromkeys(v["channel"] for v in report["battle"]):
        for kind in ("long", "short"):
            group = [
                v for v in report["battle"] if v["channel"] == key and v["kind"] == kind and v["views"] is not None
            ]
            if not group:
                continue
            views = median(v["views"] for v in group)
            engagement = [v["engagement_pct"] for v in group if v["engagement_pct"] is not None]

            def typical(flag, group=group):
                counts = [v["views"] for v in group if (v["video"] in tagged) == flag]
                return median(counts) if counts else None

            rows.append(
                dict(
                    channel=key,
                    kind=kind,
                    sample=len(group),
                    views=views,
                    rpm_range_usd=[round(views * x / 1000, 2) for x in (low, high)],
                    suggested_usd=round(cost + cpm * views / 1000, 2),
                    engagement=median(engagement) if engagement else None,
                    disclosed_views=typical(True),
                    other_views=typical(False) if online else None,
                )
            )
    for r in rows:
        peers = [v for v in rows if v["kind"] == r["kind"] and v["engagement"] is not None]
        r["score"] = None
        if len(peers) > 1 and r in peers:
            r["score"] = round(
                sum(
                    weight * sum(v[k] < r[k] for v in peers) / (len(peers) - 1)
                    for k, weight in (("views", 70), ("engagement", 30))
                )
            )
    return dict(formats=rows, partners=edges, rpm=[low, high], cpm=cpm, cost=cost)


def kit(data, path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen.canvas import Canvas

    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    with Path(path).open("xb") as f:
        pdf = Canvas(f, pagesize=(600, 800))

        def page(title):
            pdf.setFillColorRGB(0.05, 0.17, 0.2)
            pdf.rect(0, 0, 600, 800, fill=1, stroke=0)
            pdf.setFillColorRGB(0.72, 0.98, 0.71)
            pdf.setFont("Helvetica-Bold", 23)
            pdf.drawString(38, 740, title)

        for r in data["formats"]:
            page("TUBESCOUT   /   MEDIA KIT")
            pdf.setFont("MSung-Light", 20)
            pdf.drawString(38, 681, r["channel"][:26])
            pdf.setFont("Helvetica", 14)
            pdf.drawString(38, 635, f"{r['kind'].upper()}    /    {r['sample']} sampled uploads")
            for j, (name, value) in enumerate(
                [
                    ("MEDIAN VIEWS", f"{r['views']:,}"),
                    ("MEDIAN ENGAGEMENT", str(r["engagement"]) + " %" if r["engagement"] is not None else "N/A"),
                    ("SPONSOR ESTIMATE", f"USD {r['suggested_usd']:,.2f}"),
                ]
            ):
                pdf.setFont("Helvetica", 12)
                pdf.drawString(38, 555 - 130 * j, name)
                pdf.setFont("Helvetica-Bold", 34)
                pdf.drawString(38, 503 - 130 * j, value)
            pdf.setFont("Helvetica", 11)
            pdf.drawString(38, 133, f"Scenario: USD {data['cpm']} CPM plus USD {data['cost']} production.")
            pdf.drawString(38, 107, "Lifetime public views vary with upload age. No placement or earnings guaranteed.")
            pdf.showPage()
        for brand, links in data["partners"].items():
            page("DISCLOSED PARTNERSHIPS")
            pdf.setFont("MSung-Light", 16)
            pdf.drawString(35, 400, brand[:16])
            for i, item in enumerate(links[:22]):
                y = 670 - i * 26
                pdf.setStrokeColorRGB(0.45, 0.8, 0.8)
                pdf.line(200, 405, 300, y + 5)
                pdf.drawString(310, y, item["channel"][:14] + " / " + item["video"])
            pdf.showPage()
        pdf.save()
