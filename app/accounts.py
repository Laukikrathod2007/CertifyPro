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
