import pytest


@pytest.fixture(autouse=True)
def usage_db(tmp_path, monkeypatch):
    """Every test writes usage records to its own temporary database, never records/."""
    path = tmp_path / "usage.sqlite3"
    monkeypatch.setenv("CALCULUS_USAGE_DB", str(path))
    return path


def pick_group(at, school="國立臺北科技大學", department="資訊工程系"):
    """Pick the required school and department on the first page, so a problem can start."""
    at.selectbox(key="_school").set_value(school).run()
    at.selectbox(key="_department").set_value(department).run()
    assert not at.exception
    return at
