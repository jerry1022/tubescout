import json

from typer.testing import CliRunner

from tubescout.cli import app


def test_private_library_commands(tmp_path):
    db = str(tmp_path / "memory.db")
    runner = CliRunner()
    for args in (["preference", "--text", "camera"], [], ["search", "--text", "camera"]):
        result = runner.invoke(app, ["library", *args, "--db", db])
        assert result.exit_code == 0, result.output
        row = json.loads(result.output)
        assert (row[0] if isinstance(row, list) else row)["body"] == "camera"
