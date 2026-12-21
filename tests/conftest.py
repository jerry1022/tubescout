"""Pytest fixtures for offline TubeScout tests."""

from __future__ import annotations

from typing import Any

import pytest

from tests.helpers import FakeEngine
from tubescout.service import set_engine


@pytest.fixture
def fake_engine() -> Any:
    engine = FakeEngine()
    set_engine(engine)  # type: ignore[arg-type]
    yield engine
    set_engine(None)
