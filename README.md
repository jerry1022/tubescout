# TubeScout

Zero-API-key, zero-paid-credit YouTube and Shorts competitor analytics for creators and developers.

TubeScout is a Python CLI and MCP server. It reads **public** channel and video metadata with [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) in-process, stores optional local snapshots in SQLite, and can run as a FastMCP stdio server. No YouTube Data API key is required.

繁體中文（台灣）說明見 [README.zh-TW.md](README.zh-TW.md).

## Creator workspace 5.0

Run `tubescout serve` and open http://127.0.0.1:8787/creator. Start with the labeled synthetic demo or follow channels in /app and collect snapshots over time. Sync pages through new SQLite records by ID. Reload after pruning or restoring data. The first visit requires the server. Offline mode caches the application shell and demo only. Brand labels, assignments and title trials live in this browser profile and are independent of board permissions.

- Compare latest observed view rates, changes in rank and title edits. A rate uses the last two distinct sample times. Samples vary across channels, new observations may be old uploads, and past videos may have dropped out of the latest sample. Replay sums last-known cumulative views. Wrapped measures first-to-last sampled view changes in a UTC year and exports PNG or silent WebM where supported.
- Use Ctrl/Cmd+K for sections and simple Chinese ranking queries. Matching uses local titles and channel names. A region keyword cannot establish geography. The rotating network projects up to 18 channels in 3D and links overlapping title tokens.
- Import JSON from `tubescout lab @demo --idea travel --video VIDEO_ID` to compare opening styles and previously captured thumbnail metrics. Compare old videos against similar formats and record a new title baseline after making edits on YouTube. These are observational comparisons. Try a weekly cadence in the 30-day calendar, compare 90-day view scenarios and edit storyboards.
- Paste one comment per line for keyword clustering. Use local image files for desktop, phone and search comparisons. Load a single-video `owner` JSON report, matching SRT/VTT and true duration for a retention map. These files stay in the tab.

```bash
tubescout shorts owned.mp4 captions.srt cuts --count 2
tubescout screenplay "City walks" llama3.2 --minutes 5
tubescout daily --refresh --at 00:00 --backup ./private --model llama3.2
tubescout vault ./before.db
tubescout vault ./before.db --restore
```

Use trusted local media you have rights to. Install FFmpeg with libass, libx264 and appropriate fonts on the host. Shorts center-crops 15–60s candidates to 720×1280, burns captions and preserves available audio. Existing output files are never overwritten. Check framing and cuts. Optional `--model NAME` lets local Ollama choose the first clip from caption excerpts. Screenplay and AI daily summaries require a running local Ollama and installed model. Omit the daily model for JSON. Keep the daily process running for UTC schedules. Backups accumulate until manually removed. Stop all writers before restoring a trusted plain SQLite vault. The old DB is backed up alongside it before replacement. Protect these copies like the live database.

## First project

For a first project, install from this checkout and replace the example channel with one you follow.

```bash
python -m pip install ".[creative]"
tubescout watch add @demo
tubescout watch run
tubescout crew @demo --request "Travel photography" --html next-week.html
tubescout serve
```

The local dashboard is at http://127.0.0.1:8787/app. The CLI works without paid models. Some features require system OCR, an installed local model, a public API key or explicit owner consent. See the command notes below.

## Why TubeScout

- Works out of the box with `uvx` — no OAuth, no paid credits
- Separates **Shorts** from **long-form** and reports medians for each
- Ranks **Outlier Scores** (`views / median for that content type`, e.g. `3.4x`)
- Weekly Markdown reviews in English or Traditional Chinese (`zh-TW`)
- Video details, batch lookup, canonical URL resolve, transcripts, comments, YouTube autocomplete, public hashtag feeds, public playlist analytics, and public live stream / premiere analytics
- Viewer-question extraction from public comments in English and Chinese
- Optional bring-your-own `YOUTUBE_API_KEY` for faster batch stats; never required

## Quickstart

```bash
# From this repository (until a PyPI release exists)
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout --help

# Local checkout
uvx --from . tubescout channel @YouTube
```

Python 3.10+ is required.

## CLI

```bash
# Channel overview: Shorts vs long-form, views, likes, comments, duration, date, URL, medians
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout channel @handle

# Breakout videos by Outlier Score
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout outlier @handle
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout channel @handle --outlier

# Keyword search with Taiwan-friendly language/region filters
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout search "AI Shorts" --shorts --lang zh-TW --region TW --sort outlier --limit 10

# Compare 2–6 public channels
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout compare @channelA @channelB @channelC

# Save a local snapshot and show growth versus the previous one
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout snapshot @handle

# Weekly Markdown review (default English; `--lang zh-TW` for Traditional Chinese)
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout snapshot @handle
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout report @handle --lang zh-TW

# Resolve a URL or 11-character ID, then fetch public video details (1–50 targets)
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout resolve "https://youtu.be/dQw4w9wgGcQ"
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout video dQw4w9wgGcQ --json
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout video dQw4w9wgGcQ aqz-KE-bpKQ --markdown

# Public captions, comments plus viewer questions, and YouTube autocomplete
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout transcript dQw4w9wgGcQ --lang zh-TW --kind any --format timestamps
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout comments dQw4w9wgGcQ --limit 30 --sort top --questions-only
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout suggest "AI Shorts" --lang zh-TW --region TW

# Public hashtag feed sample: Shorts vs long-form, medians, outliers, co-occurring tags
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout hashtag "#AI" --limit 30 --sort outlier
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout hashtag ai台灣 --shorts --markdown --lang zh-TW

# Public playlist analytics: order, Shorts vs long-form, medians, outliers, runtime, sequence insight
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout playlist "https://www.youtube.com/playlist?list=PLdemoPlaylist01" --limit 50
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout playlist PLdemoPlaylist01 --json --lang zh-TW

# Public live streams and premieres: upcoming / live now / past live, medians, outliers, weekday and hour
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout live @handle --limit 12 --tz UTC
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout live @handle --markdown --lang zh-TW --tz Asia/Taipei
```

Most commands accept `--json` or `--markdown` so humans and scripts can share the same data. `report` defaults to Markdown; pass `--json` for structured output. `transcript` uses `--format text|timestamps|json`.

Snapshots default to `~/.tubescout/tubescout.db`. Override the local CLI path with `--db` or `TUBESCOUT_DB`. MCP snapshot and weekly-report tools ignore client-supplied filesystem paths and use only `TUBESCOUT_DB` or the default database.

### Optional YouTube Data API key

If `YOUTUBE_API_KEY` is set, TubeScout may use the free YouTube Data API v3 for faster batch video stats. The key is never required, never written to SQLite, and never printed in command output.

## MCP server

```bash
uvx --from git+https://github.com/jerry1022/tubescout.git tubescout mcp
```

The server uses stdio and exposes:

| Tool | Purpose |
| --- | --- |
| `channel_stats` | Public channel info, Shorts vs long-form, medians |
| `search_videos` | Keyword search with filters and sort |
| `compare_channels` | Side-by-side comparison of 2–6 channels |
| `snapshot_channel` | Local SQLite snapshot and growth deltas |
| `weekly_report` | Weekly review Markdown plus structured data |
| `channel_outliers` | Outlier Scores for recent videos |
| `resolve_url` | Canonical URL plus video or channel identifiers |
| `video_details` | Public stats, tags, categories, and Short flag for one video |
| `videos_batch` | Public details for 1–50 videos |
| `video_transcript` | Public captions parsed into text and timestamped segments |
| `video_comments` | Public comments plus extracted viewer questions |
| `search_suggest` | YouTube autocomplete keyword suggestions |
| `hashtag_videos` | Public hashtag feed sample with Shorts split, outliers, and co-hashtags |
| `playlist_videos` | Public playlist sample with order, medians, outliers, runtime, and sequence insight |
| `channel_live` | Public channel live streams and premieres: status, views, medians, outliers, and weekday/hour ranks |

Read-only tools are annotated `readOnlyHint` and `idempotentHint`. `snapshot_channel` writes only to the configured local SQLite file (`TUBESCOUT_DB` or `~/.tubescout/tubescout.db`). MCP tools do not accept a `db_path` argument.

### Claude Desktop

```json
{
  "mcpServers": {
    "tubescout": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
    }
  }
}
```

### Cursor

`.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "tubescout": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
    }
  }
}
```

### Codex

`~/.codex/config.toml`:

```toml
[mcp_servers.tubescout]
command = "uvx"
args = ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
```

### Grok Bot

```json
{
  "mcpServers": {
    "tubescout": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/jerry1022/tubescout.git", "tubescout", "mcp"]
    }
  }
}
```

## Honest Limitations

TubeScout only sees **public** metadata.

- Public analysis has no private Studio data. Owners can import CTR from CSV and explicitly authorize Analytics for traffic, single-video retention or separate monetary reports. Shorts viewed-vs-swiped is not inferred.
- Counts can lag, be rounded, or disappear when a video is private or region-blocked.
- Shorts vs long-form uses the channel Shorts/Videos tabs when available, then URL and duration heuristics (Shorts are currently up to 3 minutes). Edge cases exist.
- Search Outlier Scores are relative to the **result set** median for that content type, not each video's full channel history.
- Public extraction depends on `yt-dlp`. When YouTube changes, upgrade `yt-dlp`.
- Some networks and datacenter IPs trigger YouTube bot checks. Channel tabs may still list videos while per-video like/comment counts are missing. TubeScout then fills public view counts and dates from the channel RSS feed when available. An optional `YOUTUBE_API_KEY` restores fuller batch stats.
- Snapshot deltas need at least one saved snapshot; the first snapshot has nothing to compare against.
- Transcripts depend on public caption tracks. Auto-generated captions can be missing, delayed, or blocked for some videos, languages, or datacenter IPs.
- Comment extraction depends on public comment availability. Disabled comments, age gates, and datacenter IP checks can return fewer comments or none. Viewer-question extraction is heuristic, not a language model.
- Autocomplete suggestions come from YouTube's public suggest endpoint and can vary by language, region, and time.
- Hashtag feeds (`/hashtag/<tag>`) are YouTube's **public, partial, ranking-ordered sample**. They are not a complete catalog of every video that used the tag, and they are not private analytics.
- Playlist analytics read **public** playlist pages only. Private or unlisted playlists cannot be opened. Hidden or missing view counts stay blank. Sequence notes (which positions have more views, whether later items have lower median views) are public-data estimates, not YouTube Studio retention, traffic sources, or playlist CTR.
- Live stream and premiere analytics read the channel's **public** `/streams` tab. Each item is classified as upcoming, live now, past live, or unknown from public `live_status` / `was_live` / `release_timestamp` fields. Concurrent viewer counts, live chat, Super Chat, and YouTube Studio live metrics are **not** public through this path and are never invented.
- TubeScout is not affiliated with YouTube or Google.

## Development

```bash
uv sync --extra dev
uv run ruff check src tests
uv run pytest
uv build
```

## Security

See [SECURITY.md](SECURITY.md). TubeScout validates YouTube targets before extraction, pins caption and suggest fetches to HTTPS YouTube/Google hosts, uses parameterized SQLite, and never shells out to `yt-dlp`.

## License

MIT. See [LICENSE](LICENSE).

## Growth radar and viewer ideas

```bash
uv run tubescout snapshot @handle
# Wait at least an hour before reporting. Daily snapshots are recommended.
uv run tubescout report @handle --html > radar.html
uv run tubescout comments dQw4w9wgGcQ --ideas --limit 100
```

Reports use the snapshot closest to seven days ago. The actual interval can be shorter or longer.
Views/day divides the observed change by elapsed days and requires two counts at least one hour apart.
A first observation in the sample does not establish a publication date. Filter by format and sort by column
offline in the HTML file. Video links require internet access.

Ideas rank sampled questions by frequency, then known likes, after normalizing Unicode width, case,
whitespace and common trailing punctuation. Different wording stays separate.
MCP weekly_report includes growth and video_comments includes ideas.

## Offline growth replay

```bash
uv run tubescout replay @handle > replay.html
uv run tubescout replay @handle --limit 60 --json
```

Use a saved handle or UC ID. Replay selects snapshots at least one hour apart, working backwards
through the latest 30 records by default. Play or scrub the timeline and filter by format.
The Traditional Chinese dashboard ranks total views, views gained per day across two observations,
or the difference between consecutive daily rates across three observations. Missing counts stay
unranked. The HTML contains the sampled titles, IDs and view history. Review it before sharing.

## Creator research and persistent watchlist

```bash
uv run tubescout studio @mychannel @rival1 @rival2 --limit 30 --json
uv run tubescout watch add @mychannel @rival1 @rival2
uv run tubescout watch list
uv run tubescout watch run --limit 30
uv run tubescout watch remove @rival2
```

The first channel is the owner. Up to five rivals may follow. Both commands support JSON and
Traditional Chinese text. Each manual run saves snapshots to the configured SQLite database.
Removing a target preserves history. Partial failures return exit code 1 with successful updates.
Owner failure skips the comparative report. MCP exposes `creator_studio` and `channel_watchlist`.

Shorts and long videos are analyzed separately. ISO weekday rankings require two dated samples
per eligible day. Compare median views with and without digits, question marks and repeated
title terms. Topic gaps are words or Chinese 2–4 character fragments absent from the owner's
sample and present on a rival video reaching twice its format median (positive median, at least
three observed counts). Sampled titles cannot establish full topic coverage. Lifetime views
are affected by video age and do not establish a causal advantage for a title or weekday.

## Interactive studio board

```bash
uv run tubescout studio @mychannel @rival --html > studio.html
uv run tubescout studio @mychannel @rival --offline --html > saved.html
```

Offline mode reads each channel's latest snapshot, reports individual capture times and fails without
network fallback if any channel is missing. Use --db to choose an existing local database.
The creator_studio MCP tool accepts offline=true. The Traditional Chinese HTML board groups topic
clues by source video. Search titles, compare weekdays and title features, shortlist ideas across
formats and edit notes. Export the text plan before closing the page. Selections are in memory only.
Review embedded channel and video data before sharing the file.

## Growth monitoring
Run `tubescout watch run --ttl 3600` to reuse recent channel snapshots without duplicating observations.
The cache can only return videos already saved. Refreshes are paced and retry transient 429/503/timeouts twice.
Use `tubescout radar @owner @rival --floor 100` or MCP batch_radar to compare channels.
A breakout requires twice the previous daily gain and at least the floor. A revival follows a drop of at
least half from an earlier high. Coverage is the percentage of current videos with comparable counts.
Engagement is the median of (likes + comments) / views. First seen means new to the sampled history.

## Opportunity radar
`tubescout ideas @owner @rival --video VIDEO_ID --query photography` returns evidence and scores.
Pass up to five --video examples. --offline uses only saved channels and excludes online examples.
Scores add up to 40 points for relative views, 15 for repeated terms, 15 for rising sampled terms,
20 for viewer questions and 10 for suggestion matches. Missing evidence earns zero. Hook analysis
uses captions starting before second three, including whole overlapping segments. Sentiment uses
simple English and Chinese markers, not a trained classifier. The MCP creator_brief prompt lets
your client model generate plans. --prompt prints that input without contacting an AI provider.
Review the sampled comments and titles before sharing them with an external model.

## Visual history
Run `tubescout thumbnails VIDEO_ID` or `tubescout thumbnails @owner --channel --limit 5` after saving a snapshot.
MCP thumbnail_history has the same modes. Repeat to record changes. Only derived features and a normalized
pixel hash are saved. The latest twelve distinct consecutive captures are displayed. CDN re-encoding can
look like an edit. Center edge share is a composition proxy. Bright/dark comparisons use a luminance cutoff
of 128 and previously sampled views. Radar reports before/during/after rates for observed title edits.

## Dashboard and monitoring
Use `tubescout serve` at http://127.0.0.1:8787 or `docker compose up --build`.
Keep this single-user service on loopback. It has no user authentication. Add channels, refresh
snapshots, review alerts, filter by lifecycle and open the studio or replay. Dashboard snapshots and
the CLI share TUBESCOUT_DB. For Docker, the named volume holds the database.
After adding channels, `docker compose --profile monitor up -d` starts hourly refreshes.
Run `tubescout monitor --interval 3600 --visual` in a supervisor for optional thumbnail monitoring
(three per format). Without --interval the command runs once. The default cache TTL is 3600 seconds.
Alerts need at least two snapshots spaced an hour apart. First appearance is not proof of upload.

Notifications are disabled by default. Set TUBESCOUT_TELEGRAM_TOKEN and TUBESCOUT_TELEGRAM_CHAT,
or TUBESCOUT_DISCORD_WEBHOOK, in the process environment. Add --notify telegram or --notify discord
only when ready to send sampled titles, IDs and channel names. One message per destination per cycle,
up to six events, with a 24-hour cooldown per destination/channel/video/event after successful delivery.
Changing the chat within the same destination type does not reset the cooldown.

## 1.0 exports and releases
Use `tubescout export @owner @rival -o report.xlsx` or the dashboard download links.
CSV contains videos only. Excel includes channels, videos, trends, observed edits and issues.
The CLI refuses to overwrite a file. The Release workflow validates stable version tags against
pyproject.toml and main ancestry, runs lint and tests, builds distributions and publishes a
GitHub Release with checksums. It does not publish to PyPI.

### Viral discovery

Run `tubescout discovery @demo @rival` on saved snapshots. Repeat `--video ID` for a battle. Hits require at least one view per subscriber and twice the same-format median. Launch points show the closest observation within 25% of age (maximum two hours), from up to 500 snapshots. Hourly change uses the last two known counts.

Run `tubescout heatmap @demo @rival` for eight Monday-based publication weeks ending at the newest sampled upload. Spreading requires growth to two or more channels. Gaps flag rising Latin/kana-title counts (two weeks vs preceding two, minimum two uploads) with at most one recent Han-only title. Mixed scripts, incomplete weeks and limited samples can mislead. The Python topics function accepts extra aliases by subject.

Use \`tubescout lab @demo --idea "Travel" --video VIDEO_ID\` for historical comparisons, title drafts and script cues. Omit video to stay offline. Capture thumbnails first for image measurements. Clips are caption-based candidates. The MCP creator_lab prompt sends the selected evidence to your client model for original drafting. Review factual claims before use.

Run `tubescout universe @demo @rival --html map.html`. Larger circles mean more subscribers. Green and orange show positive and negative sampled hourly growth, grey is flat or unknown. Similar title vocabularies attract. Select a circle to explore videos. Optional `--query` suggests other channels and `--video` counts question terms divided by one plus matching titles.

### Research app

Open /app on the local dashboard for the installable Chinese, English and Japanese workspace. Only the shell is available offline. The original dashboard and raw research fields retain their original languages. Run a single server process per database. Pending jobs resume on startup with up to three attempts per channel. GET /api/v1/{summary,topics,discovery,network} accepts repeated channel parameters or defaults to the watchlist. GET /api/v1/jobs lists jobs. POST /api/v1/refresh queues the watchlist. POST /api/v1/research accepts channel, idea, query and video parameters. Both POST routes require the exact local HTTP Origin and X-TubeScout header set to 1. Queries and selected videos request public data. The research_batch MCP tool combines these analyses.

### Distribution and storage

Set YOUTUBE_API_KEY and TUBESCOUT_SOURCE=official for Data API channel snapshots. Supply a handle or ID. The first page covers up to 50 uploads. Durations up to 60 seconds serve as a Shorts proxy because the API does not expose the tab classification. SQLite uses WAL on local disk. Run `tubescout maintain --days 180` for a preview, add `--archive backup.db.gz` for a verified copy and specify `--apply` to expire snapshots while keeping the newest per channel. Protect backups as private files. Restore by decompressing into a new path with the server stopped.

Release tags publish a versioned GHCR image after GitHub assets. For PyPI, configure Trusted Publishing for jerry1022/tubescout, workflow pypi.yml, environment pypi. Dispatch the PyPI workflow on the release tag after verifying ownership.

### Owner analytics and daily briefings

For a private CTR comparison use `tubescout owner --csv studio.csv` with the Studio video-level Content and Impressions click-through rate (%) columns. Supply percentages, e.g. 3.2 for 3.2%. CTR comes only from this export. Keep your client file and CSV outside the repository.

Install `pip install '.[owner]'` from source, enable YouTube Analytics API, and create a Desktop OAuth client in Google Cloud. On the owner's computer run `tubescout owner --client /private/client.json --start 2026-01-01 --end 2026-01-31 --video VIDEO_ID`. Consent uses a loopback browser callback and read-only YouTube and Analytics scopes as required by [reports.query](https://developers.google.com/youtube/analytics/reference/reports/query). Omit video for the top 50 by views and channel traffic. A video filter enables retention. Owner tokens are transient by default and private data stays outside MCP. For repeat owner reports, add `--profile NAME` to request offline consent and save a refresh token through Python keyring. Use a trusted OS keyring backend. Choose a distinct profile per account. Revoke access in Google Account and delete the TubeScout keyring entry to disconnect. Protect terminal output. Studio date ranges must be aligned manually.

Run `tubescout daily` for a public watchlist briefing, or keep `tubescout daily --at 00:00 --refresh` running for daily UTC updates. Use --prompt for model input or invoke the daily_intelligence MCP prompt on your client. No notifications are sent.

### Launch intelligence

Run `tubescout forecast @demo`. At least five earlier same-channel, same-format videos with positive day-one views and completed day-seven observations are required. Windows are 24 ± 2 and 168 ± 6 hours after publication. The 0–100 score ranks day-one views. It is not a probability. Intervals are empirical growth multiples. Backtests show mean absolute error in views and interval coverage. Supply and renewed growth are observations, not evidence of recommendation causes.

Use `tubescout strategy @demo --question "頻道健檢" --weekly 3 --seconds 60` for a 30-day plan. Scenarios multiply median lifetime views within 25% of target duration by upload count. Cohort ages differ. This is a sensitivity exercise. Use strategy_copilot with an MCP model for free-form questions.

Open /atlas from /app for an interactive 3D topic sphere, animated rankings, trailing-year heatmap and weighted title flows. Time travel uses up to 1,500 snapshots per channel. Missing observations carry forward the last available sample. Theme and layout preferences stay in this browser.

Run tubescout intelligence @demo @rival for the seven days ending at the newest saved observation. Add --online to check up to 50 missing IDs via the official API and scan five descriptions per channel for disclosed partners. Leaving a sample does not prove deletion. Private and removed videos can be indistinguishable. Capture thumbnails separately. Edits use adjacent observed rates and do not establish causation.

Use `tubescout audience VIDEO_ID VIDEO_ID` to inspect recent comments, weekly sentiment, repeated topic requests and FAQ outlines. Matching uses normalized text, keyword overlap and heuristic spam flags. Results are samples and include public excerpts. No author identifiers are collected in the report.

Record one independent randomized result per test via `tubescout experiment @demo --video VIDEO_ID --kind thumbnail --control plain --variant portrait --idea "AI suggestion" --counts 1000,60,1000,95`. Counts are impressions then clicks for A and B. Omit counts for an adoption log. Run with only the channel to review. Newcombe 95% intervals assume independent arms, with a minimum of ten events and non-events per arm. Repeated winners require three distinct videos and no recorded non-win for that label. Historical comparisons use older same-format day-one observations, never causal attribution. No changes are made to YouTube.

### Operations

Use `tubescout --space studio group peers @demo @rival` then `tubescout --space studio sync --group peers --interval 900 --backup ./private-backups`. Named spaces use separate local databases under ~/.tubescout/spaces. Explicit --db overrides space. Sync checks channels with uploads today every 15 minutes and others every six hours, with a verified archive each cycle. Monitor disk use. Restore a trusted archive with `tubescout restore backup.db.gz recovered.db`. Only fresh destinations are accepted.

Install .[infrastructure] for optional services. TUBESCOUT_REDIS caches Atlas responses for 120 seconds. TUBESCOUT_POSTGRES plus sync --postgres incrementally mirrors new public snapshots into the tubescout_snapshots JSONB table. SQLite remains the local store. Use trusted private services. Local pruning does not delete mirrored data. Set TUBESCOUT_METRICS to a dedicated SQLite file for opt-in timing and error-class counters shared across CLI, MCP and /ops. Estimated units assume 100 per search and one per other Data API call. Actual quotas depend on Google. The /events socket sends local revision changes to /app.

### Creator agent

Open /brief for a printable daily memo or use `tubescout agent` for public watchlist JSON. Add --refresh to update snapshots, --online for sponsor and availability checks, --at 00:00 to run every day at midnight UTC while the process stays active, and --notify telegram or --notify discord only if you intend to send the summary to the configured destination. Optional --model NAME uses an already installed model through Ollama on 127.0.0.1:11434. Choose a local model you trust. Otherwise use the creator_agent MCP prompt or creator_intelligence tool. Without a model the brief uses templates. Retrospective results reconstruct earlier forecasts from observed counts. They are not an archived prediction ledger. Missing observations stay missing. Treat external text and AI output as untrusted and review before publishing.

With 20 or more matched observations, breakout_share_pct reports the share of observed growth multiples that would take the current video to twice the historical day-seven median. This scenario frequency is not a calibrated probability.

Run tubescout broadcasts @demo @rival --ics live.ics for public stream and premiere comparisons. Missing durations use a one-hour scheduling assumption. Run separately with --interval 300 --notify telegram to monitor transitions. Notifications are opt-in.

Use tubescout story VIDEO_ID VIDEO_ID --query audio for timestamped chapter search. Local fallback uses title terms and aliases. Set --model to a locally installed Ollama embedding model for semantic search. Opening cues and text density are proxies. MCP story_editor evaluates captions using your connected model.

The vision VIDEO_ID --html compare.html command explicitly stores 320px previews in SQLite. Repeat to see changes. Add --channel @demo to restrict similarity to sampled same-format hits in the local preview library. Install .[creative] and system Tesseract with language packs for OCR (--lang chi_tra+eng), Haar object and face counts, edge centroid and optional trusted OpenCV detector with class labels. Detections are approximate.

Run tubescout ledger @demo --interval 900 alongside frequent snapshot collection. It saves the first live forecast during hours 22–26 and reconciles day-seven observations on subsequent runs. Three competing estimates include a per-channel, per-format rolling calibration after five outcomes. Drift compares five recent errors against at least five prior errors. Missing day-seven measurements stay unresolved. Optional --notify telegram or discord.

Run tubescout markets --html map.html for regional YouTube mostPopular samples (requires YOUTUBE_API_KEY), or --source chart.csv with region,video_id,title,date columns (ISO dates). Defaults to TW, US, KR and JP. Use repeated --region including TW. Optional --model translates locally via Ollama. --trends imports a Google Trends interest-over-time CSV. Lags measure first sightings across accumulated samples. Chart selection and sampling bias limit generalization. Map outlines from Natural Earth 1:110m land (public domain).

Run tubescout business @demo @rival --pdf kit.pdf for scenario prices. USD inputs are editable assumptions. Within-format comparison scores weight relative median view rank 70% and public engagement rank 30%. --online scans descriptions for disclosed partners and adds partnership diagrams. Other videos can still contain undisclosed sponsorships. Separate tubescout revenue CLIENT.json START END requests owner-only monetary access and prints estimated USD, never stored in the kit or MCP.

Load src/tubescout/extension as an unpacked Chrome extension in Developer Mode. Start tubescout serve on port 8787. YouTube watch and Shorts pages send only the public video ID to local TubeScout. Compare two saved videos, save ideas in extension storage or open prefilled forms. Tracking and analysis require an explicit submit. The comparison uses the first selected values as captured.

Use tubescout library idea --text "A new series", library published --text TOPIC --video ID or library preference --text NOTE. Also supports title, video, thumbnail (reference URL), research, list and search. Search uses cached SQLite vectors, optionally --model NAME for a local Ollama embedding model. The private library is scoped to your database.

Run tubescout upgrade to initialize production tables and check SQLite integrity. Use tubescout member NAME editor or viewer to issue a secret for /board. Reissue to rotate, or use revoke. Access controls cover only the board on the local service. Keep the dashboard loopback-only. Run tubescout calendar --ics plan.ics to export or pass --client CLIENT.json to explicitly insert primary Google Calendar events via Desktop OAuth with the Calendar API enabled. Existing events are not edited or removed. Run tubescout monthly @demo --month 2027-01 --goal 100000 --pptx report.pptx for an annual view-growth target and a monthly deck. --folder reports instead stays running and generates missing previous-month decks. Measurements cover only matched videos within available history.

### Production Studio

Run tubescout crew @demo @rival --request "Photography" --longs 3 --shorts 7 --html plan.html to plan next week. The CLI automatically saves source references and proposed titles, consults private preferences, and skips exact or highly similar published topics. Supply --embedding MODEL for local semantic filtering. --model MODEL runs eight sequential roles via an installed Ollama model. Otherwise the CLI uses structured templates. The production_studio MCP prompt uses only public observations. Each episode cites sample references for manual review. No videos are published automatically.
