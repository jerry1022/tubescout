# Changelog

All notable changes to TubeScout are documented in this file.

## 5.0.0

- Add a mobile creator workspace with incremental sample sync, planning, retention alignment, title trials, 3D exploration and annual exports.
- Cut captioned Shorts from owned media, draft screenplays locally and extend scheduled reports with Ollama and SQLite backups.
- Add opt-in owner credential refresh, SRT comma support and Chromium extension and offline UI tests.

## [4.0.0] - 2027-01-01

- Orchestrate eight creative roles with provenance, local memory and printable production plans

## [3.9.0] - 2027-01-01

- Build collaborative production boards, calendar export, annual KPIs and recurring slide reports

## [3.8.0] - 2027-01-01

- Store sourced research, preferences and published topics with local vector search

## [3.7.0] - 2027-01-01

- Ship a local-first Chrome companion with saved ideas and two-video comparisons

## [3.6.0] - 2027-01-01

- Create commercial scenarios, sponsor graphs, PDF kits and separate owner revenue reports

## [3.5.0] - 2027-01-01

- Map regional charts, local translations, first sightings and Trends CSV data

## [3.4.0] - 2027-01-01

- Persist issued predictions and compare calibrated accuracy and drift

## [3.3.0] - 2027-01-01

- Compare phone-scale thumbnail versions, OCR, visual focus and detected objects

## [3.2.0] - 2027-01-01

- Analyze chapters, openings, pacing, repetition and searchable transcript moments

## [3.1.0] - 2027-01-01

- Track public live schedules, possible clashes, alerts and replay growth

### Added

- CLI command: `live` for public channel live stream and premiere analytics (`--limit` default 12, max 50, `--tz` default UTC, `--json` / `--markdown`, `--lang en|zh-TW`)
- FastMCP tool: `channel_live` with the same public sample; annotated `readOnlyHint` and `idempotentHint`
- Classifies each public `/streams` item as upcoming, live now, past live, or unknown from `live_status` / `was_live` / `release_timestamp`
- Reports views, duration, scheduled or published time, past-stream median views versus regular uploads when the videos tab is available, Outlier Scores against the past-stream median, and best weekday/hour in the requested timezone

### Security

- Live lookup reuses the existing channel allowlist for `@handles`, UC IDs, and HTTPS YouTube channel URLs; video IDs and other hosts are rejected before in-process `yt-dlp` extraction
- `--tz` / MCP `tz` accepts only IANA timezone names
- MCP `channel_live` is read-only and does not accept filesystem or database paths
- Concurrent viewer counts and chat stats are omitted because they are not public through this path

## [3.0.0] - 2026-12-31

- Deliver a daily creator agent, printable brief, MCP guidance and optional local generation

## [2.7.0] - 2026-12-31

- Add workspace sync, PostgreSQL replication, Redis caching, recovery and live diagnostics

## [2.6.0] - 2026-12-31

- Track creative experiments with age-matched controls, CTR intervals and repeat winners

## [2.5.0] - 2026-12-31

- Group cross-video feedback into weekly sentiment, requests and FAQ episode briefs

## [2.4.0] - 2026-12-31

- Report weekly rival changes, observed edit effects, sponsorships and synchronized topics

## [2.3.0] - 2026-12-31

- Visualize channel history with a rotating topic galaxy, replay, heatmap and flow dashboard

## [2.2.0] - 2026-12-31

- Add strategy copilot, channel diagnostics, upload scenarios and content calendars

## [2.1.0] - 2026-12-31

- Forecast seven-day views with rolling backtests, revival and supply signals

## [2.0.0] - 2026-12-29

- Introduce private owner analytics, Studio CTR comparisons and scheduled intelligence briefs

## [1.6.0] - 2026-12-29

- Add official channel imports, verified retention backups and package publishing workflows

## [1.5.0] - 2026-12-29

- Ship a trilingual installable dashboard, research API, durable jobs and batch MCP

## [1.4.0] - 2026-12-29

- Explore channel networks, rival recommendations and question demand

## [1.3.0] - 2026-12-29

- Add creator lab, breakout comparisons, series drafts and timed clip suggestions

## [1.2.0] - 2026-12-29

- Map weekly topic diffusion and multilingual opportunities

## [1.1.0] - 2026-12-29

- Track launch curves, small-channel breakouts and video battles

## [1.0.0] - 2026-12-29

- Export multi-channel reports as CSV or five-sheet Excel workbooks. Includes the dashboard, monitoring, thumbnail and creator tools introduced since 0.5.0, plus automated GitHub releases.

## [0.9.0] - 2026-12-29

- Launch a local dashboard, run scheduled watchlist updates and opt into Telegram or Discord notifications. Includes Docker Compose.

## [0.8.0] - 2026-12-29

- Add public thumbnail measurements, change history, brightness comparisons and title edit timelines.

## [0.7.0] - 2026-12-29

- Rank opportunities using viewer demand, competitor performance, suggestions and growth. Analyze opening captions and sentiment, then use the creator_brief MCP prompt for production plans.

## [0.6.0] - 2026-12-29

- Track breakouts, revivals, topic trends and engagement across channels. Reuse recent watchlist snapshots with --ttl.

### Added

- CLI command: `playlist` for public YouTube playlist analytics (`--limit` default 50, max 200, `--json` / `--markdown`, `--lang en|zh-TW`)
- FastMCP tool: `playlist_videos` with the same public sample; annotated `readOnlyHint` and `idempotentHint`
- Playlist title, owner, public item count when available, per-video position/title/URL/duration/views/Short flag, Shorts vs long-form medians, Outlier Scores, total runtime, and a sequence insight labelled as a public-data estimate

### Security

- Playlist input accepts only allowlisted IDs (`PL`/`UU`/`OL`/`FL`/`RD`/`LL` plus URL-safe characters and length bounds) or HTTPS YouTube / YouTube Music URLs with a single `list=` ID
- Other hosts, credentials, non-HTTPS schemes, encoded hosts, and overlong IDs are rejected before in-process `yt-dlp` extraction
- MCP `playlist_videos` does not accept filesystem or database paths

## [0.5.0] - 2026-12-25

### Creator research

- Compare title patterns, weekday performance and rival topic gaps with `tubescout studio @owner @rival --html > studio.html`. The Traditional Chinese board lets you filter videos, shortlist ideas and export a text plan.
- Use `--offline` to read each channel's latest saved snapshot without contacting YouTube. Check the individual capture times before comparing channels.
- Use the new MCP tools `creator_studio` and `channel_watchlist`.

### Tracking and replay

- Build a local watchlist with `tubescout watch add @owner @rival`. Run `tubescout watch run` to refresh it and save snapshots.
- Use `tubescout replay @owner > replay.html` to explore changes in video rankings over time. Daily rates need two observations at least an hour apart. Changes in rates need three.
- The release includes the growth dashboard, weekly snapshot improvements and viewer idea rankings introduced in the v0.4.0 milestone.

Reports use public samples. Title matches and weekday medians are descriptive and do not establish causation.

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
