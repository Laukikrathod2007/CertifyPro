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


def test_change_email_keeps_the_password_and_data(client, db_session):
    user = _user(db_session, email="old.address@example.com", password="Old-password-1")
    accounts.change_email(db_session, " Old.Address@Example.com ", "New.Address@Example.com")
    db_session.refresh(user)
    assert user.email == "new.address@example.com"
    assert client.post("/auth/login", json={"email": "old.address@example.com", "password": "Old-password-1"}).status_code == 401
    assert client.post("/auth/login", json={"email": "new.address@example.com", "password": "Old-password-1"}).status_code == 200


def test_change_email_refuses_bad_input(db_session):
    a = _user(db_session, email="first@example.com")
    _user(db_session, email="second@example.com")
    for bad in ("not-an-email", "a b@example.com", "x@y", "", "first@example.com"):
        with pytest.raises(ValueError):
            accounts.change_email(db_session, "first@example.com", bad)
    with pytest.raises(ValueError):
        accounts.change_email(db_session, "first@example.com", "second@example.com")  # taken
    with pytest.raises(LookupError):
        accounts.change_email(db_session, "nobody@example.com", "free@example.com")
    db_session.refresh(a)
    assert a.email == "first@example.com"
