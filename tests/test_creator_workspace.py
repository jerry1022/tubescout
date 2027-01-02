from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from tests.helpers import sample_channel
from tests.test_replay import history
from tubescout.captions import parse_caption_payload
from tubescout.creator import clone, shorts, stamp, timeline
from tubescout.owner import authorize
from tubescout.storage import save_snapshot
from tubescout.web import application

SRT = """1
00:00:01,050 --> 00:00:07,500
Why?

2
00:00:07,500 --> 00:00:17,050
test!
"""


def test_cursor_and_private_fields(tmp_path):
    db = tmp_path / "test.db"
    for _ in range(51):
        save_snapshot(sample_channel(), db)
    page = timeline(db)
    assert len(page["items"]) == 50 and page["more"]
    assert "payload_json" not in page["items"][0]
    next_page = timeline(db, page["cursor"])
    assert len(next_page["items"]) == 1 and not next_page["more"]
    assert timeline(db, next_page["cursor"])["items"] == []


def test_creator_routes(tmp_path):
    db = tmp_path / "test.db"
    history(db)
    with TestClient(application(db), base_url="http://localhost") as client:
        assert "creator.js" in client.get("/creator").text
        assert "function radar" in client.get("/creator.js").text
        assert client.get("/api/v1/timeline?after=-1").status_code == 400
        assert len(client.get("/api/v1/timeline?after=1").json()["items"]) == 3
        assert client.post("/api/v1/timeline").status_code == 403


def test_restore_preserves_rollback(tmp_path):
    db, saved = tmp_path / "live", tmp_path / "saved"
    history(db)
    clone(db, saved)
    with pytest.raises(FileExistsError):
        clone(db, saved)
    save_snapshot(sample_channel(), db)
    clone(saved, db, True)
    assert timeline(db) == timeline(saved)
    assert len(timeline(next(tmp_path.glob("*.bak")))["items"]) == 5
    with pytest.raises(ValueError):
        clone(db, db, True)


def test_clip_selection(tmp_path, monkeypatch):
    media, captions = tmp_path / "a.mp4", tmp_path / "a.srt"
    media.touch()
    captions.write_text(SRT)
    assert parse_caption_payload(SRT)[0].start_seconds == 1.05
    assert stamp(59.9999) == "00:01:00,000"
    monkeypatch.setattr("tubescout.creator.shutil.which", lambda _: "ffmpeg")
    monkeypatch.setattr("tubescout.creator.local_model", lambda *a, **kw: "0")

    def invoke(args, cwd, check):
        from pathlib import Path

        assert check and "16.0" in args and "-n" in args
        assert "00:00:00,000 --> 00:00:06,450" in Path(cwd, "subs.srt").read_text()

    monkeypatch.setattr("tubescout.creator.subprocess.run", invoke)
    assert shorts(media, captions, tmp_path, model="local")[0]["start"] == 1.05
    monkeypatch.setattr("tubescout.creator.local_model", lambda *a, **kw: "-1")
    with pytest.raises(ValueError):
        shorts(media, captions, tmp_path, model="local")


def test_optional_refresh(tmp_path, monkeypatch):
    keyring = pytest.importorskip("keyring")
    pytest.importorskip("google_auth_oauthlib")
    path = tmp_path / "client.json"
    path.write_text('{"installed":{"client_id":"fixture","client_secret":"fixture"}}')
    store = {}
    calls = []
    monkeypatch.setattr(keyring, "get_password", lambda service, key: store.get(key))
    monkeypatch.setattr(keyring, "set_password", lambda service, key, value: store.update({key: value}))

    def browser(self, **kw):
        calls.append(kw["access_type"])
        return SimpleNamespace(refresh_token="initial")

    monkeypatch.setattr("google_auth_oauthlib.flow.InstalledAppFlow.run_local_server", browser)
    monkeypatch.setattr("google.auth.transport.requests.AuthorizedSession", lambda cred: cred)
    monkeypatch.setattr("google.oauth2.credentials.Credentials.refresh", lambda self, request: calls.append("refresh"))
    authorize(path)
    assert not store
    authorize(path, profile="editor")
    authorize(path, profile="editor")
    authorize(path, profile="studio")
    assert calls == ["online", "offline", "refresh", "offline"]
    assert len(store) == 2
