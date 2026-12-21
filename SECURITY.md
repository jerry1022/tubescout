# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a vulnerability

Please open a private GitHub security advisory on [jerry1022/tubescout](https://github.com/jerry1022/tubescout/security/advisories/new) or contact the maintainer through GitHub. Do not file public issues for unpatched vulnerabilities.

## Security design

TubeScout is a local CLI and stdio MCP server for **public** YouTube metadata.

- Only `@handles`, `UC…` channel IDs, and `https://` YouTube / youtu.be URLs are accepted before any `yt-dlp` call.
- `file://`, non-HTTPS schemes, credentialed URLs, unexpected hosts, and arbitrary extractors are rejected.
- `yt-dlp` is used through the Python library API (`YoutubeDL`). TubeScout does not shell out to the `yt-dlp` binary.
- SQLite access uses parameterized queries only. The default database directory and file are created with restrictive POSIX permissions (`0700` / `0600`).
- Optional `YOUTUBE_API_KEY` is read from the environment, used only for `https://www.googleapis.com/youtube/v3/` requests, and is never written to SQLite or command output.
- The MCP server speaks stdio. It does not open a network listener.

## Out of scope

Public YouTube pages can change without notice. Failures caused by upstream site changes should be handled by upgrading `yt-dlp`.
