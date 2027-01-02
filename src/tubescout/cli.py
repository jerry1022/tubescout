"""TubeScout command-line interface."""

from __future__ import annotations

from typing import Any

import typer

from tubescout import __version__
from tubescout.dashboard import dashboard
from tubescout.engine import EngineError
from tubescout.formatters import (
    channel_payload,
    dumps,
    render_channel_markdown,
    render_channel_text,
    render_comments_markdown,
    render_comments_text,
    render_compare_markdown,
    render_compare_text,
    render_hashtag_markdown,
    render_hashtag_text,
    render_live_markdown,
    render_live_text,
    render_playlist_markdown,
    render_playlist_text,
    render_resolve_markdown,
    render_resolve_text,
    render_search_markdown,
    render_search_text,
    render_snapshot_markdown,
    render_snapshot_text,
    render_suggest_markdown,
    render_suggest_text,
    render_transcript,
    render_video_markdown,
    render_video_text,
    render_weekly_report,
)
from tubescout.i18n import normalize_lang
from tubescout.insights import ideas
from tubescout.service import (
    channel_live,
    channel_outliers,
    channel_stats,
    compare_channels,
    hashtag_videos,
    playlist_videos,
    resolve_url,
    search_suggest,
    search_videos,
    snapshot_channel,
    video_comments,
    video_details,
    video_transcript,
    videos_batch,
    weekly_report,
)
from tubescout.validate import ValidationError

app = typer.Typer(
    name="tubescout",
    help="Zero-key YouTube & Shorts competitor analytics.",
    no_args_is_help=True,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(
    space: str | None = None,
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show the TubeScout version.",
    ),
) -> None:
    """Zero-key YouTube and Shorts competitor analytics."""
    if space:
        import os
        from pathlib import Path

        from tubescout.operations import name

        try:
            os.environ["TUBESCOUT_DB"] = str(Path.home() / ".tubescout" / "spaces" / name(space) / "data.db")
        except ValueError as exc:
            _fail(exc)


def _output_mode(json_output: bool, markdown: bool) -> str:
    if json_output and markdown:
        raise typer.BadParameter("Use either --json or --markdown, not both.")
    if json_output:
        return "json"
    if markdown:
        return "markdown"
    return "text"


def _fail(exc: Exception) -> None:
    typer.secho(str(exc), fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1) from exc


@app.command()
def channel(
    target: str = typer.Argument(..., help="Channel @handle, UC ID, or YouTube URL."),
    limit: int = typer.Option(12, "--limit", min=1, max=30, help="Recent videos per content type."),
    outlier: bool = typer.Option(False, "--outlier", help="Include outlier scores and top breakouts."),
    json_output: bool = typer.Option(False, "--json", help="Emit JSON."),
    markdown: bool = typer.Option(False, "--markdown", help="Emit Markdown."),
    lang: str = typer.Option("en", "--lang", help="Markdown language: en or zh-TW."),
) -> None:
    """Fetch public channel info and recent Shorts vs long-form videos."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        stats = channel_stats(target, limit=limit)
        if mode == "json":
            typer.echo(dumps(channel_payload(stats, include_outliers=True)))
        elif mode == "markdown":
            typer.echo(render_channel_markdown(stats, lang=report_lang, include_outliers=True))
        else:
            typer.echo(render_channel_text(stats, include_outliers=outlier), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def outlier(
    target: str = typer.Argument(..., help="Channel @handle, UC ID, or YouTube URL."),
    limit: int = typer.Option(12, "--limit", min=1, max=30),
    top: int = typer.Option(10, "--top", min=1, max=30),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
    lang: str = typer.Option("en", "--lang"),
) -> None:
    """Rank recent videos by Outlier Score (views / content-type median)."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        payload = channel_outliers(target, limit=limit, top=top)
        stats = channel_stats(target, limit=limit)
        if mode == "json":
            typer.echo(dumps(payload))
        elif mode == "markdown":
            typer.echo(render_channel_markdown(stats, lang=report_lang, include_outliers=True))
        else:
            typer.echo(render_channel_text(stats, include_outliers=True), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def search(
    query: str = typer.Argument(..., help="Keyword query. URLs are rejected."),
    limit: int = typer.Option(10, "--limit", min=1, max=50),
    shorts: bool = typer.Option(False, "--shorts", help="Keep Shorts only."),
    long: bool = typer.Option(False, "--long", help="Keep long-form only."),
    all_types: bool = typer.Option(False, "--all", help="Keep Shorts and long-form."),
    lang: str | None = typer.Option(None, "--lang", help="Search language, e.g. zh-TW."),
    region: str | None = typer.Option(None, "--region", help="Region code, e.g. TW."),
    sort: str = typer.Option("views", "--sort", help="views, date, likes, or outlier."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
) -> None:
    """Search public YouTube videos by keyword."""
    try:
        mode = _output_mode(json_output, markdown)
        selected = [flag for flag, enabled in (("shorts", shorts), ("long", long), ("all", all_types)) if enabled]
        if len(selected) > 1:
            raise ValidationError("Use only one of --shorts, --long, or --all.")
        content_filter = selected[0] if selected else "all"
        videos = search_videos(
            query,
            limit=limit,
            lang=lang,
            region=region,
            content_filter=content_filter,
            sort=sort,
        )
        if mode == "json":
            typer.echo(dumps([video.to_dict() for video in videos]))
        elif mode == "markdown":
            typer.echo(render_search_markdown(videos, query))
        else:
            typer.echo(render_search_text(videos, query), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def compare(
    channels: list[str] = typer.Argument(..., help="Two to six channel handles or URLs."),
    limit: int = typer.Option(12, "--limit", min=1, max=30),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
    lang: str = typer.Option("en", "--lang"),
) -> None:
    """Compare 2–6 public channels side by side."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        stats = compare_channels(channels, limit=limit)
        if mode == "json":
            typer.echo(dumps([channel_payload(item) for item in stats]))
        elif mode == "markdown":
            typer.echo(render_compare_markdown(stats, lang=report_lang))
        else:
            typer.echo(render_compare_text(stats), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def snapshot(
    target: str = typer.Argument(..., help="Channel @handle, UC ID, or YouTube URL."),
    limit: int = typer.Option(12, "--limit", min=1, max=30),
    db: str | None = typer.Option(None, "--db", help="SQLite path. Defaults to ~/.tubescout/tubescout.db."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
    lang: str = typer.Option("en", "--lang"),
) -> None:
    """Save channel metrics locally and show growth versus the previous snapshot."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        result = snapshot_channel(target, limit=limit, db_path=db)
        if mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_snapshot_markdown(result, lang=report_lang))
        else:
            typer.echo(render_snapshot_text(result), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def report(
    target: str = typer.Argument(..., help="Channel @handle, UC ID, or YouTube URL."),
    limit: int = typer.Option(12, "--limit", min=1, max=30),
    db: str | None = typer.Option(None, "--db"),
    lang: str = typer.Option("en", "--lang", help="Report language: en or zh-TW."),
    json_output: bool = typer.Option(False, "--json"),
    html: bool = typer.Option(False, "--html", help="Print a standalone HTML dashboard."),
    markdown: bool = typer.Option(True, "--markdown/--no-markdown", help="Emit Markdown (default)."),
) -> None:
    """Generate a weekly Markdown review of a public channel."""
    try:
        report_lang = normalize_lang(lang)
        payload = weekly_report(target, lang=report_lang, limit=limit, db_path=db)
        channel_data = payload["channel"]
        snapshot_data = payload["snapshot"]
        if html and json_output:
            raise ValueError("Choose either --html or --json.")
        if html:
            typer.echo(dashboard(channel_data, snapshot_data, report_lang))
        elif json_output:
            body = {
                "lang": report_lang,
                "channel": channel_payload(channel_data),
                "growth": payload["growth"],
                "snapshot": snapshot_data.to_dict() if snapshot_data else None,
            }
            typer.echo(dumps(body))
        else:
            typer.echo(
                render_weekly_report(channel_data, lang=report_lang, snapshot=snapshot_data),
                nl=False,
            )
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def resolve(
    target: str = typer.Argument(..., help="YouTube URL, video ID, handle, or channel ID."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
) -> None:
    """Resolve a YouTube URL or ID to canonical identifiers."""
    try:
        mode = _output_mode(json_output, markdown)
        result = resolve_url(target)
        if mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_resolve_markdown(result), nl=False)
        else:
            typer.echo(render_resolve_text(result), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def video(
    targets: list[str] = typer.Argument(..., help="One to 50 video IDs or YouTube URLs."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
) -> None:
    """Fetch public details for one or more YouTube videos."""
    try:
        mode = _output_mode(json_output, markdown)
        if not 1 <= len(targets) <= 50:
            raise ValidationError("Provide 1 to 50 video IDs or URLs.")
        details = [video_details(targets[0])] if len(targets) == 1 else videos_batch(targets)
        payload: Any = details[0].to_dict() if len(details) == 1 else [item.to_dict() for item in details]
        if mode == "json":
            typer.echo(dumps(payload))
        elif mode == "markdown":
            typer.echo(render_video_markdown(details), nl=False)
        else:
            typer.echo(render_video_text(details), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def transcript(
    target: str = typer.Argument(..., help="Video ID or YouTube URL."),
    lang: str | None = typer.Option(None, "--lang", help="Caption language, e.g. zh-TW or en."),
    kind: str = typer.Option("any", "--kind", help="manual, auto, or any."),
    output_format: str = typer.Option("text", "--format", help="text, timestamps, or json."),
) -> None:
    """Fetch public captions and print a transcript."""
    try:
        if output_format not in {"text", "timestamps", "json"}:
            raise ValidationError("format must be text, timestamps, or json.")
        result = video_transcript(target, lang=lang, kind=kind)
        typer.echo(render_transcript(result, output_format), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def comments(
    rank: bool = typer.Option(False, "--ideas", help="Rank repeated viewer questions."),
    target: str = typer.Argument(..., help="Video ID or YouTube URL."),
    limit: int = typer.Option(30, "--limit", min=1, max=100),
    sort: str = typer.Option("top", "--sort", help="top or new."),
    questions_only: bool = typer.Option(False, "--questions-only", help="Keep extracted viewer questions only."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
) -> None:
    """Fetch public comments and extract viewer questions."""
    try:
        mode = _output_mode(json_output, markdown)
        result = video_comments(target, limit=limit, sort=sort, questions_only=questions_only)
        if rank:
            rows = ideas(result.viewer_questions)
            if mode == "json":
                typer.echo(dumps({"ideas": rows}))
            else:
                typer.echo(("## " if markdown else "") + "Viewer ideas · mentions / likes")
                if not rows:
                    typer.echo("No questions found.")
                for row in rows:
                    typer.echo(f"- {row['mentions']} / {row['likes']} · {row['question']}")
        elif mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_comments_markdown(result, questions_only=questions_only), nl=False)
        else:
            typer.echo(render_comments_text(result, questions_only=questions_only), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def hashtag(
    tag: str = typer.Argument(
        ...,
        help="Hashtag with or without #. Letters, digits, and underscore only.",
    ),
    limit: int = typer.Option(30, "--limit", min=1, max=100, help="Videos to fetch from the public hashtag feed."),
    shorts: bool = typer.Option(False, "--shorts", help="Keep Shorts only."),
    long: bool = typer.Option(False, "--long", help="Keep long-form only."),
    sort: str = typer.Option("recent", "--sort", help="recent, views, or outlier."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
    lang: str = typer.Option("en", "--lang", help="Markdown language: en or zh-TW."),
) -> None:
    """Fetch a public YouTube hashtag feed and summarize Shorts vs long-form."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        if shorts and long:
            raise ValidationError("Use only one of --shorts or --long.")
        content_filter = "shorts" if shorts else "long" if long else "all"
        result = hashtag_videos(tag, limit=limit, content_filter=content_filter, sort=sort)
        if mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_hashtag_markdown(result, lang=report_lang), nl=False)
        else:
            typer.echo(render_hashtag_text(result), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def playlist(
    target: str = typer.Argument(..., help="Playlist ID or https YouTube URL with list=."),
    limit: int = typer.Option(50, "--limit", min=1, max=200, help="Videos to fetch from the public playlist."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
    lang: str = typer.Option("en", "--lang", help="Markdown language: en or zh-TW."),
) -> None:
    """Fetch a public YouTube playlist and summarize order, medians, and outliers."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        result = playlist_videos(target, limit=limit)
        if mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_playlist_markdown(result, lang=report_lang), nl=False)
        else:
            typer.echo(render_playlist_text(result), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def live(
    target: str = typer.Argument(..., help="Channel @handle, UC ID, or YouTube URL."),
    limit: int = typer.Option(12, "--limit", min=1, max=50, help="Public streams and premieres to sample."),
    tz: str = typer.Option("UTC", "--tz", help="IANA timezone for weekday/hour rankings, e.g. Asia/Taipei."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
    lang: str = typer.Option("en", "--lang", help="Markdown language: en or zh-TW."),
) -> None:
    """Fetch a channel's public live streams and premieres."""
    try:
        mode = _output_mode(json_output, markdown)
        report_lang = normalize_lang(lang)
        result = channel_live(target, limit=limit, tz=tz)
        if mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_live_markdown(result, lang=report_lang), nl=False)
        else:
            typer.echo(render_live_text(result), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def suggest(
    query: str = typer.Argument(..., help="Keyword query for YouTube autocomplete."),
    lang: str | None = typer.Option(None, "--lang", help="Suggestion language, e.g. zh-TW."),
    region: str | None = typer.Option(None, "--region", help="Region code, e.g. TW."),
    json_output: bool = typer.Option(False, "--json"),
    markdown: bool = typer.Option(False, "--markdown"),
) -> None:
    """Fetch public YouTube search autocomplete suggestions."""
    try:
        mode = _output_mode(json_output, markdown)
        result = search_suggest(query, lang=lang, region=region)
        if mode == "json":
            typer.echo(dumps(result.to_dict()))
        elif mode == "markdown":
            typer.echo(render_suggest_markdown(result), nl=False)
        else:
            typer.echo(render_suggest_text(result), nl=False)
    except (ValidationError, EngineError, ValueError) as exc:
        _fail(exc)


@app.command()
def mcp() -> None:
    """Run the TubeScout FastMCP server over stdio."""
    from tubescout.mcp_app import run_stdio

    run_stdio()


@app.command()
def replay(
    target: str = typer.Argument(..., help="Saved channel @handle or UC ID."),
    db: str | None = typer.Option(None, "--db"),
    limit: int = typer.Option(30, "--limit", min=2, max=120),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Replay local snapshots as interactive HTML or JSON, without network access."""
    import sqlite3

    from tubescout.momentum import render_replay
    from tubescout.momentum import replay as load_replay

    try:
        data = load_replay(target, db, limit)
        typer.echo(dumps(data) if json_output else render_replay(data))
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def studio(
    targets: list[str] = typer.Argument(..., help="Your channel followed by up to five rivals."),
    limit: int = typer.Option(30, "--limit", min=1, max=30),
    offline: bool = typer.Option(False, "--offline", help="Use only saved snapshots."),
    db: str | None = typer.Option(None, "--db", help="SQLite file for --offline."),
    html: bool = typer.Option(False, "--html", help="Interactive, standalone research board."),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Compare title patterns, publishing weekdays and rival topic gaps."""
    import sqlite3

    from tubescout.studio import render, render_html
    from tubescout.studio import studio as analyze_channels

    try:
        if json_output and html:
            raise ValueError("Choose either --html or --json.")
        data = analyze_channels(targets, limit, offline=offline, db=db)
        typer.echo(dumps(data) if json_output else render_html(data) if html else render(data))
    except (ValueError, EngineError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def watch(
    ttl: int = typer.Option(0, "--ttl", min=0, help="Skip fresh channels for this many seconds."),
    action: str = typer.Argument(..., help="add, remove, list or run"),
    targets: list[str] | None = typer.Argument(None, help="Channels for add or remove."),
    limit: int = typer.Option(12, "--limit", min=1, max=30),
    db: str | None = typer.Option(None, "--db"),
    json_output: bool = typer.Option(False, "--json"),
) -> None:
    """Manage the local watchlist or refresh all saved channels once."""
    import sqlite3

    from tubescout.watch import render_watch
    from tubescout.watch import watch as manage_watch

    try:
        data = manage_watch(action, targets, limit, db, ttl)
        typer.echo(dumps(data) if json_output else render_watch(data))
        if data.get("errors"):
            raise typer.Exit(code=1)
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def radar(
    targets: list[str] = typer.Argument(...),
    floor: int = typer.Option(100, "--floor", min=1),
    db: str | None = typer.Option(None, "--db"),
) -> None:
    """Rank saved channels, detect breakouts and compare topic growth (JSON)."""
    import sqlite3

    from tubescout.radar import radar as scan

    try:
        typer.echo(dumps(scan(targets, floor, db)))
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command("ideas")
def idea_research(
    targets: list[str] = typer.Argument(...),
    video: list[str] | None = typer.Option(None, "--video"),
    query: str | None = typer.Option(None, "--query"),
    offline: bool = typer.Option(False, "--offline"),
    db: str | None = typer.Option(None, "--db"),
    prompt: bool = typer.Option(False, "--prompt"),
) -> None:
    """Rank topic gaps and analyze captions and feedback for an AI production brief."""
    import sqlite3

    from tubescout.creative import brief, research

    try:
        data = research(targets, video, query, offline, db)
        typer.echo(brief(data) if prompt else dumps(data))
    except (EngineError, ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def thumbnails(
    target: str,
    channel: bool = typer.Option(False, "--channel", help="Use video IDs from a saved channel."),
    limit: int = typer.Option(5, "--limit", min=1, max=15),
    db: str | None = typer.Option(None, "--db"),
) -> None:
    """Analyze one public thumbnail or compare a channel's sampled thumbnails."""
    import sqlite3

    from PIL import Image

    from tubescout.visuals import capture, portfolio

    try:
        typer.echo(dumps(portfolio(target, limit, db) if channel else capture(target, db)))
    except (OSError, ValueError, sqlite3.Error, Image.DecompressionBombError) as exc:
        _fail(exc)


@app.command()
def serve(
    port: int = typer.Option(8787, min=1, max=65535),
    db: str | None = typer.Option(None, "--db"),
    container: bool = typer.Option(False, "--container", help="Bind all interfaces inside Docker only."),
) -> None:
    """Start the local dashboard on http://127.0.0.1:8787."""
    import uvicorn

    from tubescout.web import application

    uvicorn.run(application(db), host="0.0.0.0" if container else "127.0.0.1", port=port, proxy_headers=False)  # noqa: S104


@app.command()
def monitor(
    interval: int = typer.Option(0, "--interval", min=0, help="Seconds between runs, 0 for one run."),
    ttl: int = typer.Option(3600, "--ttl", min=0),
    floor: int = typer.Option(100, "--floor", min=1),
    notify: list[str] | None = typer.Option(None, "--notify"),
    visual: bool = typer.Option(False, "--visual"),
    db: str | None = typer.Option(None, "--db"),
) -> None:
    """Refresh watchlist, optionally notify Telegram or Discord and repeat."""
    import sqlite3

    from tubescout.monitor import monitor as run

    if (interval and interval < 300) or set(notify or []) - {"telegram", "discord"}:
        _fail(ValueError("Use 0 or at least 300 seconds and --notify telegram or discord."))
    try:
        for result in run(interval, db=db, notify=notify, ttl=ttl, floor=floor, visual=visual):
            typer.echo(dumps(result))
            if not interval and (result["failures"] or result["errors"]):
                raise typer.Exit(1)
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def export(
    targets: list[str] = typer.Argument(...),
    output: str = typer.Option(..., "--output", "-o", help="New .csv or .xlsx file."),
    db: str | None = typer.Option(None, "--db"),
) -> None:
    """Export an offline radar report. Existing files are never replaced."""
    import sqlite3
    from pathlib import Path

    from tubescout.exports import export as build_report
    from tubescout.radar import radar as scan

    try:
        result = scan(targets, db=db)
        if not result["channels"]:
            raise ValueError(str(result["errors"]))
        payload = build_report(result, Path(output).suffix.lower()[1:])
        with Path(output).open("xb") as stream:
            stream.write(payload)
        for key, reason in result["errors"].items():
            typer.echo(f"{key}: {reason}", err=True)
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def discovery(targets: list[str], video: list[str] | None = None, ceiling: int = 50000, db: str | None = None):
    """Find small-channel hits or compare repeated --video IDs from saved snapshots."""
    from tubescout.discovery import discover

    try:
        typer.echo(dumps(discover(targets, video, ceiling, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def heatmap(targets: list[str], db: str | None = None):
    """Eight publication weeks, channel diffusion and cross-script gaps."""
    from tubescout.topics import topics

    try:
        typer.echo(dumps(topics(targets, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def lab(targets: list[str], idea: str = typer.Option(...), video: list[str] | None = None, db: str | None = None):
    """Draft series, analyze breakout traits and optionally fetch captions for --video."""
    from tubescout.lab import lab as draft

    try:
        typer.echo(dumps(draft(targets, idea, video, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def universe(targets: list[str], query: str | None = None, video: list[str] | None = None,
             html: str | None = None, db: str | None = None):
    """Find rival channels and unmet viewer questions. Optionally export an interactive map."""
    from pathlib import Path

    from tubescout.universe import chart
    from tubescout.universe import universe as graph

    try:
        result = graph(targets, query, video, db)
        if html:
            with Path(html).open("x", encoding="utf-8") as out:
                out.write('<meta charset="utf-8"><style>article:target{background:#cdeec7}</style>' + chart(result))
        typer.echo(dumps(result))
    except (ValueError, RuntimeError, OSError) as exc:
        _fail(exc)


@app.command()
def maintain(days: int = 180, archive: str | None = None, apply: bool = False, db: str | None = None):
    """Preview expiry. --archive saves a gzip DB. --apply requires a verified archive."""
    import sqlite3

    from tubescout.maintenance import maintain as run

    try:
        typer.echo(dumps(run(days, archive, apply, db)))
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def owner(profile: str | None = None, client: str | None = None, csv: str | None = None, video: str | None = None,
          start: str | None = None, end: str | None = None):
    """Private Studio CSV and/or read-only OAuth reports. Never stored in snapshots."""
    from tubescout.owner import advice, authorize, reports, studio_csv

    try:
        if not (client or csv) or (client and not (start and end)):
            raise ValueError("Provide --csv or --client with --start and --end (YYYY-MM-DD)")
        clicks = studio_csv(csv) if csv else {}
        data = {}
        if client:
            with authorize(client, profile=profile) as session:
                data = reports(session, start, end, video)
        typer.echo(dumps(dict(analytics=data, studio_ctr_pct=clicks, experiments=advice(data, clicks))))
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command()
def daily(model: str | None = None, backup: str | None = None, at: str | None = None,
          refresh: bool = False, prompt: bool = False, db: str | None = None):
    """Print once, or stay running with --at HH:MM (UTC). --refresh fetches the watchlist."""
    import sqlite3
    from datetime import datetime, timezone
    from time import sleep

    from tubescout.digest import briefing, delay, digest

    try:
        while True:
            if at:
                sleep(delay(at, datetime.now(timezone.utc)))
            data = digest(db, refresh)
            if backup:
                from pathlib import Path

                from tubescout.creator import clone
                from tubescout.storage import resolve_db_path

                clone(resolve_db_path(db), Path(backup) / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f.db"))
            if model:
                from tubescout.agent import local_model

                typer.echo(local_model(model, data, task=briefing))
            else:
                typer.echo(briefing(data) if prompt else dumps(data))
            if not at:
                break
    except (ValueError, OSError, sqlite3.Error) as exc:
        _fail(exc)


@app.command()
def forecast(targets: list[str], db: str | None = None):
    """Estimate day seven from 24h counts, with walk-forward validation."""
    from tubescout.forecast import forecast as predict

    try:
        typer.echo(dumps(predict(targets, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def strategy(targets: list[str], question: str = "", weekly: int = 2, seconds: int = 300, db: str | None = None):
    """Inspect strategy shifts, a duration scenario and a 30-day calendar."""
    from tubescout.strategy import strategy as plan

    try:
        typer.echo(dumps(plan(targets, question, weekly, seconds, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def intelligence(targets: list[str], online: bool = False, db: str | None = None):
    """Weekly rival report. --online checks availability and recent sponsorship disclosures."""
    from tubescout.intel import weekly

    try:
        typer.echo(dumps(weekly(targets, db, online)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def audience(videos: list[str]):
    """Group public comments by week, unmet requests and cross-video FAQs."""
    from tubescout.audience import audience as analyze

    try:
        typer.echo(dumps(analyze(videos)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def experiment(target: str, video: str | None = None, kind: str = "title", control: str = "", variant: str = "",
               idea: str = "", counts: str | None = None, db: str | None = None):
    """List or record a test. --counts A_impressions,A_clicks,B_impressions,B_clicks."""
    from tubescout.experiments import experiments

    try:
        values = list(map(int, counts.split(","))) if counts else None
        if values is not None and len(values) != 4:
            raise ValueError("Supply four counts")
        typer.echo(dumps(experiments(target, video, kind, control, variant, idea, values, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def group(label: str, targets: list[str] | None = typer.Argument(None), db: str | None = None):
    """Save a named group of channels, or list its members."""
    from tubescout.operations import groups

    try:
        typer.echo(dumps(groups(label, targets, db)))
    except ValueError as exc:
        _fail(exc)


@app.command()
def sync(group: str | None = None, backup: str | None = None, postgres: bool = False,
         interval: int = typer.Option(0, min=0), db: str | None = None):
    """Update due channels. Optionally repeat, archive and mirror new public snapshots."""
    import time

    from tubescout.operations import sync as update

    try:
        while True:
            typer.echo(dumps(update(db, group, backup, postgres)))
            if not interval:
                break
            time.sleep(max(60, interval))
    except Exception as exc:
        _fail(RuntimeError(f"Sync failed ({type(exc).__name__}). Check configuration and storage."))


@app.command()
def restore(archive: str, destination: str):
    """Restore a trusted gzip backup to a fresh database."""
    import sqlite3

    from tubescout.operations import restore as recover

    try:
        typer.echo(recover(archive, destination))
    except (ValueError, OSError, sqlite3.Error, EOFError) as exc:
        _fail(exc)


@app.command()
def diagnostics():
    """Show opt-in MCP timings, API usage estimates and error classes."""
    from tubescout.operations import usage

    typer.echo(dumps(usage()))


@app.command()
def agent(at: str | None = None, idea: str = "", refresh: bool = False, online: bool = False,
          model: str | None = None, notify: str | None = None, db: str | None = None):
    """Run once or stay active at HH:MM UTC. Network reads, local model and delivery are opt-in."""
    import sqlite3
    from datetime import datetime, timezone
    from time import sleep

    from tubescout.agent import brief, local_model, summary
    from tubescout.digest import delay
    from tubescout.monitor import deliver
    from tubescout.watch import watch as run_watch

    if notify and notify not in ("discord", "telegram"):
        _fail(ValueError("Choose telegram or discord"))
    if at:
        try:
            delay(at, datetime.now(timezone.utc))
        except ValueError as exc:
            _fail(exc)
    while True:
        if at:
            sleep(delay(at, datetime.now(timezone.utc)))
        try:
            state = run_watch("run" if refresh else "list", db=db)
            keys = [k for k in state["targets"] if k not in state.get("errors", {})]
            if not keys:
                raise ValueError("No available channels")
            data = brief(keys, idea, db, online=online)
            data["failed_channels"] = list(state.get("errors", {}))
            if model:
                data["memo"] = local_model(model, data)
            typer.echo(dumps(data))
            if notify:
                deliver(notify, data.get("memo", summary(data))[:1800])
        except (ValueError, RuntimeError, sqlite3.Error, OSError) as exc:
            if not at:
                _fail(exc)
            typer.echo(f"Brief failed ({type(exc).__name__}). Retrying next scheduled day.", err=True)
        if not at:
            break


@app.command()
def broadcasts(targets: list[str], db: str | None = None, tz: str = "UTC", ics: str | None = None,
               notify: str | None = None, interval: int = typer.Option(0, min=0)):
    """Compare live schedules and track replays. Optional --interval in seconds."""
    from time import sleep

    from tubescout.broadcast import broadcast

    if interval and ics:
        _fail(ValueError("Use a one-shot run to export a calendar"))
    try:
        while True:
            typer.echo(dumps(broadcast(targets, db, tz, ics, notify)))
            if not interval:
                break
            sleep(max(60, interval))
    except (ValueError, OSError, RuntimeError) as exc:
        _fail(exc)


@app.command()
def story(videos: list[str], query: str = "", model: str | None = None):
    """Chapter captions and find relevant moments. --model selects a local Ollama embedding model."""
    from tubescout.story import story as analyze

    try:
        typer.echo(dumps(analyze(videos, query, model)))
    except (ValueError, RuntimeError, OSError) as exc:
        _fail(exc)


@app.command()
def vision(video: str, db: str | None = None, lang: str = "eng", html: str | None = None,
           channel: list[str] | None = None, detector: str | None = None, labels: str | None = None):
    """Save a local thumbnail preview and compare previous versions and similar designs."""
    from tubescout.vision import vision as inspect

    try:
        typer.echo(dumps(inspect(video, db, lang, html, channel, detector, labels)))
    except (ValueError, OSError, RuntimeError) as exc:
        _fail(exc)


@app.command()
def ledger(targets: list[str], db: str | None = None, interval: int = typer.Option(0, min=0),
           notify: str | None = None):
    """Record near-day-one predictions and reconcile observed day-seven outcomes."""
    from time import sleep

    from tubescout.ledger import ledger as track
    from tubescout.monitor import deliver

    warned = set()
    try:
        while True:
            report = track(targets, db)
            typer.echo(dumps(report))
            drift = {r["channel"] + " " + r["model"] for r in report["ranking"] if r["drift"]}
            if notify and drift - warned:
                deliver(notify, "Forecast drift · " + ", ".join(sorted(drift - warned)))
            warned = drift
            if not interval:
                break
            sleep(max(60, interval))
    except (ValueError, RuntimeError, OSError) as exc:
        _fail(exc)


@app.command()
def markets(region: list[str] | None = None, source: str | None = None, trends: str | None = None,
            model: str | None = None, html: str | None = None, db: str | None = None):
    """Compare regional mostPopular charts or import a CSV. TW must be included."""
    from tubescout.markets import market

    try:
        typer.echo(dumps(market(db, region, source, trends, model, html)))
    except (ValueError, KeyError, RuntimeError, OSError) as exc:
        _fail(exc)


@app.command()
def business(targets: list[str], rpm_low: float = 1, rpm_high: float = 5, cpm: float = 20,
             cost: float = 0, online: bool = False, pdf: str | None = None, db: str | None = None):
    """Compare public commercial scenarios in USD and export a media kit."""
    from tubescout.business import business as analyze
    from tubescout.business import kit

    try:
        data = analyze(targets, rpm_low, rpm_high, cpm, cost, online, db)
        if pdf:
            kit(data, pdf)
        typer.echo(dumps(data))
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        _fail(exc)


@app.command()
def revenue(client: str, start: str, end: str):
    """Private owner-only estimated revenue by day. Requires separate monetary consent."""
    from tubescout.business import revenue as report
    from tubescout.owner import authorize

    try:
        with authorize(client, monetary=True) as session:
            typer.echo(dumps(report(session, start, end)))
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command()
def library(action: str = typer.Argument("list"), text: str = "", video: str | None = None, model: str | None = None,
            db: str | None = None):
    """Save ideas, preferences, published topics and research, or search across saved notes."""
    from tubescout.library import memory

    try:
        typer.echo(dumps(memory(action, text, video, model, db)))
    except (ValueError, RuntimeError, OSError) as exc:
        _fail(exc)


@app.command()
def member(user: str, role: str, db: str | None = None):
    """Issue a board viewer/editor key, rotate by reissuing, or revoke."""
    from tubescout.production import grant

    try:
        typer.echo(grant(user, role, db))
    except ValueError as exc:
        _fail(exc)


@app.command()
def calendar(ics: str | None = None, client: str | None = None, db: str | None = None):
    """Export upcoming work. --client explicitly inserts primary Google Calendar events."""
    from tubescout.production import schedule

    try:
        typer.echo(schedule(db, ics, client))
    except Exception as exc:
        _fail(ValueError(f"Calendar operation failed ({type(exc).__name__})"))


@app.command()
def monthly(targets: list[str], month: str | None = None, goal: int | None = None,
            pptx: str | None = None, folder: str | None = None, db: str | None = None):
    """Report sampled KPI deltas. --folder stays running and produces previous-month decks."""
    from datetime import date, timedelta
    from pathlib import Path
    from time import sleep

    from tubescout.production import deck, progress

    try:
        if folder and (month or pptx or goal):
            raise ValueError("Use --folder on its own with channel targets")
        while True:
            previous = date.today().replace(day=1) - timedelta(days=1)
            period = month or str(previous)[:7]
            result = progress(targets, period, goal, db)
            if not folder:
                if pptx:
                    deck(result, pptx)
                typer.echo(dumps(result))
                break
            Path(folder).mkdir(parents=True, exist_ok=True)
            path = Path(folder) / f"{period}.pptx"
            if not path.exists():
                deck(result, path)
            sleep(3600)
    except (ValueError, OSError, ImportError) as exc:
        _fail(exc)


@app.command()
def upgrade(db: str | None = None):
    """Apply production schema migrations and check database integrity."""
    from tubescout.production import upgrade as migrate

    typer.echo(dumps(migrate(db)))


@app.command()
def crew(targets: list[str], request: str = typer.Option(...), longs: int = 3, shorts: int = 7,
         model: str | None = None, embedding: str | None = None, html: str | None = None,
         db: str | None = None):
    """Plan next week. Optional --model runs eight local roles. Saves private research notes."""
    from tubescout.crew import plan, render

    try:
        data = plan(targets, request, longs, shorts, db, model, embedding)
        if html:
            render(data, html)
        typer.echo(dumps(data))
    except (ValueError, OSError, RuntimeError) as exc:
        _fail(exc)


@app.command()
def shorts(source: str, captions: str, out: str, count: int = typer.Option(3,min=1,max=5), model: str | None=None):
    """Cut owned local video with SRT/VTT captions. Optional Ollama model selects the first clip."""
    from subprocess import CalledProcessError

    from tubescout.creator import shorts as cut
    try:
        typer.echo(dumps(cut(source,captions,out,count,model)))
    except (ValueError,OSError,CalledProcessError) as exc:
        _fail(exc)


@app.command()
def screenplay(topic:str, model:str, audience:str="一般觀眾", minutes:int=5):
    """Draft narration and shot list with a local Ollama model."""
    from tubescout.agent import local_model
    from tubescout.creator import script_prompt
    try:
        typer.echo(local_model(model,dict(topic=topic,audience=audience,minutes=minutes),task=script_prompt))
    except (ValueError,OSError) as exc:
        _fail(exc)


@app.command()
def vault(path:str, db:str|None=None, restore:bool=False):
    """Create an online backup, or --restore a trusted backup while the server is stopped."""
    import sqlite3

    from tubescout.creator import clone
    from tubescout.storage import resolve_db_path
    try:
        live=resolve_db_path(db)
        typer.echo(clone(path,live,True) if restore else clone(live,path))
    except (OSError,ValueError,sqlite3.Error) as exc:
        _fail(exc)
