import pytest

from tubescout.creative import brief, opening, research, sentiment
from tubescout.models import TranscriptSegment


def test_research(fake_engine, tmp_path):
    fake_engine.channels["@rival"].shorts[0].title = "Topic tricks"
    result = research(["@demo", "@rival"], ["short000001"], "AI", db=tmp_path / "empty.db")
    assert result["hooks"]["short000001"]["text"] == "Welcome back Today we mine viewer questions"
    assert result["sentiment"]["positive"] >= 1
    assert result["questions"] and result["suggestions"]
    assert any(r["points"]["questions"] for r in result["opportunities"])
    assert "企劃" in brief(result)
    with pytest.raises(ValueError):
        research(["@demo"], ["short000001"], offline=True)


def test_opening():
    assert opening([TranscriptSegment(3, 5, "later")]) is None
    assert opening([TranscriptSegment(1, 4, "怎麼做？")])["style"] == "question"
    assert sentiment("好棒，但太難") == "mixed"
