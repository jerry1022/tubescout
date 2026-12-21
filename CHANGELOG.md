# Changelog

All notable changes to TubeScout are documented in this file.

## [0.2.0] - 2026-12-21

### Added

- CLI commands: `resolve`, `video`, `transcript`, `comments`, and `suggest`
- FastMCP tools: `resolve_url`, `video_details`, `videos_batch`, `video_transcript`, `video_comments`, `search_suggest`
- Public video details for 1–50 IDs or URLs, including views, likes, comments, duration, upload date, channel info, tags, categories, and Short flag
- Caption fetching through `yt-dlp` subtitle metadata, with VTT / JSON3 / SRV parsing
- Comment listing with heuristic viewer-question extraction in English and Chinese
- Zero-key YouTube autocomplete suggestions from the public Google/YouTube suggest endpoint

### Security

- Caption and suggest HTTP fetches are HTTPS-only and pinned to YouTube/Google hosts, including redirect re-validation
- MCP `snapshot_channel` and `weekly_report` no longer accept a client-supplied `db_path`; they use `TUBESCOUT_DB` or `~/.tubescout/tubescout.db`. Local CLI `--db` is unchanged

## [0.1.0] - 2026-12-21

### Added

- CLI commands: `channel`, `outlier`, `search`, `compare`, `snapshot`, `report`, and `mcp`
- FastMCP stdio tools: `channel_stats`, `search_videos`, `compare_channels`, `snapshot_channel`, `weekly_report`, `channel_outliers`
- Zero-key public metadata engine using in-process `yt-dlp`
- Optional YouTube Data API v3 BYOK lookup via `YOUTUBE_API_KEY`
- Shorts vs long-form separation, medians, Outlier Scores, and local SQLite snapshots with deltas
- English and Traditional Chinese (`zh-TW`) weekly Markdown reports
- Strict YouTube target validation, parameterized SQLite, CI, and CodeQL workflows
