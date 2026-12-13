"""Account maintenance that does not go through the web UI."""

from sqlalchemy.orm import Session

from . import models
from .auth import hash_password


def set_password(db: Session, email: str, new_password: str) -> models.User:
    """Replace an account's password.

    Raises ValueError for a password the login would reject and LookupError when
    no account has that email.
    """
    if len(new_password.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 UTF-8 bytes.")
    if len(new_password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    user = db.query(models.User).filter(models.User.email == email.strip().lower()).first()
    if user is None:
        raise LookupError("No account has that email.")
    user.hashed_password = hash_password(new_password)
    db.commit()
    return user


def change_email(db: Session, old_email: str, new_email: str) -> models.User:
    """Move an account to a different email address. Password, organization and data stay as they are.

    Raises LookupError when no account has the old address and ValueError when the
    new address is invalid, unchanged or already belongs to another account.
    """
    old = old_email.strip().lower()
    new = new_email.strip().lower()
    parts = new.split("@")
    if len(parts) != 2 or not all(parts) or "." not in parts[1] or any(c.isspace() for c in new):
        raise ValueError("That is not a valid email address.")
    if new == old:
        raise ValueError("The new address is the same as the current one.")
    user = db.query(models.User).filter(models.User.email == old).first()
    if user is None:
        raise LookupError("No account has that email.")
    if db.query(models.User).filter(models.User.email == new).first() is not None:
        raise ValueError("Another account already uses the new address.")
    user.email = new
    db.commit()
    return user
