from pathlib import Path
import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("CERTIFYPRO_DATA_DIR", str(PROJECT_ROOT))).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "certificates.db"
def normalize_database_url(url: str) -> str:
    """Pin PostgreSQL URLs to the installed psycopg2 driver.

    SQLAlchemy 2.1 maps a bare ``postgresql://`` URL to psycopg (v3), which
    is not installed; Neon and Render hand out bare URLs.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}"))

if os.getenv("ENVIRONMENT", "").lower() == "production" or os.getenv("RENDER"):
    if not DATABASE_URL.startswith("postgresql+psycopg2://"):
        raise RuntimeError("Production requires a configured PostgreSQL DATABASE_URL.")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _configure_sqlite_connection(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db() -> None:
    """Run migrations locally; in production, require pre-deploy migrations."""
    from alembic import command
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    production = os.getenv("ENVIRONMENT", "").lower() == "production" or bool(os.getenv("RENDER"))
    if production:
        with engine.connect() as connection:
            current = MigrationContext.configure(connection).get_current_revision()
        if current != head:
            raise RuntimeError(
                "Database schema is not at the application migration head. "
                "Run `alembic upgrade head` in the deployment pre-deploy step."
            )
        return

    command.upgrade(config, "head")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
