from datetime import datetime, timezone

import pytest

from tests.test_replay import history
from tubescout.digest import delay, digest
from tubescout.owner import advice, reports, studio_csv
from tubescout.watch import watch


def test_csv(tmp_path):
    csv = tmp_path / "private.csv"
    csv.write_text("內容,曝光點閱率 (%)\n總計,4\nshort000001,2%\nshort000002,6", encoding="utf-8-sig")
    assert advice({}, studio_csv(csv))[0]["studio_median_pct"] == 4
    csv.write_text("Content,Impressions click-through rate (%)\nshort000001,nan")
    with pytest.raises(ValueError):
        studio_csv(csv)


def test_reports():
    from types import SimpleNamespace

    calls = []

    def get(url, params, **kw):
        assert params["ids"] == "channel==MINE" and params["filters"] == "video==short000001"
        assert not kw["allow_redirects"]
        calls.append(params["dimensions"])
        fields = [params["dimensions"], *params["metrics"].split(",")]
        rows = {
            "video": [["short000001", 100, 35, 20]],
            "insightTrafficSourceType": [["RELATED_VIDEO", 20]],
            "elapsedVideoTimeRatio": [[0.01, 1], [0.02, 0.5]],
        }
        return SimpleNamespace(
            status_code=200,
            json=lambda: dict(columnHeaders=[{"name": k} for k in fields], rows=rows[params["dimensions"]]),
        )

    result = reports(SimpleNamespace(get=get), "2026-01-01", "2026-01-31", "short000001")
    assert len(calls) == 3 and advice(result, {})[0]["drop"] == 0.5


def test_digest(tmp_path):
    db = tmp_path / "test"
    history(db)
    watch("add", ["@demo"], db=db)
    assert digest(db)["channels"][0]["channel"] == "@demo"
    assert delay("00:15", datetime(2026, 1, 1, 23, 45, tzinfo=timezone.utc)) == 1800
