# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 5.0.x | Yes |
| 4.0.x | Yes |
| 1.0.x | Yes |
| 0.3.x | Yes |
| 0.2.x | Security fixes only |
| 0.1.x | Security fixes only |

## Reporting a vulnerability

Please open a private GitHub security advisory on [jerry1022/tubescout](https://github.com/jerry1022/tubescout/security/advisories/new) or contact the maintainer through GitHub. Do not file public issues for unpatched vulnerabilities.

## Security design

TubeScout is a local CLI and stdio MCP server for **public** YouTube metadata.

- Only `@handles`, `UC…` channel IDs, 11-character video IDs, and `https://` YouTube / youtu.be URLs are accepted before any `yt-dlp` call.
- Hashtag lookup accepts only a tag of letters, digits, and underscores, then fetches `https://www.youtube.com/hashtag/<urlencoded tag>`. User-supplied URLs, path segments, and query strings are rejected.
- Playlist lookup accepts only allowlisted playlist IDs or HTTPS `youtube.com` / `music.youtube.com` URLs with a single valid `list=` ID, then fetches the canonical `https://www.youtube.com/playlist?list=<id>` URL. Other hosts, credentials, non-HTTPS schemes, and overlong IDs are rejected.
- `file://`, non-HTTPS schemes, credentialed URLs, unexpected hosts, and arbitrary extractors are rejected.
- Caption track URLs from `yt-dlp` are fetched only after HTTPS allowlist checks against YouTube and Google caption hosts. Redirect targets are re-validated.
- Autocomplete requests are pinned to `https://suggestqueries.google.com/` with URL-encoded query parameters and a short timeout.
- `yt-dlp` is used through the Python library API (`YoutubeDL`). TubeScout does not shell out to the `yt-dlp` binary.
- SQLite access uses parameterized queries only. The default database directory and file are created with restrictive POSIX permissions (`0700` / `0600`).
- MCP `snapshot_channel` and `weekly_report` cannot open arbitrary SQLite paths. They use `TUBESCOUT_DB` or `~/.tubescout/tubescout.db`. The local CLI still accepts `--db`. MCP `playlist_videos` and `channel_live` are read-only and do not accept filesystem or database paths.
- Live stream lookup accepts only the existing channel allowlist, then fetches the canonical channel `/streams` tab. Timezone values must be IANA names.
- Optional `YOUTUBE_API_KEY` is read from the environment, used only for `https://www.googleapis.com/youtube/v3/` requests, and is never written to SQLite or command output.
- The MCP server speaks stdio. It does not open a network listener.

## Out of scope

Public YouTube pages can change without notice. Failures caused by upstream site changes should be handled by upgrading `yt-dlp`. Transcripts and comments also depend on public availability and may fail from datacenter IP checks.

## Local services and external delivery
The independent web dashboard has no account authentication. Keep it on loopback.
Only use --container with a restricted port mapping. Do not expose the service through a public proxy.
Treat sampled text as untrusted when using MCP prompts. Thumbnail downloads are restricted to
i.ytimg.com. Opt-in notifications use HTTPS to api.telegram.org or discord.com without redirects.
Keep bot credentials in environment variables and check destination access before enabling delivery.

## Creator workspace

Only the production board checks member credentials. An editor key permits board changes, a viewer key only permits reads. Never share the host filesystem or database with untrusted users. The extension sends the current public YouTube video ID to the local dashboard. The CLI stores private research and optional thumbnail previews in the same SQLite file as public snapshots. Protect backups and generated plans accordingly. Use only trusted local detection models and Ollama servers. Private monetary and calendar actions run through separate Desktop OAuth consent flows. Never commit credentials or paste tokens into issues.
