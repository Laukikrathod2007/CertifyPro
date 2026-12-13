import io
import json
import logging
import os
import hashlib
import hmac
import secrets
import time
import tempfile
import uuid
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from html import escape as html_escape
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request
from urllib.parse import quote as urllib_quote, urlparse
from pydantic import BaseModel, Field

from dotenv import load_dotenv
import pandas as pd
from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.responses import StreamingResponse
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import Integer as SAInteger, and_, func, or_, text
from sqlalchemy.exc import IntegrityError
from PIL import Image, UnidentifiedImageError

# Load project configuration before importing modules that read environment settings.
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

from . import access_requests, accounts, email_templates, models, org_templates, ratelimit
from .auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_reset_token,
    user_for_reset_token,
    RESET_TOKEN_EXPIRE_MINUTES,
    get_current_user,
)
from .template_routes import router as template_router
from .certificate_generator import (
    GENERATED_DIR,
    LAYOUT_PATH,
    TEMPLATE_PATH,
    generate_certificate,
    get_certificate_storage,
    load_layout,
    render_certificate_pdf_bytes,
    merge_layout,
)
from .storage import get_storage
from .database import DATA_DIR, PROJECT_ROOT, SessionLocal, engine, get_db, init_db  # type: ignore[attr-defined]
from .email_service import build_branded_email, send_account_email, send_certificate_email
from .csv_import import parse_participant_csv_bytes, preview_participant_csv, read_participant_csv

logger = logging.getLogger(__name__)


def verify_base_url_warning() -> Optional[str]:
    """Explain a VERIFY_BASE_URL that would put dead links in certificates, else None.

    Every QR code and claim link is built from it. On Render, an onrender.com
    address that is not this service's own address returns 404 for every scan.
    """
    verify = os.getenv("VERIFY_BASE_URL", "").strip()
    own = os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if not verify or not own:
        return None
    verify_host = (urlparse(verify).hostname or "").lower()
    own_host = (urlparse(own).hostname or "").lower()
    if verify_host.endswith(".onrender.com") and verify_host != own_host:
        return (
            f"VERIFY_BASE_URL host '{verify_host}' is not this service ('{own_host}'). "
            "QR codes and claim links in new certificates will not open. Set it to your public address."
        )
    return None


def _validate_production_configuration() -> None:
    """Fail before serving traffic when essential production settings are absent."""
    production = os.getenv("ENVIRONMENT", "").lower() == "production" or bool(os.getenv("RENDER"))
    if not production:
        return

    required = ("SENDER_EMAIL", "VERIFY_BASE_URL")
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError("Missing required production settings: " + ", ".join(missing))
    # Email can go through an HTTPS API provider (Brevo/Resend) or Gmail SMTP.
    if not any(os.getenv(name, "").strip() for name in ("BREVO_API_KEY", "RESEND_API_KEY", "APP_PASSWORD")):
        raise RuntimeError(
            "Configure an email provider: BREVO_API_KEY, RESEND_API_KEY or APP_PASSWORD."
        )
    # Render's filesystem is ephemeral, so files must live in object storage.
    if os.getenv("RENDER") and os.getenv("STORAGE_BACKEND", "local").strip().lower() != "r2":
        raise RuntimeError("On Render, set STORAGE_BACKEND=r2 so certificates and templates persist.")
    verify_url = os.getenv("VERIFY_BASE_URL", "").strip()
    if not verify_url.startswith("https://"):
        raise RuntimeError("VERIFY_BASE_URL must use HTTPS in production.")
    warning = verify_base_url_warning()
    if warning:
        logging.getLogger(__name__).warning(warning)
    try:
        smtp_port = int(os.getenv("SMTP_PORT", "465"))
    except ValueError as exc:
        raise RuntimeError("SMTP_PORT must be an integer.") from exc
    if not 1 <= smtp_port <= 65535:
        raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
    use_ssl = os.getenv("SMTP_USE_SSL", "true").strip().lower() in {"1", "true", "yes"}
    use_starttls = os.getenv("SMTP_USE_STARTTLS", "false").strip().lower() in {"1", "true", "yes"}
    if use_ssl == use_starttls:
        raise RuntimeError("Enable exactly one encrypted SMTP mode: implicit SSL or STARTTLS.")

# Validate production configuration and confirm the database is migrated.
_validate_production_configuration()
init_db()

# Ensure runtime directories exist (for local runs and deployment)
TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
GENERATED_DIR.mkdir(parents=True, exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    resume_queued_email_jobs()
    yield
    stop_email_workers()


app = FastAPI(title="Certificate Generation & Email Sending System", lifespan=lifespan)
app.include_router(template_router)
app.include_router(access_requests.router)

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
jinja_templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def get_effective_layout(org: Optional[models.Organization]) -> dict:
    if org and org.custom_layout:
        try:
            custom = json.loads(org.custom_layout)
            if isinstance(custom, dict):
                return {**load_layout(), **custom}
        except Exception:
            pass
    return load_layout()


get_effective_template_path = org_templates.effective_template_path


def require_organization(current_user: models.User = Depends(get_current_user)) -> models.User:
    """Authenticated user who has finished creating their organization.

    Accounts without one would all share the rows whose org_id is NULL, so
    routes that create or change organizer data require this instead of
    plain get_current_user.
    """
    if current_user.organization is None:
        raise HTTPException(status_code=409, detail="Create your organization first.")
    return current_user


def _participant_attributes(participant: models.Participant) -> Optional[Dict[str, Any]]:
    """The participant's custom certificate fields, or None."""
    if not participant.attributes_json:
        return None
    try:
        data = json.loads(participant.attributes_json)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


_DEFAULT_ORG_DAILY_EMAIL_LIMIT = 100


def _org_daily_email_limit() -> int:
    """Emails one organization may send per UTC day; 0 means no per-organization limit."""
    try:
        return max(0, int(os.getenv("ORG_DAILY_EMAIL_LIMIT", str(_DEFAULT_ORG_DAILY_EMAIL_LIMIT))))
    except ValueError:
        return _DEFAULT_ORG_DAILY_EMAIL_LIMIT


def _org_emails_sent_today(db: Session, org_id: Optional[int]) -> int:
    """Certificates delivered today (UTC) for this organization, counted from send attempts."""
    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    query = (
        db.query(func.count(models.SendAttempt.id))
        .join(models.Participant, models.Participant.id == models.SendAttempt.participant_id)
        .filter(
            models.SendAttempt.status.in_(["sent", "sent_to_backup"]),
            models.SendAttempt.attempted_at >= start,
        )
    )
    query = query.filter(models.Participant.org_id == org_id if org_id is not None else models.Participant.org_id.is_(None))
    return int(query.scalar() or 0)


def _seconds_until_utc_midnight() -> int:
    now = datetime.utcnow()
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((tomorrow - now).total_seconds()))


def _email_limit_message(limit: int) -> str:
    return f"Your organization has reached its daily limit of {limit} emails. It resets at midnight UTC."


def _email_pdf_args(storage_key: str, legacy_path: str) -> Dict[str, Any]:
    """How to hand a certificate PDF to the email sender.

    With local storage the PDF is a file on disk. With R2 (Render) generate_certificate
    returns no local path, so read the PDF back from storage and pass its bytes.
    """
    if legacy_path and Path(legacy_path).is_file():
        return {"pdf_path": legacy_path}
    return {
        "pdf_path": "",
        "pdf_bytes": get_certificate_storage().get_file(storage_key),
        "pdf_filename": Path(storage_key).name,
    }


def _participant_query(db: Session, user: models.User):
    """Return only records belonging to this user's organization."""
    query = db.query(models.Participant)
    org = user.organization
    if org:
        return query.filter(models.Participant.org_id == org.id)
    return query.filter(models.Participant.org_id.is_(None))


def _owned_participant(db: Session, user: models.User, participant_id: int):
    participant = _participant_query(db, user).filter(
        models.Participant.id == participant_id
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="Participant not found")
    return participant


def _owner_has_active_job(db: Session, owner_id: int) -> bool:
    """Use persisted state so destructive actions respect jobs on other workers."""
    return db.query(models.EmailJob.id).filter(
        models.EmailJob.owner_id == owner_id,
        models.EmailJob.status.in_(["queued", "running"]),
    ).first() is not None

# ── Durable email dispatch jobs ───────────────────────────────
# The database is authoritative; this cache only avoids redundant scheduling
# in this process. Conditional DB updates and leases arbitrate across processes.
_active_jobs: Dict[Optional[int], str] = {}
_job_lock = threading.Lock()
_scheduler_lock = threading.Lock()
_scheduler_started = False
_scheduler_stop_event = threading.Event()
_scheduled_job_ids = set()
_worker_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="email-worker")
_JOB_LEASE_SECONDS = 300


def _new_job(
    owner_id: int,
    org_id: Optional[int],
    db: Session,
    subject: Optional[str],
    message_body: Optional[str],
    total: int,
) -> str:
    """Persist a dispatch request before scheduling any background work."""
    with _job_lock:
        active_job = db.query(models.EmailJob).filter(
            models.EmailJob.status.in_(["queued", "running"]),
            models.EmailJob.org_id == org_id if org_id is not None else models.EmailJob.org_id.is_(None),
        ).first()
        if active_job:
            raise HTTPException(status_code=409, detail="An email dispatch is already running for this organization.")
        job_id = str(uuid.uuid4())
        job = models.EmailJob(
            id=job_id,
            owner_id=owner_id,
            org_id=org_id,
            subject=subject,
            message_body=message_body,
            status="queued",
            total=total,
        )
        db.add(job)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(status_code=409, detail="An email dispatch is already queued for this account.") from exc
        db.refresh(job)
        _active_jobs[org_id] = job_id
        return job_id


def _job_payload(job: models.EmailJob) -> Dict[str, Any]:
    """Convert the persisted job record to the stable polling response shape."""
    created_at = job.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return {
        "job_id": job.id,
        "done": job.status in ("completed", "failed"),
        "status": job.status,
        "total": job.total,
        "sent": job.sent,
        "failed": job.failed,
        "skipped": job.skipped,
        "last_error": job.last_error,
        "owner_id": job.owner_id,
        "org_id": job.org_id,
        "created_at": created_at.timestamp(),
    }


@app.get("/job/{job_id}")
def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Poll this endpoint to get real-time progress of an email dispatch job."""
    job = db.query(models.EmailJob).filter(
        models.EmailJob.id == job_id,
        models.EmailJob.owner_id == current_user.id,
    ).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    result = _job_payload(job)
    return {key: value for key, value in result.items() if key != "owner_id"}


# ── Authentication Routes ──────────────────────────────────────

class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=72)
    full_name: Optional[str] = Field(default=None, max_length=255)
    bootstrap_token: Optional[str] = Field(default=None, max_length=256)
    invite_code: Optional[str] = Field(default=None, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=72)


def _signup_mode() -> str:
    """Who may create an account once the first admin exists: open, invite or closed."""
    if os.getenv("SIGNUP_OPEN", "").strip().lower() in {"1", "true", "yes"}:
        return "open"
    if _invite_codes():
        return "invite"
    return "closed"


def _invite_codes() -> List[str]:
    return [code.strip() for code in os.getenv("SIGNUP_INVITE_CODES", "").split(",") if code.strip()]


def _valid_invite_code(supplied: Optional[str]) -> bool:
    supplied = (supplied or "").strip()
    if not supplied:
        return False
    matched = False
    for code in _invite_codes():          # compare against every code: no early exit
        if hmac.compare_digest(supplied.encode("utf-8"), code.encode("utf-8")):
            matched = True
    return matched


@app.post("/auth/register")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Create an account.

    The first account is the deployment's admin: in production it needs
    BOOTSTRAP_ADMIN_TOKEN. After that, an account needs a valid invite code
    (SIGNUP_INVITE_CODES), or anyone may sign up if SIGNUP_OPEN=true; with
    neither set, signup stays closed.
    Password requirements: minimum 8 characters.
    Stored as bcrypt hash — the plain password never touches the database.
    """
    # Every attempt counts, right deployment code or not, so the code cannot be guessed.
    register_ip = ratelimit.client_ip(request)
    ratelimit.enforce((ratelimit.REGISTER_BY_IP, register_ip))
    ratelimit.REGISTER_BY_IP.record(register_ip)
    first_user = db.query(models.User.id).first() is None
    if first_user:
        if os.getenv("ENVIRONMENT", "").lower() == "production" or os.getenv("RENDER"):
            expected_token = os.getenv("BOOTSTRAP_ADMIN_TOKEN", "")
            supplied_token = payload.bootstrap_token or ""
            if not expected_token or not hmac.compare_digest(supplied_token, expected_token):
                raise HTTPException(status_code=403, detail="Initial account setup is not authorized.")
    elif access_requests.is_invite_token(payload.invite_code):
        # A personal invite from an approved access request: single use, tied to one email address.
        invite = access_requests.find_invite(db, payload.invite_code)
        if invite is None or invite.email != payload.email.strip().lower():
            raise HTTPException(
                status_code=403,
                detail="This invite link is invalid, has expired, was already used, or belongs to a different email address.",
            )
    else:
        mode = _signup_mode()
        if mode == "closed":
            raise HTTPException(status_code=403, detail="Signups are closed. Ask the owner for an invite.")
        if mode == "invite" and not _valid_invite_code(payload.invite_code):
            raise HTTPException(status_code=403, detail="A valid invite code is required to sign up.")
    if len(payload.password.encode("utf-8")) > 72:
        raise HTTPException(status_code=400, detail="Password must be at most 72 UTF-8 bytes.")
    if len(payload.password) < 8:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters."
        )

    email = payload.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Invalid email address.")

    user = models.User(
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        is_active=True,
    )
    try:
        if first_user:
            # A unique database claim serializes the first-registration race even
            # when requests land on separate processes.
            db.add(models.BootstrapClaim(id=1))
            db.flush()
        db.add(user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if first_user and db.query(models.User.id).first() is not None:
            raise HTTPException(
                status_code=400,
                detail="Initial administrator setup has already been completed. Use /auth/login to sign in.",
            ) from exc
        raise HTTPException(
            status_code=400,
            detail="An account with this email already exists. Sign in instead.",
        ) from exc
    db.refresh(user)
    if not first_user and access_requests.is_invite_token(payload.invite_code):
        used = access_requests.find_invite(db, payload.invite_code)
        if used is not None:
            access_requests.mark_registered(db, used)

    token = create_access_token(email=user.email)
    return {
        "message": "Account created successfully.",
        "access_token": token,
        "token_type": "bearer",
        "user": {"email": user.email, "full_name": user.full_name},
    }


@app.post("/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Login with email + password. Returns a JWT access token.

    The token is valid for 24 hours. Store it in localStorage.
    Send it as: Authorization: Bearer <token> on every protected request.

    Why we don't use cookies here:
    Cookies require CSRF protection. Bearer tokens in localStorage
    require XSS protection. For an admin-only tool, localStorage + Bearer
    is simpler and sufficient.
    """
    email = payload.email.strip().lower()
    ip = ratelimit.client_ip(request)
    # Failed attempts are counted per account and per address, unknown emails
    # included, so the limit reveals nothing about which accounts exist.
    ratelimit.enforce((ratelimit.LOGIN_BY_ACCOUNT, email), (ratelimit.LOGIN_BY_IP, ip))
    if len(payload.password.encode("utf-8")) > 72:
        ratelimit.LOGIN_BY_ACCOUNT.record(email)
        ratelimit.LOGIN_BY_IP.record(ip)
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    user = db.query(models.User).filter(models.User.email == email).first()

    # Same error for wrong email AND wrong password — prevents user enumeration.
    # If we said "email not found" vs "wrong password", attackers could
    # confirm which emails have accounts.
    if not user or not verify_password(payload.password, user.hashed_password):
        ratelimit.LOGIN_BY_ACCOUNT.record(email)
        ratelimit.LOGIN_BY_IP.record(ip)
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )
    ratelimit.LOGIN_BY_ACCOUNT.clear(email)

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    token = create_access_token(email=user.email)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"email": user.email, "full_name": user.full_name},
    }


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


def _send_reset_email(email: str, name: str, link: str) -> None:
    """Send the reset link. Runs after the response so timing never reveals whether
    the address has an account, and a mail failure is logged, not shown."""
    db = SessionLocal()
    try:
        minutes = RESET_TOKEN_EXPIRE_MINUTES
        text_body = (
            f"Hi {name or 'there'},\n\n"
            f"Use this link to choose a new CertifyPro password. It works once and expires in {minutes} minutes:\n\n"
            f"{link}\n\n"
            "If you did not ask for this, ignore this email. Your password has not changed."
        )
        html_body = build_branded_email(
            heading="Choose a new password",
            label="Account recovery",
            greeting=f"Hi {html_escape(name or 'there')},",
            body_html=f"Use the button below to choose a new CertifyPro password. It works once and expires in {minutes} minutes.",
            button_url=html_escape(link, quote=True),
            button_text="Reset password",
            notes=["If you did not ask for this, ignore this email. Your password has not changed."],
            preheader=f"Reset link, valid for {minutes} minutes.",
        )
        send_account_email(email, name, "Reset your CertifyPro password", text_body, html_body, db)
    except Exception as exc:  # never surface mail errors to the caller
        logging.getLogger(__name__).warning("Password reset email failed: %s", exc)
    finally:
        db.close()


@app.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Email a one-time reset link. The answer is the same whether or not the address has an account."""
    email = payload.email.strip().lower()
    ip = ratelimit.client_ip(request)
    ratelimit.enforce((ratelimit.FORGOT_BY_ACCOUNT, email), (ratelimit.FORGOT_BY_IP, ip))
    ratelimit.FORGOT_BY_ACCOUNT.record(email)
    ratelimit.FORGOT_BY_IP.record(ip)
    user = db.query(models.User).filter(models.User.email == email).first()
    if user and user.is_active:
        base = os.getenv("VERIFY_BASE_URL", "http://localhost:8000").rstrip("/")
        link = f"{base}/reset-password?token={create_reset_token(user)}"
        background.add_task(_send_reset_email, user.email, user.full_name or "", link)
    return {"message": "If that email has an account, a reset link is on its way."}


@app.post("/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Set a new password from a reset link. Each link works once."""
    ip = ratelimit.client_ip(request)
    ratelimit.enforce((ratelimit.LOGIN_BY_IP, ip))
    user = user_for_reset_token(payload.token, db)
    if user is None:
        ratelimit.LOGIN_BY_IP.record(ip)
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired. Ask for a new one.")
    try:
        accounts.set_password(db, user.email, payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    ratelimit.LOGIN_BY_ACCOUNT.clear(user.email)
    return {"message": "Password updated. You can sign in now."}


@app.get("/auth/me")
def get_me(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Return current authenticated user info. Used by frontend to check login state."""
    is_admin = access_requests.is_platform_admin(db, current_user)
    return {
        "email": current_user.email,
        "full_name": current_user.full_name,
        "is_active": current_user.is_active,
        "is_admin": is_admin,
        "pending_access_requests": access_requests.pending_count(db) if is_admin else 0,
    }


@app.get("/auth/setup-required")
def setup_required(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Check if initial setup is needed (no admin account exists yet).
    Frontend calls this on load — shows register form if True.
    """
    has_user = db.query(models.User).first() is not None
    return {
        "setup_required": not has_user,
        # first_admin: no account yet; otherwise open / invite / closed.
        "signup": _signup_mode() if has_user else "first_admin",
    }


# ── Organization Routes ────────────────────────────────────────

class OrgCreateRequest(BaseModel):
    name: str
    slug: Optional[str] = None
    website: Optional[str] = None


def _slugify(text: str) -> str:
    """Convert org name to URL-safe slug. e.g. 'TechClub PICT' → 'techclub-pict'"""
    import re
    slug = text.lower().strip()
    slug = re.sub(r'[^a-z0-9\s-]', '', slug)
    slug = re.sub(r'[\s]+', '-', slug)
    slug = re.sub(r'-+', '-', slug).strip('-')
    return slug or "org"


@app.post("/organizations")
def create_organization(
    payload: OrgCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Create an organization for the current user.
    One user = one organization (for now).
    The org slug appears in public verification URLs.
    """
    if current_user.organization:
        raise HTTPException(
            status_code=400,
            detail="You already have an organization. Update it via PUT /organizations/me"
        )

    slug = payload.slug or _slugify(payload.name)

    # Ensure slug is unique
    existing = db.query(models.Organization).filter(
        models.Organization.slug == slug
    ).first()
    if existing:
        slug = f"{slug}-{current_user.id}"

    org = models.Organization(
        name=payload.name.strip(),
        slug=slug,
        website=payload.website,
        owner_id=current_user.id,
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "website": org.website,
        "created_at": org.created_at.isoformat(),
    }


@app.get("/organizations/me")
def get_my_organization(
    current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Get the current user's organization."""
    org = current_user.organization
    if not org:
        return {"organization": None, "setup_required": True}
    return {
        "organization": {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "website": org.website,
            "created_at": org.created_at.isoformat(),
        },
        "setup_required": False,
    }


@app.put("/organizations/me")
def update_organization(
    payload: OrgCreateRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Update the current user's organization details."""
    org = current_user.organization
    if not org:
        raise HTTPException(status_code=404, detail="No organization found. Create one first.")

    if payload.name:
        org.name = payload.name.strip()
    if payload.website is not None:
        org.website = payload.website
    if payload.slug:
        # Check slug uniqueness
        existing = db.query(models.Organization).filter(
            models.Organization.slug == payload.slug,
            models.Organization.id != org.id,
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="Slug already taken.")
        org.slug = payload.slug

    db.commit()
    db.refresh(org)
    return {"id": org.id, "name": org.name, "slug": org.slug, "website": org.website}

allowed_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "Idempotency-Key"],
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: blob:; font-src 'self' https://fonts.gstatic.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; script-src 'self' 'unsafe-inline'; "
        "connect-src 'self' " + " ".join(allowed_origins) + "; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
    )
    if os.getenv("ENVIRONMENT", "").lower() == "production" or os.getenv("RENDER"):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        response.headers.setdefault("Cache-Control", "no-store")
    return response

# Serve built frontend assets (Vite build outputs to app/static)
static_root = PROJECT_ROOT / "app" / "static"
index_path = static_root / "index.html"
assets_dir = static_root / "assets"
if assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

# Public landing page, built in the separate CertifyPro_Landing project and copied here
# by its sync_to_backend.py. "/landing" redirects to "/landing/" so relative asset paths resolve.
landing_dir = static_root / "landing"
if (landing_dir / "index.html").is_file():
    app.mount("/landing", StaticFiles(directory=landing_dir, html=True), name="landing")


def _serve_app() -> FileResponse:
    """Serve the SPA index.html; used by /, /setup, /editor."""
    if not index_path.exists():
        raise HTTPException(
            status_code=503,
            detail="Frontend not built. Run: cd frontend && npm install && npm run build",
        )
    headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
    }
    return FileResponse(index_path, headers=headers)


_LANDING_RELATIVE = re.compile(r'(href|src|srcset|content)="(assets/|docs/|privacy/)')


def _landing_home_html() -> Optional[str]:
    """The landing page for the site root.

    The landing files use paths relative to /landing/. Served at "/", those are
    rewritten to absolute /landing/... paths (anchors such as #how stay as they
    are, so in-page links keep working), the social image gets a full URL and a
    canonical link is added.
    """
    page = landing_dir / "index.html"
    if not page.is_file():
        return None
    html = page.read_text(encoding="utf-8")
    html = _LANDING_RELATIVE.sub(lambda m: f'{m.group(1)}="/landing/{m.group(2)}', html)
    site = os.getenv("VERIFY_BASE_URL", "").strip().rstrip("/")
    if site.startswith("https://"):
        html = html.replace('content="/landing/assets/img/og.png"', f'content="{site}/landing/assets/img/og.png"')
        html = html.replace("</head>", f'  <link rel="canonical" href="{site}/">\n</head>', 1)
    return html


@app.get("/", include_in_schema=False)
def site_home() -> Response:
    """certifypro.cv lands on the marketing page; the product lives at /login and /dashboard."""
    html = _landing_home_html()
    if html is None:
        return _serve_app()
    return HTMLResponse(html, headers={"Cache-Control": "public, max-age=300"})


@app.get("/dashboard", include_in_schema=False)
def ui_dashboard() -> FileResponse:
    return _serve_app()


@app.get("/login", include_in_schema=False)
def ui_login() -> FileResponse:
    return _serve_app()


@app.get("/signup", include_in_schema=False)
def ui_signup() -> FileResponse:
    return _serve_app()


@app.get("/access-requests", include_in_schema=False)
def ui_access_requests() -> FileResponse:
    return _serve_app()


@app.get("/robots.txt", include_in_schema=False)
def robots_txt() -> Response:
    site = os.getenv("VERIFY_BASE_URL", "").strip().rstrip("/")
    lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /landing/",
        "Disallow: /dashboard",
        "Disallow: /login",
        "Disallow: /signup",
        "Disallow: /access-requests",
        "Disallow: /reset-password",
        "Disallow: /claim/",
        "Disallow: /verify/",
        "Disallow: /auth/",
        "Disallow: /api/",
    ]
    if site:
        lines.append(f"Sitemap: {site}/sitemap.xml")
    return Response("\n".join(lines) + "\n", media_type="text/plain")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml() -> Response:
    site = os.getenv("VERIFY_BASE_URL", "").strip().rstrip("/")
    paths = ["/", "/landing/docs/", "/landing/privacy/"]
    urls = "".join(f"<url><loc>{html_escape(site + p)}</loc></url>" for p in paths)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return Response(xml, media_type="application/xml")


@app.get("/reset-password")
def ui_reset_password() -> FileResponse:
    return _serve_app()


@app.get("/setup")
def ui_setup() -> FileResponse:
    return _serve_app()


@app.get("/editor")
def ui_editor() -> FileResponse:
    return _serve_app()


@app.get("/upload")
def ui_upload() -> FileResponse:
    return _serve_app()


@app.get("/participants")
def ui_participants() -> FileResponse:
    return _serve_app()


@app.get("/email-queue")
def ui_email_queue() -> FileResponse:
    return _serve_app()


@app.get("/certificates")
def ui_certificates() -> FileResponse:
    return _serve_app()


@app.get("/settings")
def ui_settings() -> FileResponse:
    return _serve_app()


@app.get("/integration-assets/google-forms.gs")
def google_forms_integration_script() -> FileResponse:
    """Download the public starter script; it contains no account secrets."""
    script_path = PROJECT_ROOT / "integrations" / "google-apps-script" / "Code.gs"
    if not script_path.is_file():
        raise HTTPException(status_code=404, detail="Google Forms starter script is unavailable.")
    return FileResponse(script_path, filename="Code.gs", media_type="text/plain")


@app.get("/template-preview")
def template_preview(current_user: models.User = Depends(get_current_user)) -> Response:
    headers = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
    tpl_path = get_effective_template_path(current_user.organization)
    if not tpl_path.exists():
        raise HTTPException(status_code=404, detail="Template not found")
    return FileResponse(tpl_path, headers=headers)

@app.delete("/template")
def delete_template(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)) -> Dict[str, Any]:
    org = current_user.organization
    if org:
        org_templates.delete_org_template(db, org)
    # The shared default background is read-only; the organization falls back to it.
    return {"status": "ok", "template_set": False}


@app.post("/upload-template")
def upload_template(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Upload a new PNG template for certificates and save it for the current organization.
    """
    org = current_user.organization
    if org is None:
        raise HTTPException(status_code=409, detail="Create your organization before uploading a template.")
    if not file.filename or not file.filename.lower().endswith((".png", ".jpg", ".jpeg")):
        raise HTTPException(status_code=400, detail="Template must be a PNG or JPEG image.")
    content = file.file.read(10 * 1024 * 1024 + 1)
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Template must be 10 MB or smaller.")
    try:
        with Image.open(io.BytesIO(content)) as probe:
            if probe.format not in {"PNG", "JPEG"}:
                raise HTTPException(status_code=400, detail="Template must contain a PNG or JPEG image.")
            if probe.width < 1 or probe.height < 1 or probe.width * probe.height > 40_000_000:
                raise HTTPException(status_code=400, detail="Template dimensions are too large.")
            probe.verify()
        with Image.open(io.BytesIO(content)) as source:
            image = source.convert("RGBA" if "A" in source.getbands() else "RGB")
            output = io.BytesIO()
            image.save(output, format="PNG", optimize=True)

        data_bytes = output.getvalue()
        try:
            org_templates.save_org_template(db, org, data_bytes)
        except org_templates.TemplateStorageError as exc:
            raise HTTPException(
                status_code=503,
                detail="Template could not be saved to storage. Please try again.",
            ) from exc
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail="The uploaded file is not a valid supported image.") from exc

    return {"status": "ok", "template_set": True}

# Pydantic models for layout configuration and live preview
class LayoutConfig(BaseModel):
    name_x: float = 297.5
    name_y: float = 421.0
    font_size: int = 32
    font_family: str = "Sans"
    color: str = "#000000"
    max_width: int = 500

class PreviewLiveRequest(BaseModel):
    name: str = "John Doe"
    layout: LayoutConfig


class SendEmailsRequest(BaseModel):
    subject: Optional[str] = Field(default=None, max_length=200)
    message_body: Optional[str] = Field(default=None, max_length=10000)


class IntegrationKeyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class AutomatedIssueRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=320)
    backup_email: Optional[str] = Field(default=None, max_length=320)
    display_name: Optional[str] = Field(default=None, max_length=255)
    event_name: Optional[str] = Field(default=None, max_length=255)
    document_type: Optional[str] = Field(default="certificate", max_length=50)
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Dynamic extra document fields")


class GoogleSheetSyncRequest(BaseModel):
    sheet_url: str = Field(..., description="Public or shared Google Sheets URL or Sheet ID")
    auto_generate: bool = Field(default=True, description="Generate PDFs immediately for newly imported participants")
    auto_dispatch: bool = Field(default=False, description="Enqueue background email dispatch immediately")
    event_name: Optional[str] = Field(default=None, max_length=255, description="Optional default event name")
    subject: Optional[str] = Field(default=None, max_length=998, description="Email subject if auto_dispatch is true")
    message_body: Optional[str] = Field(default=None, max_length=10000, description="Email message if auto_dispatch is true")


class BatchIssueParticipant(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: Optional[str] = Field(default=None, max_length=320)
    backup_email: Optional[str] = Field(default=None, max_length=320)
    display_name: Optional[str] = Field(default=None, max_length=255)
    event_name: Optional[str] = Field(default=None, max_length=255)
    document_type: Optional[str] = Field(default="certificate", max_length=50)
    attributes: Optional[Dict[str, Any]] = Field(default=None, description="Dynamic extra document fields")


class BatchIssueRequest(BaseModel):
    participants: List[BatchIssueParticipant] = Field(..., min_length=1, max_length=500)
    auto_generate: bool = Field(default=True, description="Generate PDFs immediately")
    auto_dispatch: bool = Field(default=False, description="Enqueue background email dispatch immediately")
    subject: Optional[str] = Field(default=None, max_length=998)
    message_body: Optional[str] = Field(default=None, max_length=10000)


def _extract_google_sheet_csv_url(sheet_url: str) -> str:
    url = sheet_url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="Google Sheet URL cannot be empty.")

    # 1. Published sheets /spreadsheets/d/e/2PACX-.../pub
    pub_match = re.search(r"/spreadsheets/d/e/([a-zA-Z0-9-_]+)", url)
    if pub_match:
        pub_id = pub_match.group(1)
        gid_match = re.search(r"[#&?]gid=([0-9]+)", url)
        gid_param = f"&gid={gid_match.group(1)}" if gid_match else ""
        return f"https://docs.google.com/spreadsheets/d/e/{pub_id}/pub?output=csv{gid_param}"

    # 2. Standard Google Sheets URL /spreadsheets/d/<id>
    std_match = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if std_match:
        sheet_id = std_match.group(1)
        gid_match = re.search(r"[#&?]gid=([0-9]+)", url)
        gid = gid_match.group(1) if gid_match else "0"
        return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"

    # 3. Direct CSV export URL already formatted. It must be a Google Sheets address:
    # the server fetches it, so any other host would let a user probe internal services.
    if url.startswith("http://") or url.startswith("https://"):
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "docs.google.com" or parsed.port not in (None, 443):
            raise HTTPException(
                status_code=400,
                detail="Only Google Sheets links (https://docs.google.com/...) can be imported."
            )
        if "output=csv" in url or "format=csv" in url:
            return url
        raise HTTPException(
            status_code=400,
            detail="Unrecognized Google Sheets URL format. Please provide a standard Google Sheets link."
        )

    # 4. Raw Sheet ID
    if re.fullmatch(r"[a-zA-Z0-9-_]{20,}", url):
        return f"https://docs.google.com/spreadsheets/d/{url}/export?format=csv&gid=0"

    raise HTTPException(status_code=400, detail="Invalid Google Sheets URL or Sheet ID.")


_SHEET_MAX_BYTES = 5 * 1024 * 1024


def _is_google_sheet_host(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or ""
    return parsed.scheme == "https" and (host == "docs.google.com" or host.endswith(".googleusercontent.com"))


class _GoogleOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Google serves sheet exports through a redirect; never follow one anywhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_google_sheet_host(newurl):
            raise urllib.error.HTTPError(newurl, 400, "Redirect outside Google is not allowed", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_sheet_csv_bytes(csv_url: str) -> bytes:
    if not _is_google_sheet_host(csv_url):
        raise HTTPException(status_code=400, detail="Only Google Sheets links can be imported.")
    req = urllib.request.Request(
        csv_url,
        headers={"User-Agent": "CertifyPro-Sync/1.0 (+https://certifypro.org)"}
    )
    opener = urllib.request.build_opener(_GoogleOnlyRedirect())
    try:
        with opener.open(req, timeout=20) as resp:
            content = resp.read(_SHEET_MAX_BYTES + 1)
            if len(content) > _SHEET_MAX_BYTES:
                raise HTTPException(status_code=413, detail="The sheet is larger than 5 MB. Export fewer rows.")
            if not content:
                raise HTTPException(status_code=400, detail="Received empty content from the Google Sheet.")
            return content
    except urllib.error.HTTPError as err:
        if err.code in (401, 403):
            raise HTTPException(
                status_code=400,
                detail="Cannot access this Google Sheet. Ensure its sharing settings are set to 'Anyone with the link can view'."
            )
        elif err.code == 404:
            raise HTTPException(
                status_code=404,
                detail="Google Sheet not found. Please verify the URL."
            )
        raise HTTPException(
            status_code=400,
            detail=f"Google Sheets returned error HTTP {err.code}."
        )
    except urllib.error.URLError:
        raise HTTPException(
            status_code=502,
            detail="Failed to connect to Google Sheets. Verify network access and the Sheet URL."
        )


def _integration_key_hash(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def get_integration_key(
    api_key: str = Header(default="", alias="X-API-Key", max_length=100),
    db: Session = Depends(get_db),
) -> models.IntegrationKey:
    """Authenticate an automation request using a revocable hashed key."""
    if not api_key.startswith("cp_live_") or len(api_key) > 100:
        raise HTTPException(status_code=401, detail="Invalid integration credential.")
    key = db.query(models.IntegrationKey).filter(
        models.IntegrationKey.key_hash == _integration_key_hash(api_key),
        models.IntegrationKey.revoked_at.is_(None),
    ).first()
    if not key:
        raise HTTPException(status_code=401, detail="Invalid integration credential.")
    owner = db.query(models.User).filter(models.User.id == key.owner_id).first()
    if not owner or not owner.is_active:
        raise HTTPException(status_code=401, detail="Invalid integration credential.")
    now = datetime.utcnow()
    cutoff = now - timedelta(minutes=1)
    db.execute(text(
        "UPDATE integration_keys SET "
        "rate_window_count = CASE WHEN rate_window_started_at IS NULL "
        "OR rate_window_started_at < :cutoff THEN 1 ELSE rate_window_count + 1 END, "
        "rate_window_started_at = CASE WHEN rate_window_started_at IS NULL "
        "OR rate_window_started_at < :cutoff THEN :now ELSE rate_window_started_at END, "
        "last_used_at = :now "
        "WHERE id = :key_id AND revoked_at IS NULL"
    ), {"cutoff": cutoff, "now": now, "key_id": key.id})
    db.commit()
    db.refresh(key)
    if key.rate_window_count > 120:
        raise HTTPException(
            status_code=429,
            detail="Integration rate limit exceeded. Try again in the next minute.",
            headers={"Retry-After": "60"},
        )
    return key


@app.post("/api/v1/integration-keys")
def create_integration_key(
    payload: IntegrationKeyRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """Create a scoped automation key; the full secret is returned only once."""
    key_name = payload.name.strip()
    if not key_name:
        raise HTTPException(status_code=422, detail="Integration key name cannot be blank.")
    org_id = current_user.organization.id if current_user.organization else None
    active_count = db.query(models.IntegrationKey).filter(
        models.IntegrationKey.owner_id == current_user.id,
        models.IntegrationKey.revoked_at.is_(None),
    ).count()
    if active_count >= 10:
        raise HTTPException(status_code=409, detail="Revoke an unused integration key before creating another.")
    raw_key = "cp_live_" + secrets.token_urlsafe(32)
    key = models.IntegrationKey(
        owner_id=current_user.id,
        org_id=org_id,
        name=key_name,
        key_prefix=raw_key[:16],
        key_hash=_integration_key_hash(raw_key),
    )
    db.add(key)
    db.commit()
    db.refresh(key)
    return {"id": key.id, "name": key.name, "api_key": raw_key, "created_at": key.created_at.isoformat()}


@app.get("/api/v1/integration-keys")
def list_integration_keys(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> List[Dict[str, Any]]:
    keys = db.query(models.IntegrationKey).filter(
        models.IntegrationKey.owner_id == current_user.id
    ).order_by(models.IntegrationKey.created_at.desc()).all()
    return [{
        "id": key.id,
        "name": key.name,
        "prefix": key.key_prefix,
        "created_at": key.created_at.isoformat(),
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "revoked_at": key.revoked_at.isoformat() if key.revoked_at else None,
    } for key in keys]


@app.delete("/api/v1/integration-keys/{key_id}")
def revoke_integration_key(
    key_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    key = db.query(models.IntegrationKey).filter(
        models.IntegrationKey.id == key_id,
        models.IntegrationKey.owner_id == current_user.id,
    ).first()
    if not key:
        raise HTTPException(status_code=404, detail="Integration key not found.")
    if not key.revoked_at:
        key.revoked_at = datetime.utcnow()
        db.commit()
    return {"revoked": True, "id": key.id}


@app.post("/api/v1/credentials", status_code=202)
def issue_from_integration(
    payload: AutomatedIssueRequest,
    source_event_id: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    integration_key: models.IntegrationKey = Depends(get_integration_key),
) -> Dict[str, Any]:
    """Accept one external event and enqueue only its recipient for delivery."""
    name = payload.name.strip()
    email = payload.email.strip().lower()
    email_parts = email.split("@")
    if not name or len(email_parts) != 2 or not all(email_parts) or any(char.isspace() for char in email):
        raise HTTPException(status_code=422, detail="A valid recipient name and email are required.")

    existing_event = db.query(models.IntegrationEvent).filter(
        models.IntegrationEvent.integration_key_id == integration_key.id,
        models.IntegrationEvent.source_event_id == source_event_id,
    ).first()
    if existing_event:
        return {
            "accepted": True,
            "duplicate": True,
            "participant_id": existing_event.participant_id,
            "job_id": existing_event.job_id,
        }

    org_id = integration_key.org_id
    with _job_lock:
        # Recheck after acquiring the process lock so a simultaneous retry of
        # the same event returns its committed receipt instead of a false 409.
        existing_event = db.query(models.IntegrationEvent).filter(
            models.IntegrationEvent.integration_key_id == integration_key.id,
            models.IntegrationEvent.source_event_id == source_event_id,
        ).first()
        if existing_event:
            return {
                "accepted": True,
                "duplicate": True,
                "participant_id": existing_event.participant_id,
                "job_id": existing_event.job_id,
            }
        active_job = db.query(models.EmailJob).filter(
            models.EmailJob.status.in_(["queued", "running"]),
            models.EmailJob.org_id == org_id if org_id is not None else models.EmailJob.org_id.is_(None),
        ).first()
        if active_job:
            raise HTTPException(
                status_code=409,
                detail="An organization dispatch is active. Retry this event with the same Idempotency-Key.",
                headers={"Retry-After": "10"},
            )

        backup_email = (payload.backup_email or "").strip().lower() or None
        attrs_json = json.dumps(payload.attributes) if payload.attributes else None
        participant = models.Participant(
            name=name,
            display_name=(payload.display_name or "").strip() or name,
            email=email,
            backup_email=backup_email,
            event_name=(payload.event_name or "").strip() or None,
            document_type=(payload.document_type or "certificate").strip(),
            attributes_json=attrs_json,
            delivery_mode="email",
            org_id=org_id,
            verify_token=str(uuid.uuid4()),
            status="pending",
        )
        job_id = str(uuid.uuid4())
        job = models.EmailJob(
            id=job_id,
            owner_id=integration_key.owner_id,
            org_id=org_id,
            status="queued",
            total=1,
            target_participant_ids=json.dumps([]),
        )
        db.add(participant)
        db.flush()
        job.target_participant_ids = json.dumps([participant.id])
        db.add(job)
        db.add(models.IntegrationEvent(
            integration_key_id=integration_key.id,
            source_event_id=source_event_id,
            participant_id=participant.id,
            job_id=job_id,
        ))
        integration_key.last_used_at = datetime.utcnow()
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            replay = db.query(models.IntegrationEvent).filter(
                models.IntegrationEvent.integration_key_id == integration_key.id,
                models.IntegrationEvent.source_event_id == source_event_id,
            ).first()
            if replay:
                return {"accepted": True, "duplicate": True, "participant_id": replay.participant_id, "job_id": replay.job_id}
            raise HTTPException(status_code=409, detail="This event could not be queued. Retry with the same Idempotency-Key.")

        _active_jobs[org_id] = job_id

    return {"accepted": True, "duplicate": False, "participant_id": participant.id, "job_id": job_id}


@app.get("/api/v1/jobs/{job_id}")
def get_integration_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    integration_key: models.IntegrationKey = Depends(get_integration_key),
) -> Dict[str, Any]:
    job = db.query(models.EmailJob).filter(
        models.EmailJob.id == job_id,
        models.EmailJob.org_id == integration_key.org_id if integration_key.org_id is not None
        else models.EmailJob.org_id.is_(None),
    ).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    result = _job_payload(job)
    return {key: value for key, value in result.items() if key not in {"owner_id", "org_id"}}


@app.post("/api/v1/integrations/google-sheets/preview")
def preview_google_sheets_sync(
    payload: GoogleSheetSyncRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """Dry-run preview of participants from a live Google Sheet URL without committing."""
    csv_url = _extract_google_sheet_csv_url(payload.sheet_url)
    csv_bytes = _fetch_sheet_csv_bytes(csv_url)
    frame, _ = parse_participant_csv_bytes(csv_bytes)

    existing_emails = {
        email for (email,) in _participant_query(db, current_user)
        .with_entities(func.lower(models.Participant.email)).all()
        if email
    }
    preview_data = preview_participant_csv(frame, existing_emails)
    preview_data["sheet_url"] = payload.sheet_url
    preview_data["export_url"] = csv_url
    return preview_data


@app.post("/api/v1/integrations/google-sheets/sync")
def sync_google_sheets(
    payload: GoogleSheetSyncRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """
    Directly ingest participants from a live Google Sheet URL.
    Optionally auto-generates certificates and dispatches emails with zero human intervention.
    """
    csv_url = _extract_google_sheet_csv_url(payload.sheet_url)
    csv_bytes = _fetch_sheet_csv_bytes(csv_url)
    df, original_count = parse_participant_csv_bytes(csv_bytes)

    org = current_user.organization
    org_id = org.id if org else None

    # Clean and normalize rows
    df["name"] = df["name"].astype(str).str.strip()
    df["email"] = df["email"].astype(str).str.strip().str.lower()
    for col in ["name", "email"]:
        if col in df.columns:
            df = df[df[col].notna()]
            df = df[df[col].astype(str).str.strip() != ""]
            df = df[df[col].astype(str).str.lower() != "nan"]

    if "display_name" not in df.columns:
        df["display_name"] = df["name"]
    else:
        df["display_name"] = df["display_name"].astype(str).str.strip()
        df["display_name"] = df["display_name"].replace({"": None, "nan": None, "NaN": None})
        df["display_name"] = df["display_name"].fillna(df["name"])

    event_col_name = None
    for cand in ["event", "event_name", "event name", "course"]:
        if cand in df.columns:
            event_col_name = cand
            break

    seen_emails: set = set()
    new_participants: List[models.Participant] = []
    skipped = 0
    failed = 0

    for index, row in df.iterrows():
        email_val = str(row.get("email", "")).strip().lower()
        name_val = str(row.get("name", "")).strip()
        display_val = str(row.get("display_name", "")).strip() or name_val

        if event_col_name:
            row_event = str(row.get(event_col_name, "")).strip()
            row_event = None if row_event in ("", "nan", "None") else row_event
        else:
            row_event = None
        event_val = row_event or payload.event_name

        if (
            not name_val or len(name_val) > 255 or len(display_val) > 255
            or len(email_val) > 320 or "@" not in email_val
            or any(c.isspace() for c in email_val)
        ):
            failed += 1
            continue

        if email_val in seen_emails:
            skipped += 1
            continue

        existing = _participant_query(db, current_user).filter(
            func.lower(models.Participant.email) == email_val
        ).first()
        if existing:
            skipped += 1
            continue

        backup_cand = str(row.get("backup_email", "")).strip().lower()
        backup_val = None if backup_cand in ("", "nan", "none") else backup_cand

        std_cols = {"name", "email", "display_name", "backup_email", "event_name", "event", "course"}
        custom_attrs = {
            str(k): str(v)
            for k, v in row.items()
            if str(k).lower() not in std_cols and pd.notna(v) and str(v).strip() not in ("", "nan", "None")
        }
        attrs_json = json.dumps(custom_attrs) if custom_attrs else None

        participant = models.Participant(
            name=name_val,
            email=email_val,
            backup_email=backup_val,
            display_name=display_val,
            event_name=event_val,
            attributes_json=attrs_json,
            delivery_mode="email",
            status="pending",
            attempts=0,
            verify_token=str(uuid.uuid4()),
            org_id=org_id,
        )
        db.add(participant)
        seen_emails.add(email_val)
        new_participants.append(participant)

    db.commit()

    for p in new_participants:
        db.refresh(p)

    generated_count = 0
    if payload.auto_generate and new_participants:
        effective_layout = get_effective_layout(org)
        effective_tpl = get_effective_template_path(org)
        for p in new_participants:
            try:
                p_attrs = json.loads(p.attributes_json) if p.attributes_json else None
                storage_key, legacy_path = generate_certificate(
                    name=p.name,
                    email=p.email,
                    display_name=p.display_name,
                    verify_token=p.verify_token,
                    layout=effective_layout,
                    template_path=effective_tpl,
                    attributes=p_attrs,
                    org_id=p.org_id,
                )
                p.storage_key = storage_key
                p.certificate_file = os.path.basename(legacy_path) if legacy_path else None
                db.add(p)
                generated_count += 1
            except Exception:
                logger.warning("Could not auto-generate certificate for %s", p.email)
        db.commit()

    dispatch_job_id = None
    if payload.auto_dispatch and new_participants:
        target_ids = [p.id for p in new_participants]
        dispatch_job_id = str(uuid.uuid4())
        job = models.EmailJob(
            id=dispatch_job_id,
            owner_id=current_user.id,
            org_id=org_id,
            subject=payload.subject,
            message_body=payload.message_body,
            status="queued",
            total=len(target_ids),
            target_participant_ids=json.dumps(target_ids),
        )
        db.add(job)
        db.commit()

    return {
        "status": "ok",
        "sheet_url": payload.sheet_url,
        "summary": {
            "total_rows": int(original_count),
            "ingested": len(new_participants),
            "duplicates_skipped": skipped,
            "invalid": failed,
            "generated": generated_count,
            "auto_dispatched": bool(dispatch_job_id),
            "dispatch_job_id": dispatch_job_id,
        },
        "sample_participants": [
            {"id": p.id, "name": p.name, "email": p.email, "verify_token": p.verify_token}
            for p in new_participants[:10]
        ],
    }


@app.post("/api/v1/credentials/batch", status_code=202)
def issue_batch_credentials(
    payload: BatchIssueRequest,
    db: Session = Depends(get_db),
    key: models.IntegrationKey = Depends(get_integration_key),
) -> Dict[str, Any]:
    """
    High-throughput batch credential issuing API for enterprise connectors.
    Accepts up to 500 recipients per call with automated duplicate skipping.
    Authenticated and rate-limited exactly like the single-credential API.
    """
    org_id = key.org_id
    org = db.query(models.Organization).filter(models.Organization.id == org_id).first() if org_id else None

    seen_emails: set = set()
    new_participants: List[models.Participant] = []
    skipped = 0
    invalid = 0

    for item in payload.participants:
        name = item.name.strip()
        email = (item.email or "").strip().lower()
        if not name:
            invalid += 1
            continue

        if email:
            if "@" not in email or any(c.isspace() for c in email):
                invalid += 1
                continue
            if email in seen_emails:
                skipped += 1
                continue

            existing = db.query(models.Participant).filter(
                func.lower(models.Participant.email) == email,
                models.Participant.org_id == org_id if org_id is not None else models.Participant.org_id.is_(None)
            ).first()
            if existing:
                skipped += 1
                continue
            delivery_mode = "email"
            initial_status = "pending"
        else:
            email = None
            delivery_mode = "offline"
            initial_status = "pending"

        backup_email = (item.backup_email or "").strip().lower() or None
        attrs_json = json.dumps(item.attributes) if item.attributes else None

        participant = models.Participant(
            name=name,
            email=email,
            backup_email=backup_email,
            display_name=(item.display_name or "").strip() or name,
            event_name=(item.event_name or "").strip() or None,
            document_type=(item.document_type or "certificate").strip(),
            attributes_json=attrs_json,
            delivery_mode=delivery_mode,
            status=initial_status,
            attempts=0,
            verify_token=str(uuid.uuid4()),
            org_id=org_id,
        )
        db.add(participant)
        if email:
            seen_emails.add(email)
        new_participants.append(participant)

    db.commit()
    for p in new_participants:
        db.refresh(p)

    generated_count = 0
    if payload.auto_generate and new_participants:
        effective_layout = get_effective_layout(org)
        effective_tpl = get_effective_template_path(org)
        for p in new_participants:
            try:
                p_attrs = json.loads(p.attributes_json) if p.attributes_json else None
                storage_key, legacy_path = generate_certificate(
                    name=p.name,
                    email=p.email,
                    display_name=p.display_name,
                    verify_token=p.verify_token,
                    layout=effective_layout,
                    template_path=effective_tpl,
                    attributes=p_attrs,
                    org_id=p.org_id,
                )
                p.storage_key = storage_key
                p.certificate_file = os.path.basename(legacy_path) if legacy_path else None
                if not p.email:
                    p.status = "generated_offline"
                db.add(p)
                generated_count += 1
            except Exception:
                pass
        db.commit()

    dispatch_job_id = None
    if payload.auto_dispatch and new_participants:
        target_ids = [p.id for p in new_participants]
        dispatch_job_id = str(uuid.uuid4())
        job = models.EmailJob(
            id=dispatch_job_id,
            owner_id=key.owner_id,
            org_id=org_id,
            subject=payload.subject,
            message_body=payload.message_body,
            status="queued",
            total=len(target_ids),
            target_participant_ids=json.dumps(target_ids),
        )
        db.add(job)
        db.commit()

    key.last_used_at = datetime.utcnow()
    db.commit()

    return {
        "accepted": True,
        "summary": {
            "total_submitted": len(payload.participants),
            "ingested": len(new_participants),
            "duplicates_skipped": skipped,
            "invalid": invalid,
            "generated": generated_count,
            "auto_dispatched": bool(dispatch_job_id),
            "dispatch_job_id": dispatch_job_id,
        },
        "participant_ids": [p.id for p in new_participants],
    }

@app.get("/layout")
def get_layout(current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    # Return organization-scoped layout if configured, otherwise fallback to default
    return get_effective_layout(current_user.organization)


@app.post("/layout")
def post_layout(payload: Dict[str, Any], db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)) -> Dict[str, Any]:
    org = current_user.organization
    if org is None:
        raise HTTPException(status_code=409, detail="Create your organization before saving a layout.")
    current_layout = get_effective_layout(org)
    for key, low, high in (("name_x", 0, 1), ("name_y", 0, 1), ("font_size", 0.005, 0.2), ("max_width", 0.05, 1)):
        try:
            value = float(payload.get(key, current_layout.get(key)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"Invalid layout value: {key}")
        if not low <= value <= high:
            raise HTTPException(status_code=400, detail=f"Layout value {key} is out of range")
    color = str(payload.get("color", "#000000"))
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise HTTPException(status_code=400, detail="Layout color must be a six-digit hex color")
    # Stored on the organization only; the shared layout.json default is never rewritten.
    saved = merge_layout(payload)
    org.custom_layout = json.dumps(saved)
    db.add(org)
    db.commit()

    # Regenerate all existing participants with the new layout
    participants = _participant_query(db, current_user).all()
    logger.info("Regenerating certificates after layout update for %s participant records", len(participants))
    effective_layout = get_effective_layout(org)
    effective_tpl = get_effective_template_path(org)
    if getattr(db, 'is_active', True): # Ensure db session is fine
        for p in participants:
            try:
                storage_key, legacy_path = generate_certificate(
                    name=p.name,
                    email=p.email,
                    display_name=p.display_name,
                    verify_token=p.verify_token,
                    layout=effective_layout,
                    template_path=effective_tpl,
                    attributes=_participant_attributes(p),
                    org_id=p.org_id,
                )
                p.storage_key = storage_key
                p.certificate_file = os.path.basename(legacy_path) if legacy_path else None
                db.add(p)
            except Exception:
                logger.warning("Certificate regeneration failed for participant id %s", p.id)
        db.commit()

    return {"status": "ok", "layout": saved}


@app.get("/preview")
def preview(name: str, current_user: models.User = Depends(require_organization)) -> Response:
    """
    Generate a preview certificate PDF for a given name using SAVED layout and template.
    """
    n = (name or "").strip()
    if not n:
        raise HTTPException(status_code=400, detail="Query param 'name' is required.")

    org = current_user.organization
    layout = get_effective_layout(org)
    tpl_path = get_effective_template_path(org)
    pdf_bytes = render_certificate_pdf_bytes(name=n, layout=layout, template_path=tpl_path)
    return Response(content=pdf_bytes, media_type="application/pdf")


@app.post("/preview-live")
def preview_live(request: PreviewLiveRequest, current_user: models.User = Depends(require_organization)) -> Response:
    """
    Generate a preview certificate PDF using PROVIDED layout (unsaved state) and org template.
    """
    name = request.name.strip()
    layout_dict = request.layout.model_dump() # Convert Pydantic model to dict
    if not layout_dict:
        raise HTTPException(status_code=400, detail="Layout data is required")

    org = current_user.organization
    tpl_path = get_effective_template_path(org)
    pdf_bytes = render_certificate_pdf_bytes(name=name, layout=layout_dict, template_path=tpl_path)
    return Response(content=pdf_bytes, media_type="application/pdf")


@app.get("/download-certificates")
def download_certificates(db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> StreamingResponse:
    """
    Download a ZIP archive of the organization's certificate PDFs.

    PDFs come from durable storage (R2 / Neon Object Storage); on a local
    backend, or for older records, the file in generated/ is used.
    """
    import zipfile
    storage = get_certificate_storage()
    buf = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    added = 0
    used_names: set = set()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for participant in _participant_query(db, current_user).all():
            data = None
            arcname = None
            if participant.storage_key:
                try:
                    data = storage.get_file(participant.storage_key)
                    arcname = Path(participant.storage_key).name
                except FileNotFoundError:
                    data = None
                except Exception:
                    logger.exception("Could not read stored certificate %s", participant.storage_key)
                    data = None
            if data is None and participant.certificate_file:
                local = GENERATED_DIR / os.path.basename(participant.certificate_file)
                if local.is_file():
                    data = local.read_bytes()
                    arcname = local.name
            if data is None or not arcname or arcname in used_names:
                continue
            used_names.add(arcname)
            zf.writestr(arcname, data)
            added += 1
    if not added:
        buf.close()
        raise HTTPException(status_code=404, detail="No generated PDF certificates found.")
    buf.seek(0)
    def stream_zip():
        try:
            while chunk := buf.read(1024 * 1024):
                yield chunk
        finally:
            buf.close()
    headers = {
        "Content-Disposition": 'attachment; filename="certificates.zip"'
    }
    return StreamingResponse(stream_zip(), media_type="application/zip", headers=headers)
@app.get("/generated/{filename}")
def download_generated_file(
    filename: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Response:
    """Serve an organizer's PDF only after confirming it belongs to their organization."""
    safe = Path(filename).name
    if safe != filename or Path(safe).suffix.lower() != ".pdf":
        raise HTTPException(status_code=404, detail="File not found.")
    
    # Find participant by old certificate_file or construct storage_key
    participant = _participant_query(db, current_user).filter(
        or_(
            models.Participant.certificate_file == safe,
            models.Participant.storage_key.like(f"%/{safe}")
        )
    ).first()
    
    if not participant:
        raise HTTPException(status_code=404, detail="File not found.")
    
    storage = get_certificate_storage()
    
    # Try storage_key first (new), fallback to certificate_file (legacy)
    storage_key = participant.storage_key
    if not storage_key and participant.certificate_file:
        # Legacy path: convert to storage key
        storage_key = f"certificates/org_{participant.org_id}/{Path(participant.certificate_file).name}"
    
    if not storage_key or not storage.file_exists(storage_key):
        # Final fallback: try local file for backward compatibility
        path = (GENERATED_DIR / safe).resolve()
        if path.parent == GENERATED_DIR.resolve() and path.is_file():
            return FileResponse(
                path,
                media_type="application/pdf",
                filename=safe,
                headers={"Cache-Control": "private, no-store"},
            )
        raise HTTPException(status_code=404, detail="File not found.")
    
    # Serve from storage
    if os.getenv("STORAGE_BACKEND") == "local":
        # For local storage, serve directly
        try:
            content = storage.get_file(storage_key)
            return Response(
                content=content,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="{safe}"',
                    "Cache-Control": "private, no-store",
                }
            )
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail="File not found.")
    else:
        # For R2, redirect to signed URL
        from fastapi.responses import RedirectResponse
        signed_url = storage.get_signed_url(storage_key, expires_in=3600)
        return RedirectResponse(signed_url)


@app.get("/certificate/{token}/download")
def download_certificate_for_recipient(
    token: str,
    db: Session = Depends(get_db),
) -> Response:
    """Allow certificate recipients to download using their unguessable verification token."""
    participant = db.query(models.Participant).filter(
        models.Participant.verify_token == token
    ).first()
    if not participant:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    
    storage = get_certificate_storage()
    
    # Try storage_key first (new), fallback to certificate_file (legacy)
    storage_key = participant.storage_key
    if not storage_key and participant.certificate_file:
        # Legacy: try to construct storage key
        storage_key = f"certificates/org_{participant.org_id}/{Path(participant.certificate_file).name}"
    
    if not storage_key:
        raise HTTPException(status_code=404, detail="Certificate file not found.")
    
    # Try storage first
    if storage.file_exists(storage_key):
        if os.getenv("STORAGE_BACKEND") == "local":
            # Serve directly for local storage
            try:
                content = storage.get_file(storage_key)
                safe_name = Path(storage_key).name
                return Response(
                    content=content,
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": f'attachment; filename="{safe_name}"',
                        "Cache-Control": "private, no-store",
                    }
                )
            except FileNotFoundError:
                pass
        else:
            # Redirect to signed URL for R2
            from fastapi.responses import RedirectResponse
            signed_url = storage.get_signed_url(storage_key, expires_in=3600)
            return RedirectResponse(signed_url)
    
    # Final fallback: try legacy local file
    if participant.certificate_file:
        filename = participant.certificate_file
        safe = Path(filename).name
        path = (GENERATED_DIR / safe).resolve()
        if safe == filename and Path(safe).suffix.lower() == ".pdf" and \
           path.parent == GENERATED_DIR.resolve() and path.is_file():
            return FileResponse(
                path,
                media_type="application/pdf",
                filename=safe,
                headers={"Cache-Control": "private, no-store"},
            )
    
    raise HTTPException(status_code=404, detail="Certificate file not found.")

@app.get("/health")
def api_health() -> Dict[str, Any]:
    """Liveness probe: the application process can answer HTTP requests."""
    sender_email = os.getenv("SENDER_EMAIL")
    app_password = os.getenv("APP_PASSWORD")
    # Ready when there is a sender address and any way to send: an API provider
    # (Brevo/Resend, as on Render) or Gmail SMTP.
    api_provider = bool(os.getenv("BREVO_API_KEY") or os.getenv("RESEND_API_KEY"))
    credentials_ok = bool(sender_email and (app_password or api_provider))
    template_set = TEMPLATE_PATH.exists()
    return {
        "status": "ok",
        "template_set": template_set,
        "credentials_ok": credentials_ok,
    }


@app.get("/ready")
def api_readiness() -> Dict[str, Any]:
    """Readiness probe for database and configured local artifact storage."""
    checks = {"database": False, "storage": False}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        logger.exception("Database readiness check failed")

    checks["storage"] = DATA_DIR.is_dir() and os.access(DATA_DIR, os.R_OK | os.W_OK)
    if not all(checks.values()):
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    return {"status": "ready", "checks": checks}


def _org_email_template(db: Session, org_id: Optional[int]) -> str:
    """The email design an organization chose (the default when unset or unknown)."""
    if org_id is None:
        return email_templates.DEFAULT_TEMPLATE
    chosen = db.query(models.Organization.email_template).filter(models.Organization.id == org_id).scalar()
    return email_templates.normalize(chosen)


class EmailTemplateChoice(BaseModel):
    template: str


class EmailPreviewRequest(BaseModel):
    template: Optional[str] = None
    subject: Optional[str] = Field(default=None, max_length=200)
    message_body: Optional[str] = Field(default=None, max_length=10000)
    name: Optional[str] = Field(default=None, max_length=200)


@app.get("/email-templates")
def list_email_templates(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """The available certificate email designs and the one this organization uses."""
    return {
        "templates": email_templates.public_list(),
        "selected": _org_email_template(db, current_user.organization.id),
    }


@app.put("/email-template")
def choose_email_template(
    payload: EmailTemplateChoice,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """Choose the design used for every certificate email this organization sends."""
    if not email_templates.is_valid(payload.template):
        raise HTTPException(status_code=400, detail="Unknown email template.")
    org = current_user.organization
    org.email_template = email_templates.normalize(payload.template)
    db.commit()
    return {"selected": org.email_template}


@app.post("/email-preview")
def preview_email(
    payload: EmailPreviewRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """The real certificate email as HTML, for the dashboard preview. Nothing is sent."""
    from .email_service import _build_html_body

    template = payload.template if email_templates.is_valid(payload.template) else _org_email_template(db, current_user.organization.id)
    name = (payload.name or "").strip() or "Laukik Rathod"
    base = os.getenv("VERIFY_BASE_URL", "http://localhost:8000").rstrip("/")
    html = _build_html_body(
        display_name=name,
        subject=(payload.subject or "").strip() or "Your certificate is here",
        message_body=payload.message_body or "Thank you for being part of the event. Your certificate is attached.",
        certificate_name=name,
        claim_url=f"{base}/claim/preview",
        tracking_pixel_url=None,
        email_template=template,
    )
    return {"html": html, "template": email_templates.normalize(template)}


@app.get("/email-quota")
def get_email_quota_status(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """
    Get current email quota status for all configured providers.
    
    Returns:
        {
            "brevo": {"used": 42, "limit": 300, "remaining": 258},
            "resend": {"used": 10, "limit": 100, "remaining": 90},
            "total": {"used": 52, "limit": 400, "remaining": 348}
        }
    """
    from app.email_providers.dual_provider_service import DualProviderEmailService
    
    service = DualProviderEmailService(db)
    status = service.get_quota_status()
    
    return status


@app.get("/claim/{token}", response_class=HTMLResponse)
def claim_certificate(request: Request, token: str, db: Session = Depends(get_db)):
    """
    Recipient-facing certificate claim page.
    """
    participant = (
        db.query(models.Participant)
        .filter(models.Participant.verify_token == token)
        .first()
    )

    if not participant:
        return jinja_templates.TemplateResponse(
            request=request,
            name="verify_not_found.html",
            context={"message": "This link is invalid or the certificate does not exist."},
            status_code=404,
        )

    # Record first claim — only set once
    if not participant.claimed_at:
        participant.claimed_at = datetime.utcnow()
        db.commit()

    cert_name = participant.display_name or participant.name
    issued_date = participant.created_at.strftime("%B %d, %Y") if participant.created_at else "Unknown"
    expiry_date = participant.expires_at.strftime("%B %d, %Y") if participant.expires_at else None
    base_url = os.getenv("VERIFY_BASE_URL", "http://localhost:8002")
    verify_url = f"{base_url}/verify/{token}"
    claim_url = f"{base_url}/claim/{token}"

    issue_year = participant.created_at.year if participant.created_at else ""
    issue_month = participant.created_at.month if participant.created_at else ""
    expiry_year = participant.expires_at.year if participant.expires_at else ""
    expiry_month = participant.expires_at.month if participant.expires_at else ""
    event_label = participant.event_name or "Certificate"

    linkedin_add_url = (
        f"https://www.linkedin.com/profile/add?"
        f"startTask=CERTIFICATION_NAME"
        f"&name={urllib_quote(event_label)}"
        f"&organizationName=CertifyPro"
        f"&issueYear={issue_year}&issueMonth={issue_month}"
        f"&expirationYear={expiry_year}&expirationMonth={expiry_month}"
        f"&certUrl={urllib_quote(verify_url)}"
        f"&certId={token[:8]}"
    )

    linkedin_share_url = f"https://www.linkedin.com/sharing/share-offsite/?url={urllib_quote(verify_url)}"
    download_url = f"/certificate/{participant.verify_token}/download" if participant.certificate_file else None

    return jinja_templates.TemplateResponse(
        request=request,
        name="claim.html",
        context={
            "cert_name": cert_name,
            "event_label": event_label,
            "event_name": participant.event_name,
            "issued_date": issued_date,
            "expiry_date": expiry_date,
            "is_revoked": participant.is_revoked,
            "token": token,
            "token_short": token[:8].upper(),
            "claim_url": claim_url,
            "verify_url": verify_url,
            "download_url": download_url,
            "linkedin_add_url": linkedin_add_url,
            "linkedin_share_url": linkedin_share_url,
        },
        status_code=200,
    )


def _build_certificate_verification_payload(participant: models.Participant, token: str) -> Dict[str, Any]:
    now = datetime.utcnow()
    is_expired = bool(participant.expires_at and participant.expires_at < now)
    is_valid = not participant.is_revoked and not is_expired

    if participant.is_revoked:
        status_slug = "revoked"
        status_label = "Certificate Revoked"
    elif is_expired:
        status_slug = "expired"
        status_label = "Certificate Expired"
    else:
        status_slug = "verified"
        status_label = "Certificate Verified"

    cert_name = participant.display_name or participant.name
    issuer_name = participant.organization.name if participant.organization else "CertifyPro"
    issuer_slug = participant.organization.slug if participant.organization else None
    issuer_website = participant.organization.website if participant.organization else None

    base_url = os.getenv("VERIFY_BASE_URL", "http://localhost:8000").rstrip("/")
    verify_url = f"{base_url}/verify/{token}"
    claim_url = f"{base_url}/claim/{token}"
    download_url = f"{base_url}/certificate/{token}/download" if participant.certificate_file else None
    linkedin_share = f"https://www.linkedin.com/sharing/share-offsite/?url={urllib_quote(verify_url)}"

    issue_year = participant.created_at.year if participant.created_at else now.year
    issue_month = participant.created_at.month if participant.created_at else now.month
    linkedin_add_params = (
        f"startTask=CERTIFICATION_NAME"
        f"&name={urllib_quote(participant.event_name or cert_name)}"
        f"&organizationName={urllib_quote(issuer_name)}"
        f"&issueYear={issue_year}&issueMonth={issue_month}"
        f"&certUrl={urllib_quote(verify_url)}"
        f"&certId={urllib_quote(token)}"
    )
    linkedin_add_url = f"https://www.linkedin.com/profile/add?{linkedin_add_params}"

    return {
        "valid": is_valid,
        "status": status_slug,
        "status_label": status_label,
        "verify_token": token,
        "recipient": {
            "name": participant.name,
            "display_name": cert_name,
        },
        "credential": {
            "event_name": participant.event_name,
            "document_type": getattr(participant, "document_type", "certificate") or "certificate",
            "delivery_mode": getattr(participant, "delivery_mode", "email") or "email",
            "issued_at": participant.created_at.isoformat() if participant.created_at else None,
            "expires_at": participant.expires_at.isoformat() if participant.expires_at else None,
            "is_revoked": participant.is_revoked,
            "is_expired": is_expired,
            "lifecycle_status": participant.status,
            "attributes": json.loads(participant.attributes_json) if participant.attributes_json else {},
        },
        "issuer": {
            "name": issuer_name,
            "slug": issuer_slug,
            "website": issuer_website,
        },
        "links": {
            "verify_url": verify_url,
            "claim_url": claim_url,
            "download_pdf_url": download_url,
            "linkedin_share_url": linkedin_share,
            "linkedin_add_profile_url": linkedin_add_url,
        },
    }


@app.get("/api/v1/verify/{token}")
def verify_certificate_api(token: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    Headless public certificate verification endpoint.
    Returns structured SaaS verification details for modern SPAs, mobile apps, and verification services.
    """
    participant = (
        db.query(models.Participant)
        .filter(models.Participant.verify_token == token)
        .first()
    )
    if not participant:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    return _build_certificate_verification_payload(participant, token)


@app.get("/verify/{token}", response_class=HTMLResponse)
def verify_certificate(request: Request, token: str, db: Session = Depends(get_db)):
    """
    Public certificate verification endpoint.
    Supports both HTML rendering and JSON content negotiation.
    """
    participant = (
        db.query(models.Participant)
        .filter(models.Participant.verify_token == token)
        .first()
    )

    if "application/json" in request.headers.get("accept", "").lower():
        if not participant:
            raise HTTPException(status_code=404, detail="Certificate not found.")
        return Response(
            content=json.dumps(_build_certificate_verification_payload(participant, token)),
            media_type="application/json",
        )

    if not participant:
        return jinja_templates.TemplateResponse(
            request=request,
            name="verify_not_found.html",
            context={},
            status_code=404,
        )

    now = datetime.utcnow()
    cert_name = participant.display_name or participant.name

    if participant.is_revoked:
        return jinja_templates.TemplateResponse(
            request=request,
            name="verify_revoked.html",
            context={"cert_name": cert_name},
            status_code=200,
        )

    if participant.expires_at and participant.expires_at < now:
        expiry_str = participant.expires_at.strftime("%B %d, %Y")
        return jinja_templates.TemplateResponse(
            request=request,
            name="verify_expired.html",
            context={"cert_name": cert_name, "expiry_date": expiry_str},
            status_code=200,
        )

    status_color = "#10b981" if participant.status == "sent" else "#f59e0b"
    status_label = "Valid" if participant.status == "sent" else participant.status.title()
    issuer_name = participant.organization.name if participant.organization else "CertifyPro"
    issued_date = participant.created_at.strftime("%B %d, %Y") if participant.created_at else "Unknown"
    expiry_date = participant.expires_at.strftime("%B %d, %Y") if participant.expires_at else None

    download_url = f"/certificate/{participant.verify_token}/download" if participant.certificate_file else None
    verify_url_full = f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/verify/{token}"
    linkedin_share = f"https://www.linkedin.com/sharing/share-offsite/?url={urllib_quote(verify_url_full)}"

    return jinja_templates.TemplateResponse(
        request=request,
        name="verify.html",
        context={
            "cert_name": cert_name,
            "issuer_name": issuer_name,
            "event_name": participant.event_name,
            "issued_date": issued_date,
            "expiry_date": expiry_date,
            "status_label": status_label,
            "status_color": status_color,
            "token": token,
            "token_short": token[:8],
            "download_url": download_url,
            "linkedin_share": linkedin_share,
            "verify_url": verify_url_full,
        },
        status_code=200,
    )


@app.get("/status")
def get_status(db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> List[Dict[str, Any]]:
    participants = _participant_query(db, current_user).order_by(models.Participant.created_at.desc()).all()
    result: List[Dict[str, Any]] = []
    for p in participants:
        result.append(
            {
                "id": p.id,
                "name": p.name,
                "display_name": p.display_name,
                "email": p.email,
                "status": p.status,
                "error_message": p.error_message,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "last_sent_at": p.last_sent_at.isoformat() if p.last_sent_at else None,
                "attempts": p.attempts,
                "certificate_file": p.certificate_file,
                "verify_token": p.verify_token,
                "is_revoked": p.is_revoked,
                "expires_at": p.expires_at.isoformat() if p.expires_at else None,
                "event_name": p.event_name,
                "claimed_at": p.claimed_at.isoformat() if p.claimed_at else None,
                "email_opened_at": p.email_opened_at.isoformat() if p.email_opened_at else None,
            }        )
    return result


@app.post("/preview-import")
def preview_participant_import(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """Validate a CSV and show a bounded preview without creating records."""
    frame, _ = read_participant_csv(file)
    existing_emails = {
        email for (email,) in _participant_query(db, current_user)
        .with_entities(func.lower(models.Participant.email)).all()
        if email
    }

    return preview_participant_csv(frame, existing_emails)


def _process_upload(file: UploadFile, db: Session, current_user: models.User) -> Dict[str, Any]:
    df, total = read_participant_csv(file)
    sent = 0
    failed = 0
    skipped = 0

    for row in df.itertuples(index=False):
        name = str(getattr(row, "name", "")).strip()
        email = str(getattr(row, "email", "")).strip().lower()
        display_name = ""
        if hasattr(row, "display_name"):
            display_name = str(getattr(row, "display_name") or "").strip()
        if not display_name:
            display_name = name

        participant = None

        if (
            not name or not email or email == "nan" or len(name) > 255
            or len(display_name) > 255 or len(email) > 320 or "@" not in email
            or any(character.isspace() for character in email)
        ):
            failed += 1
            continue

        try:
            org_id = current_user.organization.id if current_user.organization else None
            duplicate_query = _participant_query(db, current_user).filter(func.lower(models.Participant.email) == email)
            if duplicate_query.first():
                skipped += 1
                continue
            participant = models.Participant(
                name=name,
                display_name=display_name,
                email=email,
                status="pending",
                certificate_file=None,
                verify_token=str(uuid.uuid4()),
                org_id=org_id,
            )
            db.add(participant)
            db.commit()
            db.refresh(participant)
            sent += 1

        except Exception as e:
            db.rollback()
            try:
                error_text = str(e)
                failed_participant = models.Participant(
                    name=name or "",
                    display_name=display_name or (name or ""),
                    email=email or "",
                    status="failed",
                    error_message=error_text,
                    certificate_file=None,
                    attempts=0,
                    verify_token=str(uuid.uuid4()),
                    org_id=current_user.organization.id if current_user.organization else None,
                )
                db.add(failed_participant)
                db.commit()
            except Exception:
                db.rollback()
            failed += 1

    return {
        "summary": {
            "total": int(total),
            "sent": sent,
            "failed": failed,
            "skipped": skipped,
        }
    }


@app.post("/generate-certificates")
def generate_certificates(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """
    Import CSV into the database for processing using pandas to_sql to ensure clean appending.
    """
    df, original_count = read_participant_csv(file)

    # Drop empty names/emails
    df["name"] = df["name"].astype(str).str.strip()
    df["email"] = df["email"].astype(str).str.strip().str.lower()
    # Filter out invalid rows (missing name or email)
    for col in ["name", "email"]:
        if col in df.columns:
            df = df[df[col].notna()]
            df = df[df[col].astype(str).str.strip() != ""]
            df = df[df[col].astype(str).str.lower() != "nan"]

    if "display_name" not in df.columns:
        df["display_name"] = df["name"]
    else:
        df["display_name"] = df["display_name"].astype(str).str.strip()
        df["display_name"] = df["display_name"].replace({"": None, "nan": None, "NaN": None})
        df["display_name"] = df["display_name"].fillna(df["name"])

    df["status"] = "pending"
    df["attempts"] = 0
    df["created_at"] = datetime.utcnow()
    df["last_sent_at"] = None
    df["certificate_file"] = None
    df["error_message"] = None

    cols = ["name", "email", "display_name", "status", "attempts", "created_at", "last_sent_at", "certificate_file", "error_message"]
    df_to_insert = df[[c for c in cols if c in df.columns]]

    processed_count = 0
    failed = 0
    skipped = int(original_count - len(df))
    seen_emails = set()

    # Get org_id for this user (nullable — backward compat with no-org state)
    org_id = current_user.organization.id if current_user.organization else None

    try:
        for index, row in df_to_insert.iterrows():
            try:
                email_val = row.get("email", "")
                name_val = str(row.get("name", "")).strip()
                display_name_val = str(row.get("display_name", "")).strip()
                email_val = str(email_val).strip().lower()
                if (
                    not name_val or len(name_val) > 255 or len(display_name_val) > 255
                    or len(email_val) > 320 or "@" not in email_val
                    or any(character.isspace() for character in email_val)
                ):
                    failed += 1
                    continue
                if email_val in seen_emails:
                    skipped += 1
                    continue
                # Scope duplicate check to this org
                dup_query = _participant_query(db, current_user).filter(
                    func.lower(models.Participant.email) == email_val
                )
                existing = dup_query.first()
                if existing:
                    skipped += 1
                    continue
                participant = models.Participant(
                    name=name_val,
                    email=email_val,
                    display_name=display_name_val or name_val,
                    status="pending",
                    attempts=0,
                    verify_token=str(uuid.uuid4()),
                    org_id=org_id,
                )
                db.add(participant)
                seen_emails.add(email_val)
                processed_count += 1
            except Exception:
                logger.warning("Could not process participant CSV row %s", int(index) + 2)
                failed += 1

        db.commit()
    except Exception:
        db.rollback()
        logger.error("Participant CSV import transaction failed.")
        processed_count = 0
        failed = len(df_to_insert)

    return {
        "summary": {
            "total": int(original_count),
            "processed": int(processed_count),
            "generated": int(processed_count),  # Alias for frontend
            "sent": int(processed_count),       # Alias for legacy UI
            "failed": failed,
            "skipped": skipped,
        }
    }


@app.post("/upload")
def upload_csv(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    return _process_upload(file, db, current_user)


@app.post("/retry-failed")
def retry_failed(payload: SendEmailsRequest = None, db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    if _owner_has_active_job(db, current_user.id):
        raise HTTPException(status_code=409, detail="Wait for the active email dispatch to finish before retrying failed recipients.")

    failed_participants = (
        _participant_query(db, current_user)
        .filter(models.Participant.status == "failed")
        .all()
    )

    total = len(failed_participants)
    sent = 0
    still_failed = 0
    daily_limit = _org_daily_email_limit()
    org_id = current_user.organization.id
    if daily_limit and failed_participants and _org_emails_sent_today(db, org_id) >= daily_limit:
        raise HTTPException(
            status_code=429,
            detail=_email_limit_message(daily_limit),
            headers={"Retry-After": str(_seconds_until_utc_midnight())},
        )
    for participant in failed_participants:
        if daily_limit and _org_emails_sent_today(db, org_id) >= daily_limit:
            break  # the rest stay failed and can be retried tomorrow
        name = participant.name
        display_name = participant.display_name or participant.name
        email = participant.email

        try:
            storage_key, legacy_path = generate_certificate(
                name=name,
                email=email,
                display_name=display_name,
                verify_token=participant.verify_token,
                layout=get_effective_layout(participant.organization),
                template_path=get_effective_template_path(participant.organization),
                attributes=_participant_attributes(participant),
                org_id=participant.org_id,
            )
            
            # Update participant with new storage location
            participant.storage_key = storage_key
            participant.certificate_file = os.path.basename(legacy_path) if legacy_path else None

            provider_used = send_certificate_email(
                email_template=_org_email_template(db, participant.org_id),
                display_name=display_name,
                recipient_email=email,
                **_email_pdf_args(storage_key, legacy_path),
                certificate_name=name,
                subject=payload.subject if payload else None,
                message_body=payload.message_body if payload else None,
                claim_url=f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/claim/{participant.verify_token}" if participant.verify_token else None,
                tracking_pixel_url=f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/track/open/{participant.verify_token}" if participant.verify_token else None,
                db=db,
            )

            participant.status = "sent"
            participant.error_message = None
            participant.last_sent_at = datetime.utcnow()
            participant.attempts = (participant.attempts or 0) + 1

            attempt = models.SendAttempt(
                participant_id=participant.id,
                status="sent",
                error_message=None,
                provider=provider_used,
            )
            db.add(attempt)
            db.commit()
            sent += 1

            time.sleep(2)
        except Exception as e:
            db.rollback()
            try:
                error_text = str(e)
                participant.status = "failed"
                participant.error_message = error_text
                participant.last_sent_at = datetime.utcnow()
                participant.attempts = (participant.attempts or 0) + 1
                db.add(participant)

                attempt = models.SendAttempt(
                    participant_id=participant.id,
                    status="failed",
                    error_message=error_text,
                )
                db.add(attempt)
                db.commit()
            except Exception:
                db.rollback()
            still_failed += 1

    return {
        "summary": {
            "total_failed_before": total,
            "resent_successfully": sent,
            "still_failed": still_failed,
        }
    }


@app.post("/generate-pending")
def generate_pending(db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """
    Generate PDFs for all participants with status='pending' and certificate_file=None.
    """
    participants = (
        _participant_query(db, current_user)
        .filter(models.Participant.status == "pending")
        .filter(models.Participant.certificate_file == None)
        .all()
    )

    total = len(participants)
    generated = 0
    failed = 0
    # Render with this organization's own design, as the email job does.
    org = current_user.organization
    layout = get_effective_layout(org)
    template_path = get_effective_template_path(org)

    for p in participants:
        try:
            attrs = None
            if p.attributes_json:
                try:
                    attrs = json.loads(p.attributes_json)
                except (TypeError, ValueError):
                    attrs = None
            storage_key, legacy_path = generate_certificate(
                name=p.name,
                email=p.email,
                display_name=p.display_name,
                verify_token=p.verify_token,
                layout=layout,
                template_path=template_path,
                attributes=attrs,
                org_id=p.org_id,
            )
            p.storage_key = storage_key
            p.certificate_file = os.path.basename(legacy_path) if legacy_path else None
            db.commit()
            generated += 1
        except Exception as e:
            db.rollback()
            p.status = "failed"
            p.error_message = str(e)
            db.commit()
            failed += 1

    return {
        "summary": {
            "total_pending": total,
            "generated": generated,
            "failed": failed,
        }
    }


def _run_email_job(job_id: str, subject: Optional[str], message_body: Optional[str], org_id: Optional[int]) -> None:
    """
    Background worker: generates PDFs and sends emails for all pending participants.
    The job and per-recipient outcomes are committed so a restarted single
    worker can resume the participants that remain pending.
    """
    db = SessionLocal()
    worker_id = str(uuid.uuid4())
    try:
        now = datetime.utcnow()
        claimed = db.query(models.EmailJob).filter(
            models.EmailJob.id == job_id,
            or_(
                models.EmailJob.status == "queued",
                and_(models.EmailJob.status == "running", models.EmailJob.lease_expires_at <= now),
            ),
        ).update({
            models.EmailJob.status: "running",
            models.EmailJob.worker_id: worker_id,
            models.EmailJob.lease_expires_at: now + timedelta(seconds=_JOB_LEASE_SECONDS),
            models.EmailJob.updated_at: now,
        }, synchronize_session=False)
        if claimed != 1:
            db.rollback()
            return
        db.commit()
        job_record = db.query(models.EmailJob).filter(models.EmailJob.id == job_id).first()
        if not job_record:
            return

        pending_query = (
            db.query(models.Participant)
            .filter(models.Participant.status == "pending")
            .order_by(models.Participant.created_at.asc())
        )
        pending_query = pending_query.filter(
            models.Participant.org_id == org_id if org_id is not None
            else models.Participant.org_id.is_(None)
        )
        if job_record.target_participant_ids:
            target_ids = json.loads(job_record.target_participant_ids)
            if not isinstance(target_ids, list) or not all(isinstance(item, int) for item in target_ids):
                raise ValueError("Dispatch job contains invalid target participant IDs.")
            pending_query = pending_query.filter(models.Participant.id.in_(target_ids))
        pending_participants = pending_query.all()

        daily_limit = _org_daily_email_limit()
        for participant in pending_participants:
            if daily_limit and _org_emails_sent_today(db, org_id) >= daily_limit:
                job_record.last_error = (
                    f"Daily limit of {daily_limit} emails reached; the remaining recipients "
                    "stay pending until tomorrow (UTC)."
                )
                job_record.updated_at = datetime.utcnow()
                db.commit()
                break
            lease_now = datetime.utcnow()
            renewed = db.query(models.EmailJob).filter(
                models.EmailJob.id == job_id,
                models.EmailJob.status == "running",
                models.EmailJob.worker_id == worker_id,
            ).update({
                models.EmailJob.lease_expires_at: lease_now + timedelta(seconds=_JOB_LEASE_SECONDS),
                models.EmailJob.updated_at: lease_now,
            }, synchronize_session=False)
            if renewed != 1:
                db.rollback()
                return
            db.commit()

            name = participant.name
            display_name = participant.display_name or participant.name
            email = participant.email

            try:
                attrs = None
                if participant.attributes_json:
                    try:
                        attrs = json.loads(participant.attributes_json)
                    except Exception:
                        attrs = None

                # Pass verify_token so the QR code is drawn on the PDF
                storage_key, legacy_path = generate_certificate(
                    name=name,
                    email=email,
                    display_name=display_name,
                    verify_token=participant.verify_token,
                    layout=get_effective_layout(participant.organization),
                    template_path=get_effective_template_path(participant.organization),
                    attributes=attrs,
                    org_id=participant.org_id,
                )
                participant.storage_key = storage_key
                participant.certificate_file = os.path.basename(legacy_path) if legacy_path else None

                if not email:
                    # Offline participant: Certificate generated and stored; no email dispatch required
                    participant.status = "generated_offline"
                    participant.delivery_mode = "offline"
                    participant.error_message = None
                    participant.last_sent_at = datetime.utcnow()
                    participant.attempts = (participant.attempts or 0) + 1

                    attempt = models.SendAttempt(
                        participant_id=participant.id,
                        status="generated_offline",
                        error_message=None,
                    )
                    db.add(attempt)
                    db.add(participant)
                    job_record.sent += 1
                    job_record.updated_at = datetime.utcnow()
                    job_record.lease_expires_at = datetime.utcnow() + timedelta(seconds=_JOB_LEASE_SECONDS)
                    db.commit()
                    continue

                attempt_status = "sent"
                provider_used = None
                try:
                    provider_used = send_certificate_email(
                        email_template=_org_email_template(db, participant.org_id),
                        display_name=display_name,
                        recipient_email=email,
                        **_email_pdf_args(storage_key, legacy_path),
                        certificate_name=name,
                        subject=subject,
                        message_body=message_body,
                        claim_url=f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/claim/{participant.verify_token}" if participant.verify_token else None,
                        tracking_pixel_url=f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/track/open/{participant.verify_token}" if participant.verify_token else None,
                        db=db,
                    )
                    participant.status = "sent"
                    participant.delivery_mode = "email"
                    participant.error_message = None
                except Exception as primary_err:
                    primary_msg = str(primary_err)
                    backup = (participant.backup_email or "").strip().lower()
                    if backup and backup != email.strip().lower() and "@" in backup:
                        try:
                            backup_sub = f"[Backup Delivery: {name}] {subject}" if subject else f"Certificate for {name} (Backup Delivery)"
                            backup_body = f"Primary delivery to {email} failed ({primary_msg}). Routing credential to designated backup contact.\n\n" + (message_body or "")
                            provider_used = send_certificate_email(
                                email_template=_org_email_template(db, participant.org_id),
                                display_name=f"{display_name} (Backup Delivery)",
                                recipient_email=backup,
                                **_email_pdf_args(storage_key, legacy_path),
                                certificate_name=name,
                                subject=backup_sub,
                                message_body=backup_body,
                                claim_url=f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/claim/{participant.verify_token}" if participant.verify_token else None,
                                tracking_pixel_url=f"{os.getenv('VERIFY_BASE_URL', 'http://localhost:8002')}/track/open/{participant.verify_token}" if participant.verify_token else None,
                                db=db,
                            )
                            participant.status = "dispatched_to_backup"
                            participant.delivery_mode = "backup"
                            participant.error_message = f"Dispatched to backup {backup} after primary error: {primary_msg}"
                            attempt_status = "sent_to_backup"
                        except Exception as backup_err:
                            raise RuntimeError(f"Primary failed ({primary_msg}); Backup failed ({backup_err})") from backup_err
                    else:
                        raise primary_err

                participant.last_sent_at = datetime.utcnow()
                participant.attempts = (participant.attempts or 0) + 1

                attempt = models.SendAttempt(
                    participant_id=participant.id,
                    status=attempt_status,
                    error_message=participant.error_message,
                    provider=provider_used,
                )
                db.add(attempt)
                db.add(participant)
                job_record.sent += 1
                job_record.updated_at = datetime.utcnow()
                job_record.lease_expires_at = datetime.utcnow() + timedelta(seconds=_JOB_LEASE_SECONDS)
                db.commit()
                time.sleep(1)  # Respect Gmail rate limit

            except Exception as e:
                db.rollback()
                error_text = str(e)
                try:
                    # Rollback expires ORM state; reload the durable job before
                    # committing this recipient's failure and progress together.
                    job_record = db.query(models.EmailJob).filter(
                        models.EmailJob.id == job_id
                    ).first()
                    participant.status = "failed"
                    participant.error_message = error_text
                    participant.last_sent_at = datetime.utcnow()
                    participant.attempts = (participant.attempts or 0) + 1
                    db.add(participant)

                    attempt = models.SendAttempt(
                        participant_id=participant.id,
                        status="failed",
                        error_message=error_text,
                    )
                    db.add(attempt)
                    if job_record:
                        job_record.failed += 1
                        job_record.last_error = error_text
                        job_record.updated_at = datetime.utcnow()
                        job_record.lease_expires_at = datetime.utcnow() + timedelta(seconds=_JOB_LEASE_SECONDS)
                    db.commit()
                except Exception:
                    db.rollback()

    except Exception as error:
        db.rollback()
        try:
            db.query(models.EmailJob).filter(
                models.EmailJob.id == job_id,
                models.EmailJob.worker_id == worker_id,
                models.EmailJob.status == "running",
            ).update({
                models.EmailJob.status: "failed",
                models.EmailJob.last_error: f"Dispatch stopped: {error}",
                models.EmailJob.updated_at: datetime.utcnow(),
                models.EmailJob.lease_expires_at: None,
            }, synchronize_session=False)
            db.commit()
        except Exception as state_error:
            db.rollback()
            logger.error("Email job %s: could not persist failure state (%s)", job_id, type(state_error).__name__)

    finally:
        try:
            db.query(models.EmailJob).filter(
                models.EmailJob.id == job_id,
                models.EmailJob.status == "running",
                models.EmailJob.worker_id == worker_id,
            ).update({
                models.EmailJob.status: "completed",
                models.EmailJob.updated_at: datetime.utcnow(),
                models.EmailJob.lease_expires_at: None,
            }, synchronize_session=False)
            db.commit()
        except Exception as progress_error:
            logger.error("Email job %s: could not finalize status (%s)", job_id, type(progress_error).__name__)
        finally:
            db.close()
        with _job_lock:
            if _active_jobs.get(org_id) == job_id:
                _active_jobs.pop(org_id, None)


def resume_queued_email_jobs() -> None:
    """Poll durable jobs and start workers; DB leases prevent duplicate claims."""
    global _scheduler_started
    with _scheduler_lock:
        if _scheduler_started:
            return
        _scheduler_started = True

    def poll_queue() -> None:
        while not _scheduler_stop_event.is_set():
            db = SessionLocal()
            try:
                now = datetime.utcnow()
                jobs = db.query(models.EmailJob).filter(or_(
                    models.EmailJob.status == "queued",
                    and_(models.EmailJob.status == "running", models.EmailJob.lease_expires_at <= now),
                )).order_by(models.EmailJob.created_at.asc()).limit(20).all()
                job_args = [(job.id, job.subject, job.message_body, job.org_id) for job in jobs]
            except Exception:
                logger.exception("Dispatch scheduler poll failed")
                job_args = []
            finally:
                db.close()

            for args in job_args:
                job_id = args[0]
                with _job_lock:
                    if job_id in _scheduled_job_ids:
                        continue
                    _scheduled_job_ids.add(job_id)

                def run_scheduled_job(job_args: tuple) -> None:
                    try:
                        _run_email_job(*job_args)
                    finally:
                        with _job_lock:
                            _scheduled_job_ids.discard(job_args[0])

                try:
                    _worker_pool.submit(run_scheduled_job, args)
                except RuntimeError:
                    with _job_lock:
                        _scheduled_job_ids.discard(job_id)
                    logger.exception("Could not schedule email job")
            _scheduler_stop_event.wait(5)

    threading.Thread(target=poll_queue, name="email-job-scheduler", daemon=True).start()


def stop_email_workers() -> None:
    """Stop polling and let active workers finish without blocking shutdown."""
    _scheduler_stop_event.set()
    _worker_pool.shutdown(wait=False, cancel_futures=True)

@app.post("/send-emails")
def send_emails(
    payload: SendEmailsRequest = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """
    Kick off async email dispatch for all pending participants.
    Returns a job_id immediately. Frontend polls GET /job/{job_id} for progress.

    Why async? Sending 200 emails synchronously blocks the HTTP request for
    ~4 minutes and will time out on any real hosting platform.
    The background task pattern returns instantly and lets the user watch progress.
    """
    pending_count = (
        _participant_query(db, current_user)
        .filter(models.Participant.status == "pending")
        .count()
    )

    if pending_count == 0:
        return {"summary": {"total_pending_before": 0, "sent": 0, "failed": 0, "skipped": 0}}

    org_id = current_user.organization.id if current_user.organization else None
    daily_limit = _org_daily_email_limit()
    remaining_today = None
    if daily_limit:
        remaining_today = daily_limit - _org_emails_sent_today(db, org_id)
        if remaining_today <= 0:
            raise HTTPException(
                status_code=429,
                detail=_email_limit_message(daily_limit),
                headers={"Retry-After": str(_seconds_until_utc_midnight())},
            )
        pending_count = min(pending_count, remaining_today)
    subject = payload.subject if payload else None
    message_body = payload.message_body if payload else None
    job_id = _new_job(current_user.id, org_id, db, subject, message_body, pending_count)
    result: Dict[str, Any] = {"job_id": job_id, "total": pending_count}
    if daily_limit:
        result.update({"daily_limit": daily_limit, "remaining_today": remaining_today})
    return result


@app.delete("/participants")
def delete_participants(db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    if _owner_has_active_job(db, current_user.id):
        raise HTTPException(status_code=409, detail="Wait for the email dispatch to finish before deleting participants.")
    participants = _participant_query(db, current_user).all()
    participant_ids = [participant.id for participant in participants]
    filenames = {participant.certificate_file for participant in participants if participant.certificate_file}
    storage_keys = {participant.storage_key for participant in participants if participant.storage_key}
    if participant_ids:
        db.query(models.SendAttempt).filter(
            models.SendAttempt.participant_id.in_(participant_ids)
        ).delete(synchronize_session=False)
        # API idempotency receipts point at participants (NOT NULL foreign key);
        # PostgreSQL refuses to delete the participants while they exist.
        db.query(models.IntegrationEvent).filter(
            models.IntegrationEvent.participant_id.in_(participant_ids)
        ).delete(synchronize_session=False)
        _participant_query(db, current_user).delete(synchronize_session=False)
    db.commit()
    # Remove only files no other tenant still references.
    still_referenced = {
        row[0] for row in db.query(models.Participant.certificate_file)
        .filter(models.Participant.certificate_file.in_(filenames)).all()
    } if filenames else set()
    if GENERATED_DIR.exists():
        for filename in filenames - still_referenced:
            path = GENERATED_DIR / os.path.basename(filename)
            if path.is_file():
                path.unlink()
    # The durable copies hold recipients' names; remove them too.
    if storage_keys:
        storage = get_certificate_storage()
        for key in storage_keys:
            try:
                storage.delete_file(key)
            except FileNotFoundError:
                pass
            except Exception:
                logger.exception("Could not delete stored certificate %s", key)
    return {"status": "ok", "message": "All database records and PDF files cleared."}

@app.delete("/participants/{participant_id}")
def delete_participant(participant_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """Erase one person: their record, send history and stored certificate PDF.

    Used when someone asks for their data to be removed. Anyone who scans their
    old QR code afterwards sees "not found". This cannot be undone.
    """
    if _owner_has_active_job(db, current_user.id):
        raise HTTPException(status_code=409, detail="Wait for the email dispatch to finish before deleting a recipient.")
    p = _owned_participant(db, current_user, participant_id)
    filename, storage_key, name = p.certificate_file, p.storage_key, p.name
    db.query(models.SendAttempt).filter(models.SendAttempt.participant_id == p.id).delete(synchronize_session=False)
    db.query(models.IntegrationEvent).filter(models.IntegrationEvent.participant_id == p.id).delete(synchronize_session=False)
    db.delete(p)
    db.commit()
    if filename and GENERATED_DIR.exists():
        shared = db.query(models.Participant).filter(models.Participant.certificate_file == filename).first()
        path = GENERATED_DIR / os.path.basename(filename)
        if shared is None and path.is_file():
            path.unlink()
    if storage_key:
        try:
            get_certificate_storage().delete_file(storage_key)
        except FileNotFoundError:
            pass
        except Exception:
            logger.exception("Could not delete stored certificate %s", storage_key)
    return {"status": "ok", "message": f"{name}'s data has been erased"}


@app.post("/reset-status")
def reset_status(db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """Reset all participants to 'pending' to allow re-sending."""
    if _owner_has_active_job(db, current_user.id):
        raise HTTPException(status_code=409, detail="Wait for the email dispatch to finish before resetting statuses.")
    _participant_query(db, current_user).update({"status": "pending", "error_message": None}, synchronize_session=False)
    db.commit()
    return {"status": "ok", "message": "All participants reset to pending"}


# ── Certificate Management Endpoints ──────────────────────────

@app.post("/participants/{participant_id}/revoke")
def revoke_certificate(participant_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """
    Revoke a certificate. The PDF still exists but the verification
    page will show 'Certificate Revoked' when the QR is scanned.

    Why soft revocation (not deletion):
    Hard-deleting the participant row would make the QR code point to
    a 404 'not found' page — ambiguous. Revocation is explicit and
    trustworthy: it tells the verifier the certificate was intentionally
    invalidated by the issuer.
    """
    p = _owned_participant(db, current_user, participant_id)
    p.is_revoked = True
    db.commit()
    return {"status": "ok", "message": f"Certificate for {p.name} has been revoked"}


@app.post("/participants/{participant_id}/restore")
def restore_certificate(participant_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """Restore a previously revoked certificate back to valid state."""
    p = _owned_participant(db, current_user, participant_id)
    p.is_revoked = False
    db.commit()
    return {"status": "ok", "message": f"Certificate for {p.name} has been restored"}


@app.post("/participants/{participant_id}/resend")
def resend_certificate(participant_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """Queue one person's certificate to be sent again.

    The person goes back to "pending". The next send builds a fresh PDF, with the
    current verification address and design, and emails it. Nothing is sent here.
    """
    if _owner_has_active_job(db, current_user.id):
        raise HTTPException(status_code=409, detail="Wait for the email dispatch to finish before queueing a resend.")
    p = _owned_participant(db, current_user, participant_id)
    p.status = "pending"
    p.error_message = None
    db.commit()
    return {"status": "ok", "message": f"{p.name} is queued to be sent again"}


class SetExpiryRequest(BaseModel):
    expires_at: Optional[str] = None   # ISO date string: "2027-12-31"
    event_name: Optional[str] = None   # event label for the batch


@app.post("/participants/{participant_id}/expiry")
def set_expiry(
    participant_id: int,
    payload: SetExpiryRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_organization),
) -> Dict[str, Any]:
    """
    Set or clear the expiry date on a certificate.
    Pass expires_at as an ISO date string (e.g. '2027-12-31') or null to clear.
    """
    p = _owned_participant(db, current_user, participant_id)

    if payload.expires_at:
        try:
            p.expires_at = datetime.fromisoformat(payload.expires_at)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format. Use ISO format: 2027-12-31")
    else:
        p.expires_at = None

    if payload.event_name is not None:
        p.event_name = payload.event_name.strip() or None

    db.commit()
    return {
        "status": "ok",
        "expires_at": p.expires_at.isoformat() if p.expires_at else None,
        "event_name": p.event_name,
    }

@app.get('/debug-info')
def debug_info(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    count = _participant_query(db, current_user).count()
    return {"participant_count": count}


# ── Analytics Endpoint ─────────────────────────────────────────
# IMPORTANT: Must be defined BEFORE /claim/{token} and /verify/{token}
# because FastAPI matches routes in order. If /claim/{token} came first,
# GET /analytics would match it with token="analytics" → 404.

@app.get("/analytics")
def get_analytics(db: Session = Depends(get_db), current_user: models.User = Depends(require_organization)) -> Dict[str, Any]:
    """Per-batch analytics summary."""
    from sqlalchemy import func

    base_q = _participant_query(db, current_user)

    total   = base_q.count()
    sent    = base_q.filter(models.Participant.status == "sent").count()
    failed  = base_q.filter(models.Participant.status == "failed").count()
    pending = base_q.filter(models.Participant.status == "pending").count()
    opened  = base_q.filter(models.Participant.email_opened_at != None).count()   # noqa
    claimed = base_q.filter(models.Participant.claimed_at != None).count()         # noqa
    revoked = base_q.filter(models.Participant.is_revoked == True).count()         # noqa

    events_q = db.query(
        models.Participant.event_name,
        func.count(models.Participant.id).label("total"),
        func.sum(func.cast(models.Participant.status == "sent", SAInteger)).label("sent"),
        func.sum(func.cast(models.Participant.email_opened_at != None, SAInteger)).label("opened"),  # noqa
        func.sum(func.cast(models.Participant.claimed_at != None, SAInteger)).label("claimed"),       # noqa
    )
    org = current_user.organization
    events_q = events_q.filter(
        models.Participant.org_id == org.id if org else models.Participant.org_id.is_(None)
    )
    events_raw = events_q.group_by(models.Participant.event_name).all()

    events = [
        {
            "event_name": row.event_name or "Untagged",
            "total": row.total,
            "sent": row.sent or 0,
            "opened": row.opened or 0,
            "claimed": row.claimed or 0,
            "open_rate":  round((row.opened  or 0) / row.total * 100, 1) if row.total else 0,
            "claim_rate": round((row.claimed or 0) / row.total * 100, 1) if row.total else 0,
        }
        for row in events_raw
    ]

    return {
        "summary": {
            "total": total, "sent": sent, "pending": pending, "failed": failed,
            "email_opened": opened, "claimed": claimed, "revoked": revoked,
            "open_rate_pct":  round(opened  / sent * 100, 1) if sent else 0,
            "claim_rate_pct": round(claimed / sent * 100, 1) if sent else 0,
        },
        "by_event": events,
    }

# Minimal 1x1 transparent PNG — the tracking pixel.
# Pre-generated as bytes so we never hit disk for this hot path.
_TRACKING_PIXEL = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01'
    b'\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
    b'\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01'
    b'\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


@app.get("/track/open/{token}")
def track_email_open(token: str, db: Session = Depends(get_db)):
    """
    Email open tracking pixel endpoint.

    How it works:
    1. Every outgoing email contains an <img> tag pointing to this URL
    2. When the recipient's email client renders the email, it fetches this URL
    3. We record the timestamp as email_opened_at (first open only)
    4. We return a 1x1 transparent PNG — invisible to the recipient

    Limitations:
    - Email clients with image loading disabled won't trigger this
    - Some privacy-focused clients (Apple Mail Privacy Protection) pre-fetch
      all images, so opens may be over-counted for Apple Mail users
    - This is the same approach used by Mailchimp, SendGrid, and every
      major email platform

    Why serve it from our own server vs a CDN:
    We need to record the open in our database. The request must hit our server.
    """
    participant = (
        db.query(models.Participant)
        .filter(models.Participant.verify_token == token)
        .first()
    )

    # Record first open only — idempotent
    if participant and not participant.email_opened_at:
        participant.email_opened_at = datetime.utcnow()
        try:
            db.commit()
        except Exception:
            db.rollback()

    # Always return the pixel — even for unknown tokens
    # (don't leak whether a token is valid via 404)
    return Response(
        content=_TRACKING_PIXEL,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        }
    )



# ── End of file ───────────────────────────────────────────────
