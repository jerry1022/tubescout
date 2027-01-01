from tubescout.models import ChannelLiveResult, LiveStreamItem


def test_broadcast(tmp_path, monkeypatch):
    from tubescout.broadcast import broadcast

    def fetch(key, tz):
        return ChannelLiveResult(
            None,
            key,
            key,
            "",
            "",
            tz,
            True,
            None,
            [LiveStreamItem(key[1:], "hello\nworld", "", "live_now", release_timestamp=100)],
        )

    monkeypatch.setattr("tubescout.broadcast.channel_live", fetch)
    out = tmp_path / "demo.ics"
    db = tmp_path / "db"
    data = broadcast(["@one", "@two"], db, ics=out)
    assert data["possible_overlap"] and "BEGIN:VEVENT" in out.read_text()
    assert not broadcast(["@one"], db)["started"]
