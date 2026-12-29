import json

import pytest
from starlette.testclient import TestClient

from tests.test_replay import history
from tubescout.monitor import cycle, deliver
from tubescout.watch import watch
from tubescout.web import application


def test_server(tmp_path, fake_engine):
    db = str(tmp_path / "shots.db")
    app = application(db)
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/run").status_code == 405
        assert client.get("/", headers={"Host": "invalid.example"}).status_code == 400
        assert client.post("/api/add?channel=@demo").status_code == 403
        headers = {"Origin": "http://localhost", "x-tubescout": "1"}
        assert client.post("/api/add?channel=@demo", headers=headers).json()["targets"] == ["@demo"]
        assert client.post("/api/run", headers=headers).status_code == 200
        assert "工作室" in client.get("/api/studio").text


def test_notifications(tmp_path, monkeypatch):
    db = str(tmp_path / "shots.db")
    history(db)
    watch("add", ["@demo"], db=db)
    monkeypatch.setattr("tubescout.monitor.watch", lambda *a, **kw: dict(targets=["@demo"], errors={}))
    sent = []
    monkeypatch.setattr("tubescout.monitor.deliver", lambda kind, text: sent.append(kind))
    assert not cycle(db)["sent"]
    assert cycle(db, ["discord"])["sent"] == ["discord"]
    assert not cycle(db, ["discord"])["sent"]
    assert sent == ["discord"]


def test_pinned_notification(monkeypatch):
    monkeypatch.setenv("TUBESCOUT_DISCORD_WEBHOOK", "https://example.com/api/webhooks/1/abc")
    with pytest.raises(ValueError):
        deliver("discord", "hi")
    requests = []

    class Server:
        status = 204

        def __init__(self, host, timeout):
            self.host = host

        def request(self, method, path, payload, headers):
            requests.append((self.host, json.loads(payload)))

        def getresponse(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr("tubescout.monitor.HTTPSConnection", Server)
    monkeypatch.setenv("TUBESCOUT_TELEGRAM_TOKEN", "1234:test")
    monkeypatch.setenv("TUBESCOUT_TELEGRAM_CHAT", "123")
    monkeypatch.setenv("TUBESCOUT_DISCORD_WEBHOOK", "https://discord.com/api/webhooks/1/abc")
    deliver("telegram", "hi")
    deliver("discord", "hi")
    assert requests[0][0] == "api.telegram.org"
    assert requests[1][1]["allowed_mentions"]["parse"] == []


def test_web_export(tmp_path):
    db = tmp_path / "history.db"
    history(db)
    watch("add", ["@demo"], db=db)
    with TestClient(application(db), base_url="http://localhost") as client:
        assert client.get("/api/xlsx").content.startswith(b"PK")
        assert b"view_count" in client.get("/api/csv").content
