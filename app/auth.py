"""
CertifyPro Authentication Module
=================================

Implements JWT-based stateless authentication with bcrypt password hashing.

CONCEPTS EXPLAINED:

1. Password Hashing (bcrypt)
   - You NEVER store plain passwords in a database
   - bcrypt(password) → "$2b$12$randomsalt...hash" (one-way function)
   - On login: bcrypt.verify(input, stored_hash) → True/False
   - bcrypt is intentionally slow (cost factor 12 = 2^12 rounds)
   - This makes brute-force attacks computationally expensive

2. JWT (JSON Web Token)
   - Three parts: header.payload.signature (base64 encoded, dot-separated)
   - Header: {"alg": "HS256", "typ": "JWT"}
   - Payload: {"sub": "user@email.com", "exp": 1234567890}
   - Signature: HMAC-SHA256(header + "." + payload, SECRET_KEY)
   - Server never stores the token — the signature IS the verification
   - Stateless: any server with the same SECRET_KEY can verify any token

3. Why JWT over sessions
   - Sessions require server-side storage (Redis/DB) — stateful
   - JWTs are self-contained — stateless, scales horizontally
   - Tradeoff: can't invalidate a JWT before expiry (use short expiry + refresh tokens for production)

4. Route protection via FastAPI Depends
   - FastAPI's dependency injection runs get_current_user() before the route
   - If token is missing/invalid/expired → 401 Unauthorized
   - If valid → route receives the User object
"""

import os
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .database import get_db
from . import models

# ── Configuration ─────────────────────────────────────────────
# SECRET_KEY: used to sign and verify JWTs.
# In production: set as environment variable, never hardcode.
# If SECRET_KEY changes, all existing tokens become invalid (forced logout).
SECRET_KEY = os.getenv("SECRET_KEY", "certifypro-dev-secret-change-in-production")
if os.getenv("RENDER") or os.getenv("ENVIRONMENT", "").lower() == "production":
    if len(SECRET_KEY) < 32 or SECRET_KEY == "certifypro-dev-secret-change-in-production" or "change-this" in SECRET_KEY.lower():
        raise RuntimeError("Set a random SECRET_KEY of at least 32 characters before running CertifyPro in production.")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24  # Token valid for 24 hours

# ── Password hashing ──────────────────────────────────────────
# CryptContext manages hashing schemes. "bcrypt" is the industry standard
# for password storage. "deprecated=auto" auto-upgrades old hashes.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── HTTP Bearer token extractor ───────────────────────────────
# Reads the "Authorization: Bearer <token>" header from requests.
# auto_error=False means we handle missing tokens ourselves (better error messages)
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hash a plain text password using bcrypt."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain text password against a stored bcrypt hash."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(email: str) -> str:
    """
    Create a signed JWT access token.

    The payload contains:
    - sub (subject): the user's email — standard JWT claim
    - exp (expiry): when this token stops being valid — standard JWT claim

    The token is signed with SECRET_KEY using HS256 (HMAC-SHA256).
    Anyone with SECRET_KEY can verify the signature.
    Nobody without SECRET_KEY can forge a valid token.
    """
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": email,
        "exp": expire,
        "iat": datetime.utcnow(),  # issued at
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[str]:
    """
    Decode and verify a JWT. Returns the email (subject) if valid, None if not.

    Verification checks:
    1. Signature valid (wasn't tampered with)
    2. Not expired (exp claim)
    3. Has subject claim (sub)
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        return email if email else None
    except JWTError:
        return None


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> models.User:
    """
    FastAPI dependency — extracts and validates the JWT from the request.

    Usage:
        @app.get("/protected")
        def protected_route(user: models.User = Depends(get_current_user)):
            ...

    Flow:
    1. Reads "Authorization: Bearer <token>" header
    2. Decodes and verifies the JWT
    3. Looks up the user in the DB
    4. Returns the User object — or raises 401

    Why look up the user in DB even after token is valid:
    - Allows deactivating users (is_active=False) without waiting for token expiry
    - Ensures the user still exists (wasn't deleted)
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated. Please log in.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise credentials_exception

    email = decode_token(credentials.credentials)
    if not email:
        raise credentials_exception

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user or not user.is_active:
        raise credentials_exception

    return user


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[models.User]:
    """
    Like get_current_user but returns None instead of raising 401.
    Used for routes that work both authenticated and unauthenticated.
    """
    if not credentials:
        return None
    email = decode_token(credentials.credentials)
    if not email:
        return None
    return db.query(models.User).filter(models.User.email == email).first()


# ── Password reset tokens ─────────────────────────────────────
# A reset link carries a signed token. It has no "sub" claim, so it can never be
# used as an access token, and it is bound to the current password hash: once the
# password changes, every earlier reset link stops working.
RESET_TOKEN_EXPIRE_MINUTES = 30


def _password_fingerprint(hashed_password: str) -> str:
    import hashlib
    return hashlib.sha256(hashed_password.encode("utf-8")).hexdigest()[:16]


def create_reset_token(user: models.User) -> str:
    now = datetime.utcnow()
    payload = {
        "typ": "pwd-reset",
        "email": user.email,
        "fp": _password_fingerprint(user.hashed_password),
        "iat": now,
        "exp": now + timedelta(minutes=RESET_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def user_for_reset_token(token: str, db: Session) -> Optional[models.User]:
    """The account a valid, unused reset token belongs to, else None."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("typ") != "pwd-reset" or not payload.get("email"):
        return None
    user = db.query(models.User).filter(models.User.email == payload["email"]).first()
    if not user or not user.is_active:
        return None
    if payload.get("fp") != _password_fingerprint(user.hashed_password):
        return None
    return user
