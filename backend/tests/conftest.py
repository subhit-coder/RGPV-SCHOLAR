import os

import pytest


@pytest.fixture(autouse=True)
def isolate_database_settings(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    """Only opt-in cloud tests may read the process database credentials."""
    if request.node.get_closest_marker("cloud") is None:
        for name in tuple(os.environ):
            if name.startswith("SUPABASE_") or name == "WEB_ORIGIN":
                monkeypatch.delenv(name)
