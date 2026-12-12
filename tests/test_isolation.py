"""The test suite must never touch a real database, even if .env points at one."""
from pathlib import Path

from app import database


def test_app_engine_uses_local_test_database():
    assert database.engine.url.drivername == "sqlite"
    db_file = Path(database.engine.url.database).resolve()
    assert db_file.parent == Path(__file__).resolve().parent
    assert db_file.name.startswith("test_app_engine_") and db_file.suffix == ".db"


def test_postgres_urls_use_the_installed_psycopg2_driver():
    from sqlalchemy import create_engine

    for url in ("postgresql://u:p@db.example.test/app?sslmode=require",
                "postgres://u:p@db.example.test/app"):
        normalized = database.normalize_database_url(url)
        assert normalized.startswith("postgresql+psycopg2://u:p@db.example.test/app")
        # create_engine imports the driver without connecting.
        assert create_engine(normalized).dialect.driver == "psycopg2"
    assert database.normalize_database_url("sqlite:///x.db") == "sqlite:///x.db"
