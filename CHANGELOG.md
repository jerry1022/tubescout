# Changelog

All notable changes to TubeScout are documented in this file.

## [0.1.0] - 2026-12-21

### Added

- CLI commands: `channel`, `outlier`, `search`, `compare`, `snapshot`, `report`, and `mcp`
- FastMCP stdio tools: `channel_stats`, `search_videos`, `compare_channels`, `snapshot_channel`, `weekly_report`, `channel_outliers`
- Zero-key public metadata engine using in-process `yt-dlp`
- Optional YouTube Data API v3 BYOK lookup via `YOUTUBE_API_KEY`
- Shorts vs long-form separation, medians, Outlier Scores, and local SQLite snapshots with deltas
- English and Traditional Chinese (`zh-TW`) weekly Markdown reports
- Strict YouTube target validation, parameterized SQLite, CI, and CodeQL workflows
