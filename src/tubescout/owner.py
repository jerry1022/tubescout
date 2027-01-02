"""Ephemeral, console-only owner reports."""

import csv
import json
from datetime import date
from pathlib import Path
from statistics import median

from tubescout.validate import validate_video_target


def studio_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []

        def column(*names):
            for name in headers:
                if name.strip().casefold() in names:
                    return name
            raise ValueError("Export the YouTube Studio video table with impressions CTR in percent.")

        vid = column("content", "video id", "內容", "影片 id", "コンテンツ")
        ctr = column(
            "impressions click-through rate (%)",
            "曝光點閱率 (%)",
            "曝光點閱率（%）",
            "曝光點擊率 (%)",
            "インプレッションのクリック率 (%)",
        )
        results = {}
        for row in reader:
            key = (row[vid] or "").strip()
            if not key or key.casefold() in ("total", "總計", "合計") or not row[ctr]:
                continue
            if validate_video_target(key).video_id != key:
                raise ValueError("Expected a video ID")
            value = float(row[ctr].strip().rstrip("%"))
            if not 0 <= value <= 100 or key in results:
                raise ValueError("Invalid or duplicate CTR")
            results[key] = value
        if not results:
            raise ValueError("No CTR rows")
        return results


def authorize(path, monetary=False, calendar_access=False, profile=None):
    try:
        from google.auth.transport.requests import AuthorizedSession
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise ValueError("Install tubescout[owner] for OAuth") from None
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8"))["installed"]
        desktop = {k: config[k] for k in ("client_id", "client_secret")}
        desktop.update(
            auth_uri="https://accounts.google.com/o/oauth2/v2/auth",
            token_uri="https://oauth2.googleapis.com/token",  # noqa: S106 - public OAuth endpoint
        )
        scopes = (
            ["https://www.googleapis.com/auth/calendar.events.owned"]
            if calendar_access
            else [
                "https://www.googleapis.com/auth/yt-analytics-monetary.readonly"
                if monetary
                else "https://www.googleapis.com/auth/yt-analytics.readonly",
                "https://www.googleapis.com/auth/youtube.readonly",
            ]
        )
        if profile:
            import keyring
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials

            key = json.dumps([desktop["client_id"], profile, scopes])
            saved = keyring.get_password("TubeScout", key)
            if saved:
                credentials = Credentials(
                    token=None,
                    refresh_token=saved,
                    client_id=desktop["client_id"],
                    client_secret=desktop["client_secret"],
                    token_uri=desktop["token_uri"],
                    scopes=scopes,
                )
                credentials.refresh(Request())
                if credentials.refresh_token and saved != credentials.refresh_token:
                    keyring.set_password("TubeScout", key, credentials.refresh_token)
                return AuthorizedSession(credentials)
        flow = InstalledAppFlow.from_client_config(
            {"installed": desktop},
            scopes=scopes,
            autogenerate_code_verifier=True,
        )
        credentials = flow.run_local_server(
            host="127.0.0.1",
            port=0,
            access_type="offline" if profile else "online",
            **({"prompt": "consent"} if profile else {}),
            timeout_seconds=180,
            authorization_prompt_message="Review requested Google permissions in your browser.",
        )
        if profile:
            if not credentials.refresh_token:
                raise ValueError("Missing refresh token")
            keyring.set_password("TubeScout", key, credentials.refresh_token)
        return AuthorizedSession(credentials)
    except Exception:
        raise ValueError("Google authorization failed. Check Desktop client configuration and consent.") from None


def reports(session, start, end, video=None):
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Invalid date range")
    base = dict(ids="channel==MINE", startDate=start, endDate=end)
    if video:
        video = validate_video_target(video).video_id
        base["filters"] = "video==" + video

    def query(dimensions, metrics, **options):
        try:
            response = session.get(
                "https://youtubeanalytics.googleapis.com/v2/reports",
                params=dict(base, metrics=metrics, **({"dimensions": dimensions} if dimensions else {}), **options),
                timeout=25,
                allow_redirects=False,
            )
            if response.status_code != 200:
                raise ValueError
            data = response.json()
            keys = [h["name"] for h in data["columnHeaders"]]
            return [dict(zip(keys, row, strict=True)) for row in data.get("rows", [])]
        except Exception:
            raise ValueError(f"Analytics unavailable for {dimensions}. Check consent, dates and ownership.") from None

    metrics = "views,averageViewDuration,averageViewPercentage"
    if video:
        performance = [dict(row, video=video) for row in query(None, metrics)]
    else:
        performance = query("video", metrics, sort="-views", maxResults=50)
    return dict(
        start=start,
        end=end,
        video=video,
        performance=performance,
        traffic=sorted(query("insightTrafficSourceType", "views"), key=lambda r: -r["views"]),
        retention=query("elapsedVideoTimeRatio", "audienceWatchRatio") if video else [],
    )


def advice(analytics, clicks):
    suggestions = []
    if len(clicks) > 1:
        mid = median(clicks.values())
        for key, value in sorted(clicks.items(), key=lambda x: x[1])[:3]:
            if value < mid:
                suggestions.append(
                    dict(video=key, test="Compare thumbnail and title variants", ctr_pct=value, studio_median_pct=mid)
                )
    rows = analytics.get("performance", [])
    if len(rows) > 1:
        mid = median(r["averageViewPercentage"] for r in rows)
        for row in rows:
            if row["averageViewPercentage"] < mid:
                suggestions.append(
                    dict(
                        video=row["video"],
                        test="Review the opening of this high-reach upload",
                        viewed_pct=row["averageViewPercentage"],
                        sample_median_pct=mid,
                    )
                )
                break
    curve = sorted(analytics.get("retention", []), key=lambda r: r["elapsedVideoTimeRatio"])
    if len(curve) > 1:
        drop, at = max(
            (a["audienceWatchRatio"] - b["audienceWatchRatio"], b["elapsedVideoTimeRatio"])
            for a, b in zip(curve, curve[1:], strict=False)
        )
        if drop > 0:
            suggestions.append(dict(test="Inspect transition at steepest drop", position=at, drop=round(drop, 4)))
    if analytics.get("traffic"):
        suggestions.append(
            dict(test="Tailor next experiment to leading traffic source", source=analytics["traffic"][0])
        )
    return suggestions
