import io
import sqlite3

import pytest
from PIL import Image

from tests.test_replay import history
from tubescout.radar import radar
from tubescout.visuals import capture, check_thumbnail


def image_bytes(color):
    stream = io.BytesIO()
    Image.new("RGB", (32, 18), color).save(stream, "PNG")
    return stream.getvalue()


def test_visual_changes(tmp_path):
    db = tmp_path / "thumb.db"

    def red(*args, **kwargs):
        return io.BytesIO(image_bytes("red"))

    def black(*args, **kwargs):
        return io.BytesIO(image_bytes("black"))

    vid = "short000001"
    assert capture(vid, db, red)["dominant"] == "#ff0000"
    assert not capture(vid, db, red)["changed"]
    result = capture(vid, db, black)
    assert result["changed"] and len(result["history"]) == 2 and result["brightness"] == 0
    with pytest.raises(ValueError):
        check_thumbnail("https://example.com/file")


def test_edit_history(tmp_path):
    db = tmp_path / "demo.db"
    history(db)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE video_snapshots SET title='old' WHERE video_id='short000001' AND snapshot_id=1")
    edit = radar(["@demo"], db=db)["channels"][0]["edits"][0]
    assert edit["daily_after"] == 200
