from __future__ import annotations

import asyncio
from pathlib import Path

from fastmcp import Client

from tubescout.mcp_app import mcp


def _annotation_flag(annotations: object, snake: str, camel: str) -> bool | None:
    if hasattr(annotations, snake):
        return getattr(annotations, snake)
    return getattr(annotations, camel, None)


def test_mcp_tool_registration_and_execution(fake_engine, tmp_path: Path) -> None:
    async def _run() -> None:
        async with Client(mcp) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools}
            assert names == {
                "channel_stats",
                "search_videos",
                "compare_channels",
                "snapshot_channel",
                "weekly_report",
                "channel_outliers",
            }
            by_name = {tool.name: tool for tool in tools}
            for name in (
                "channel_stats",
                "search_videos",
                "compare_channels",
                "weekly_report",
                "channel_outliers",
            ):
                annotations = by_name[name].annotations
                assert annotations is not None
                assert _annotation_flag(annotations, "read_only_hint", "readOnlyHint") is True
                assert _annotation_flag(annotations, "idempotent_hint", "idempotentHint") is True
            snapshot_annotations = by_name["snapshot_channel"].annotations
            assert snapshot_annotations is not None
            assert _annotation_flag(snapshot_annotations, "read_only_hint", "readOnlyHint") is False

            stats = await client.call_tool("channel_stats", {"target": "@demo"})
            assert stats.data["handle"] == "@demo"
            assert stats.data["shorts_stats"]["median_views"] == 1000

            outliers = await client.call_tool("channel_outliers", {"target": "@demo"})
            assert outliers.data["outliers"][0]["outlier_score"] == 3.4

            search = await client.call_tool(
                "search_videos", {"query": "AI Shorts", "content_filter": "shorts"}
            )
            assert search.data[0]["content_type"] == "short"

            compared = await client.call_tool("compare_channels", {"targets": ["@demo", "@rival"]})
            assert len(compared.data) == 2

            db_path = str(tmp_path / "mcp.db")
            snap = await client.call_tool(
                "snapshot_channel", {"target": "@demo", "db_path": db_path}
            )
            assert snap.data["snapshot_id"] == 1

            report = await client.call_tool(
                "weekly_report", {"target": "@demo", "lang": "zh-TW", "db_path": db_path}
            )
            assert "每週頻道回顧" in report.data["markdown"]

    asyncio.run(_run())
