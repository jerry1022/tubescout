# Changelog

All notable changes to TubeScout are documented in this file.

## [0.4.0] - 2026-12-25

### Added

- Explore growth with a sortable, offline dashboard. Run `tubescout report @handle --html > radar.html` and open the file locally. Add `--lang zh-TW` for Traditional Chinese.
- Rank recurring viewer questions by frequency and likes with `tubescout comments VIDEO_ID --ideas`.
- Read daily view changes in weekly reports and access the new `growth` and `ideas` fields from MCP.

### Changed

- Weekly reports compare against the snapshot closest to seven days ago. The interval may vary. Save daily snapshots with `tubescout snapshot @handle`. Rates require comparable counts at least an hour apart.
- Channel comparisons fetch up to three channels concurrently. Batch video requests reuse results for duplicate IDs while preserving input order.

### Fixed

- Missing engagement counts are distinguished from videos absent in the comparison snapshot.
- Saving a database preserves permissions on existing parent directories.

## [0.3.0] - 2026-12-22

### Added

- CLI command: `hashtag` for public YouTube hashtag feeds (`--limit`, `--shorts` / `--long`, `--sort recent|views|outlier`, `--json` / `--markdown`)
- FastMCP tool: `hashtag_videos` with the same filters; annotated `readOnlyHint` and `idempotentHint`
- Per-video public fields plus summary counts, Shorts vs long-form median views, Outlier Scores, and top co-occurring hashtags from available titles and descriptions
- English and Traditional Chinese (`zh-TW`) Markdown for hashtag results

### Security

- Hashtag input accepts only letters, digits, and underscores after an optional leading `#`; URLs, paths, spaces, and overlong tags are rejected
- Hashtag fetches are built only as `https://www.youtube.com/hashtag/<urlencoded tag>` and re-validated before in-process `yt-dlp` extraction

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
