# TubeScout

Zero-API-key, zero-paid-credit YouTube and Shorts competitor analytics for creators and developers.

TubeScout is a Python CLI and MCP server. It reads **public** channel and video metadata with [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) in-process, stores optional local snapshots in SQLite, and can run as a FastMCP stdio server. No YouTube Data API key is required.

繁體中文（台灣）說明見 [README.zh-TW.md](README.zh-TW.md).

## Why TubeScout

- Works out of the box with `uvx` — no OAuth, no paid credits
- Separates **Shorts** from **long-form** and reports medians for each
- Ranks **Outlier Scores** (`views / median for that content type`, e.g. `3.4x`)
- Weekly Markdown reviews in English or Traditional Chinese (`zh-TW`)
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
```

Most commands accept `--json` or `--markdown` so humans and scripts can share the same data. `report` defaults to Markdown; pass `--json` for structured output.

Snapshots default to `~/.tubescout/tubescout.db`. Override with `--db` or `TUBESCOUT_DB`.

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

Read-only tools are annotated `readOnlyHint` and `idempotentHint`. `snapshot_channel` writes only to the local SQLite file.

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

- It cannot access private YouTube Studio metrics: CTR, impressions, retention curves, traffic sources, revenue, or Shorts viewed-vs-swiped.
- Counts can lag, be rounded, or disappear when a video is private or region-blocked.
- Shorts vs long-form uses the channel Shorts/Videos tabs when available, then URL and duration heuristics (Shorts are currently up to 3 minutes). Edge cases exist.
- Search Outlier Scores are relative to the **result set** median for that content type, not each video's full channel history.
- Public extraction depends on `yt-dlp`. When YouTube changes, upgrade `yt-dlp`.
- Some networks and datacenter IPs trigger YouTube bot checks. Channel tabs may still list videos while per-video like/comment counts are missing. TubeScout then fills public view counts and dates from the channel RSS feed when available. An optional `YOUTUBE_API_KEY` restores fuller batch stats.
- Snapshot deltas need at least one saved snapshot; the first snapshot has nothing to compare against.
- TubeScout is not affiliated with YouTube or Google.

## Development

```bash
uv sync --extra dev
uv run ruff check src tests
uv run pytest
uv build
```

## Security

See [SECURITY.md](SECURITY.md). TubeScout validates YouTube targets before extraction, uses parameterized SQLite, and never shells out to `yt-dlp`.

## License

MIT. See [LICENSE](LICENSE).
