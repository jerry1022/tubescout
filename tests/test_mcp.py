from __future__ import annotations

import asyncio
from pathlib import Path

from fastmcp import Client

from tubescout.mcp_app import mcp


def _annotation_flag(annotations: object, snake: str, camel: str) -> bool | None:
    if hasattr(annotations, snake):
        return getattr(annotations, snake)
    return getattr(annotations, camel, None)


def test_mcp_tool_registration_and_execution(
    fake_engine, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("TUBESCOUT_DB", str(tmp_path / "mcp.db"))
    async def _run() -> None:
        async with Client(mcp) as client:
            tools = await client.list_tools()
            assert "creator_brief" in {p.name for p in await client.list_prompts()}
            names = {tool.name for tool in tools}
            assert names == {
                "thumbnail_history",
                "channel_watchlist",
                "creator_studio",
                "batch_radar",
                "opportunity_radar",
                "channel_stats",
                "search_videos",
                "compare_channels",
                "snapshot_channel",
                "weekly_report",
                "channel_outliers",
                "resolve_url",
                "video_details",
                "videos_batch",
                "video_transcript",
                "video_comments",
                "search_suggest",
                "hashtag_videos",
                "playlist_videos",
                "channel_live",
            }
            by_name = {tool.name: tool for tool in tools}
            for name in (
                "creator_studio",
                "batch_radar",
                "opportunity_radar",
                "channel_stats",
                "search_videos",
                "compare_channels",
                "weekly_report",
                "channel_outliers",
                "resolve_url",
                "video_details",
                "videos_batch",
                "video_transcript",
                "video_comments",
                "search_suggest",
                "hashtag_videos",
                "playlist_videos",
                "channel_live",
            ):
                annotations = by_name[name].annotations
                assert annotations is not None
                assert _annotation_flag(annotations, "read_only_hint", "readOnlyHint") is True
                assert _annotation_flag(annotations, "idempotent_hint", "idempotentHint") is True
            snapshot_annotations = by_name["snapshot_channel"].annotations
            assert snapshot_annotations is not None
            assert _annotation_flag(snapshot_annotations, "read_only_hint", "readOnlyHint") is False

            research = await client.call_tool("creator_studio", {"targets": ["@demo", "@rival"]})
            assert research.data["shorts"]["samples"] == 3
            saved = await client.call_tool("channel_watchlist", {"action": "add", "targets": ["@demo"]})
            assert saved.data["targets"] == ["@demo"]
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

            snapshot_schema = (
                getattr(by_name["snapshot_channel"], "input_schema", None)
                or getattr(by_name["snapshot_channel"], "inputSchema", None)
                or {}
            )
            report_schema = (
                getattr(by_name["weekly_report"], "input_schema", None)
                or getattr(by_name["weekly_report"], "inputSchema", None)
                or {}
            )
            snapshot_props = snapshot_schema.get("properties") or {}
            report_props = report_schema.get("properties") or {}
            assert "db_path" not in snapshot_props
            assert "db_path" not in report_props

            attacker_db = tmp_path / "attacker" / "escape.db"
            try:
                await client.call_tool(
                    "snapshot_channel", {"target": "@demo", "db_path": str(attacker_db)}
                )
            except Exception as extra_arg_error:  # noqa: BLE001 - extra MCP args may be rejected
                assert extra_arg_error is not None
            assert not attacker_db.exists()

            snap = await client.call_tool("snapshot_channel", {"target": "@demo"})
            cached = await client.call_tool("creator_studio", {"targets": ["@demo"], "offline": True})
            assert "@demo" in cached.data["snapshots"]
            assert snap.data["snapshot_id"] == 1
            assert (tmp_path / "mcp.db").exists()

            report = await client.call_tool("weekly_report", {"target": "@demo", "lang": "zh-TW"})
            assert "每週頻道回顧" in report.data["markdown"]

            resolved = await client.call_tool("resolve_url", {"url": "dQw4w9wgGcQ"})
            assert resolved.data["video_id"] == "dQw4w9wgGcQ"

            details = await client.call_tool("video_details", {"video_id": "https://youtu.be/dQw4w9wgGcQ"})
            assert details.data["video_id"] == "dQw4w9wgGcQ"
            assert details.data["view_count"] == 5000

            batch = await client.call_tool(
                "videos_batch", {"ids": ["dQw4w9wgGcQ", "https://www.youtube.com/shorts/short000001"]}
            )
            assert len(batch.data) == 2
            assert batch.data[1]["is_short"] is True

            transcript = await client.call_tool(
                "video_transcript", {"video_id": "dQw4w9wgGcQ", "lang": "zh-TW"}
            )
            assert transcript.data["language"] == "zh-TW"
            assert transcript.data["segments"]

            comments = await client.call_tool("video_comments", {"video_id": "dQw4w9wgGcQ"})
            assert comments.data["viewer_questions"]
            assert any("怎麼" in item["text"] for item in comments.data["viewer_questions"])

            suggest = await client.call_tool(
                "search_suggest", {"query": "AI Shorts", "lang": "zh-TW", "region": "TW"}
            )
            assert suggest.data["suggestions"]

            hashtag_schema = (
                getattr(by_name["hashtag_videos"], "input_schema", None)
                or getattr(by_name["hashtag_videos"], "inputSchema", None)
                or {}
            )
            hashtag_props = hashtag_schema.get("properties") or {}
            assert "db_path" not in hashtag_props
            assert "path" not in hashtag_props

            hashtag = await client.call_tool(
                "hashtag_videos", {"tag": "#AI", "limit": 10, "sort": "outlier"}
            )
            assert hashtag.data["hashtag"] == "AI"
            assert hashtag.data["videos"]
            assert hashtag.data["summary"]["shorts_count"] >= 1
            assert hashtag.data["co_hashtags"]

            playlist_schema = (
                getattr(by_name["playlist_videos"], "input_schema", None)
                or getattr(by_name["playlist_videos"], "inputSchema", None)
                or {}
            )
            playlist_props = playlist_schema.get("properties") or {}
            assert "db_path" not in playlist_props
            assert "path" not in playlist_props
            assert "db" not in playlist_props

            playlist = await client.call_tool(
                "playlist_videos", {"target": "PLdemoPlaylist01", "limit": 10}
            )
            assert playlist.data["playlist_id"] == "PLdemoPlaylist01"
            assert playlist.data["videos"]
            assert playlist.data["videos"][0]["position"] == 1
            assert playlist.data["sequence_insight"]["trend"] in {
                "declining",
                "rising",
                "flat",
                "insufficient",
            }

            live_schema = (
                getattr(by_name["channel_live"], "input_schema", None)
                or getattr(by_name["channel_live"], "inputSchema", None)
                or {}
            )
            live_props = live_schema.get("properties") or {}
            assert "db_path" not in live_props
            assert "path" not in live_props
            assert "db" not in live_props

            live = await client.call_tool("channel_live", {"target": "@demo", "limit": 10, "tz": "UTC"})
            assert live.data["handle"] == "@demo"
            assert live.data["streams"]
            assert live.data["summary"]["past_live_count"] >= 1
            assert "concurrent_viewers" not in live.data
            assert all("concurrent_view_count" not in item for item in live.data["streams"])

    asyncio.run(_run())
