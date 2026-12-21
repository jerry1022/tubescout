"""FastMCP stdio server exposing TubeScout read-only analytics tools."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP
from mcp.types import ToolAnnotations

from tubescout.formatters import channel_payload, render_weekly_report
from tubescout.service import (
    channel_outliers as channel_outliers_service,
)
from tubescout.service import (
    channel_stats as channel_stats_service,
)
from tubescout.service import (
    compare_channels as compare_channels_service,
)
from tubescout.service import (
    search_videos as search_videos_service,
)
from tubescout.service import (
    snapshot_channel as snapshot_channel_service,
)
from tubescout.service import (
    weekly_report as weekly_report_service,
)

mcp = FastMCP(
    "TubeScout",
    instructions=(
        "Public YouTube and Shorts competitor analytics. "
        "No API key is required. Tools read public metadata only."
    ),
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=True)
SNAPSHOT_WRITE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=True,
)


@mcp.tool(annotations=READ_ONLY)
def channel_stats(target: str, limit: int = 12) -> dict[str, Any]:
    """Fetch public channel info, recent Shorts vs long-form videos, and medians."""
    return channel_payload(channel_stats_service(target, limit=limit))


@mcp.tool(annotations=READ_ONLY)
def search_videos(
    query: str,
    limit: int = 10,
    lang: str | None = None,
    region: str | None = None,
    content_filter: str = "all",
    sort: str = "views",
) -> list[dict[str, Any]]:
    """Search public YouTube videos by keyword with optional language, region, and sort."""
    videos = search_videos_service(
        query,
        limit=limit,
        lang=lang,
        region=region,
        content_filter=content_filter,
        sort=sort,
    )
    return [video.to_dict() for video in videos]


@mcp.tool(annotations=READ_ONLY)
def compare_channels(targets: list[str], limit: int = 12) -> list[dict[str, Any]]:
    """Compare 2 to 6 public channels: Shorts vs long-form medians, cadence, and breakouts."""
    return [channel_payload(channel) for channel in compare_channels_service(targets, limit=limit)]


@mcp.tool(annotations=SNAPSHOT_WRITE)
def snapshot_channel(target: str, limit: int = 12, db_path: str | None = None) -> dict[str, Any]:
    """Save public channel metrics to local SQLite and return growth versus the previous snapshot."""
    return snapshot_channel_service(target, limit=limit, db_path=db_path).to_dict()


@mcp.tool(annotations=READ_ONLY)
def weekly_report(
    target: str,
    lang: str = "en",
    limit: int = 12,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Generate a weekly channel review with Shorts vs long-form stats, deltas, and outliers."""
    payload = weekly_report_service(target, lang=lang, limit=limit, db_path=db_path)
    markdown = render_weekly_report(
        payload["channel"], lang=payload["lang"], snapshot=payload["snapshot"]
    )
    snapshot = payload["snapshot"]
    return {
        "lang": payload["lang"],
        "markdown": markdown,
        "channel": channel_payload(payload["channel"]),
        "snapshot": snapshot.to_dict() if snapshot else None,
    }


@mcp.tool(annotations=READ_ONLY)
def channel_outliers(target: str, limit: int = 12, top: int = 10) -> dict[str, Any]:
    """Calculate Outlier Scores (views / content-type median) to surface breakout videos."""
    return channel_outliers_service(target, limit=limit, top=top)


def run_stdio() -> None:
    mcp.run(transport="stdio")
