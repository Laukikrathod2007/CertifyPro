import pytest

from app import accounts, auth, models


def _user(db_session, email="reset.me@example.com", password="Old-password-1"):
    user = models.User(email=email, hashed_password=auth.hash_password(password))
    db_session.add(user)
    db_session.commit()
    return user


def test_set_password_changes_what_login_accepts(client, db_session):
    _user(db_session)
    accounts.set_password(db_session, "  Reset.Me@Example.com ", "New-password-2")
    assert client.post("/auth/login", json={"email": "reset.me@example.com", "password": "Old-password-1"}).status_code == 401
    assert client.post("/auth/login", json={"email": "reset.me@example.com", "password": "New-password-2"}).status_code == 200


def test_set_password_rejects_bad_passwords_and_unknown_accounts(db_session):
    user = _user(db_session)
    before = user.hashed_password
    with pytest.raises(ValueError):
        accounts.set_password(db_session, user.email, "short")
    with pytest.raises(ValueError):
        accounts.set_password(db_session, user.email, "x" * 73)
    with pytest.raises(LookupError):
        accounts.set_password(db_session, "nobody@example.com", "Long-enough-1")
    db_session.refresh(user)
    assert user.hashed_password == before
