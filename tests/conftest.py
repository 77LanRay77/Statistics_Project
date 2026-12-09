import pytest


@pytest.fixture(autouse=True)
def usage_db(tmp_path, monkeypatch):
    """Every test writes usage records to its own temporary database, never records/."""
    path = tmp_path / "usage.sqlite3"
    monkeypatch.setenv("CALCULUS_USAGE_DB", str(path))
    return path
