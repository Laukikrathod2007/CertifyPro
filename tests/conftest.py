import os
import sys
from pathlib import Path
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

TEST_DB_PATH = Path(__file__).resolve().parent / "test_suite.db"
TEST_DATABASE_URL = f"sqlite:///{TEST_DB_PATH}"

os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-32-bytes-long-for-testing"
os.environ["VERIFY_BASE_URL"] = "http://testserver"
# app.main loads .env, which may hold a real (production) DATABASE_URL.
# load_dotenv does not override variables that are already set, so pin the
# app database here, before any app module is imported. It is a separate,
# freshly migrated file; the test sessions use TEST_DATABASE_URL below.
# One file per test run: an interrupted run can leave its file locked on Windows.
APP_DB_PATH = Path(__file__).resolve().parent / f"test_app_engine_{os.getpid()}.db"
APP_DATABASE_URL = f"sqlite:///{APP_DB_PATH}"
os.environ["DATABASE_URL"] = APP_DATABASE_URL
os.environ["STORAGE_BACKEND"] = "local"

from app.database import Base, get_db
from app.main import app
import app.models as models

test_engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    if TEST_DB_PATH.exists():
        try:
            TEST_DB_PATH.unlink()
        except Exception:
            pass
    Base.metadata.create_all(bind=test_engine)
    yield
    from app.database import engine as app_engine

    app_engine.dispose()
    for path in (TEST_DB_PATH, APP_DB_PATH):
        if path.exists():
            try:
                path.unlink()
            except Exception:
                pass


@pytest.fixture
def db_session():
    connection = test_engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client, db_session):
    user = db_session.query(models.User).filter_by(email="admin@test.com").first()
    if not user:
        resp = client.post("/auth/register", json={
            "email": "admin@test.com",
            "password": "Password123!",
            "full_name": "Test Admin"
        })
        token = resp.json()["access_token"]
    else:
        resp = client.post("/auth/login", json={
            "email": "admin@test.com",
            "password": "Password123!"
        })
        token = resp.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def org_auth_headers(client, auth_headers):
    """The shared test admin, with an organization (every real organizer has one)."""
    if client.get("/organizations/me", headers=auth_headers).json()["organization"] is None:
        resp = client.post("/organizations", json={"name": "Test Organization"}, headers=auth_headers)
        assert resp.status_code == 200, resp.text
    return auth_headers


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """Rate-limit counters are process-wide; start every test with empty ones."""
    from app import ratelimit

    ratelimit.reset_all()
    yield
    ratelimit.reset_all()


@pytest.fixture
def make_org_user(db_session):
    """Create a user who owns an organization and return their auth headers.

    Used by tenant-isolation tests that need several independent organizers.
    """
    import re

    from app import auth

    def _make(email: str, org_name: str) -> dict:
        user = models.User(email=email, hashed_password=auth.hash_password("Password123!"), full_name=org_name)
        db_session.add(user)
        db_session.flush()
        slug = re.sub(r"[^a-z0-9]+", "-", org_name.lower()).strip("-")
        db_session.add(models.Organization(name=org_name, slug=f"{slug}-{user.id}", owner_id=user.id))
        db_session.commit()
        return {"Authorization": f"Bearer {auth.create_access_token(email)}"}

    return _make
