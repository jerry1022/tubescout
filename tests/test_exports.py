import io

from openpyxl import load_workbook
from typer.testing import CliRunner

from tests.test_replay import history
from tubescout.cli import app
from tubescout.exports import export
from tubescout.radar import radar


def test_files(tmp_path):
    db = tmp_path / "saved.db"
    history(db)
    data = radar(["@demo"], db=db)
    data["channels"][0]["videos"][0]["title"] = "=1+2"
    csv = export(data, "csv").decode("utf-8-sig")
    assert "'=1+2" in csv
    workbook = load_workbook(io.BytesIO(export(data, "xlsx")))
    assert len(workbook.worksheets) == 5
    assert workbook["Videos"]["D2"].data_type == "s"
    assert workbook["Videos"]["D2"].value == "'=1+2"
    args = ["export", "@demo", "--db", str(db), "-o", str(tmp_path / "demo.xlsx")]
    runner = CliRunner()
    assert runner.invoke(app, args).exit_code == 0
    assert runner.invoke(app, args).exit_code == 1
