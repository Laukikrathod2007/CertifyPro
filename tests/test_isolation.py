"""The test suite must never touch a real database, even if .env points at one."""
from pathlib import Path

from app import database


def test_app_engine_uses_local_test_database():
    assert database.engine.url.drivername == "sqlite"
    db_file = Path(database.engine.url.database).resolve()
    assert db_file == (Path(__file__).resolve().parent / "test_app_engine.db")
