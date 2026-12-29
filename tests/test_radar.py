from tests.test_replay import history
from tubescout.engine import EngineError
from tubescout.radar import lifecycle, radar
from tubescout.watch import watch


def test_states(tmp_path):
    assert lifecycle([1000, 300, 800], 100) == "revival"
    assert lifecycle([400, 100], 100) == "cooling"
    assert lifecycle([None, 200], 100) == "tracking"
    db = tmp_path / "demo.db"
    history(db)
    result = radar(["@demo", "@missing"], db=db)
    assert "@missing" in result["errors"]
    assert any(v["phase"] == "breakout" for v in result["channels"][0]["videos"])
    assert result["trends"]


def test_retry_and_cache(tmp_path, monkeypatch, fake_engine):
    db = str(tmp_path / "t.db")
    watch("add", ["@demo"], db=db)
    calls = []

    def fetch(target, limit):
        calls.append(target)
        if len(calls) == 1:
            raise EngineError("429")
        return fake_engine.fetch_channel(target)

    monkeypatch.setattr("tubescout.watch.sleep", lambda _: None)
    monkeypatch.setattr("tubescout.watch.channel_stats", fetch)
    watch("run", db=db, ttl=60)
    assert watch("run", db=db, ttl=60)["updates"][0]["cached"]
    assert len(calls) == 2
