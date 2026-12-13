"""Access requests: from a landing-page form to a personal, single-use invite.

How it works
1. A visitor fills in the request form on the landing page (public endpoint).
2. The visitor gets a confirmation email and the owner gets a notification.
3. The owner approves or declines in the dashboard (Access requests).
4. Approval emails a personal link, valid for 7 days and usable once, that is
   tied to the requester's email address. Registering with it creates the account.

Only a hash of each invite token is stored, so a database leak does not leak working invites.
"""
import hashlib
import logging
import os
import re
import secrets
from datetime import datetime, timedelta
from html import escape
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import models, ratelimit
from .auth import get_current_user
from .database import SessionLocal, get_db
from .email_service import build_branded_email, send_account_email

logger = logging.getLogger(__name__)
router = APIRouter()

INVITE_PREFIX = "cpi_"
INVITE_DAYS = 7
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STATUSES = ("pending", "approved", "declined", "registered")
USE_LABELS = {"events": "Events and courses", "training": "Company training", "other": "Something else"}
VOLUME_LABELS = {"under_500": "Under 500", "500_5000": "500 to 5,000", "over_5000": "Over 5,000"}
ACK = {"ok": True, "message": "Thanks, your request is in. We'll email you at that address once we have reviewed it."}


# ── Who is the platform owner ─────────────────────────────────

def _configured_admins() -> set:
    return {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}


def is_platform_admin(db: Session, user: models.User) -> bool:
    """The owner of this deployment: ADMIN_EMAILS if set, otherwise the first account created."""
    configured = _configured_admins()
    if configured:
        return user.email.lower() in configured
    first_id = db.query(func.min(models.User.id)).scalar()
    return first_id is not None and user.id == first_id


def require_platform_admin(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)) -> models.User:
    if not is_platform_admin(db, user):
        raise HTTPException(status_code=403, detail="Only the owner of this deployment can review access requests.")
    return user


def notify_address(db: Session) -> Optional[str]:
    """Where new-request notifications go: ACCESS_NOTIFY_EMAIL, else the owner's email."""
    explicit = os.getenv("ACCESS_NOTIFY_EMAIL", "").strip()
    if explicit:
        return explicit
    configured = sorted(_configured_admins())
    if configured:
        return configured[0]
    first = db.query(models.User).order_by(models.User.id.asc()).first()
    return first.email if first else None


def pending_count(db: Session) -> int:
    return db.query(models.AccessRequest).filter(models.AccessRequest.status == "pending").count()


# ── Invite tokens ─────────────────────────────────────────────

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_invite_token(value: Optional[str]) -> bool:
    return bool(value) and value.strip().startswith(INVITE_PREFIX)


def find_invite(db: Session, token: Optional[str]) -> Optional[models.AccessRequest]:
    """The approved request this token belongs to, if the token is genuine and unexpired."""
    token = (token or "").strip()
    if not token.startswith(INVITE_PREFIX) or len(token) > 128:
        return None
    row = db.query(models.AccessRequest).filter(models.AccessRequest.invite_hash == _hash(token)).first()
    if row is None or row.status != "approved":
        return None
    if row.invite_expires_at is None or row.invite_expires_at <= datetime.utcnow():
        return None
    return row


def mark_registered(db: Session, row: models.AccessRequest) -> None:
    row.status = "registered"
    row.registered_at = datetime.utcnow()
    row.invite_hash = None          # the link cannot be used a second time
    db.commit()


def _issue_invite(row: models.AccessRequest, admin: models.User) -> str:
    token = INVITE_PREFIX + secrets.token_urlsafe(24)
    row.invite_hash = _hash(token)
    row.invite_expires_at = datetime.utcnow() + timedelta(days=INVITE_DAYS)
    row.status = "approved"
    row.decided_at = datetime.utcnow()
    row.decided_by_user_id = admin.id
    return token


def _base_url() -> str:
    return os.getenv("VERIFY_BASE_URL", "http://localhost:8000").rstrip("/")


# ── Emails ────────────────────────────────────────────────────

def _send(to_email: str, to_name: str, subject: str, text: str, html: str) -> None:
    """Send from a session of its own, after the response. A mail failure is logged, never shown."""
    db = SessionLocal()
    try:
        send_account_email(to_email, to_name, subject, text, html, db)
    except Exception as exc:
        logger.warning("Access-request email to %s failed: %s", to_email, exc)
    finally:
        db.close()


def _confirmation_mail(row_name: str, organization: str):
    first = escape(row_name.split()[0]) if row_name.split() else "there"
    html = build_branded_email(
        heading="We have your request",
        label="Access request",
        greeting=f"Hi {first},",
        body_html=(
            f"Thanks for asking for access to CertifyPro for <b>{escape(organization)}</b>. "
            "We review every request by hand. You will get an email at this address once we have decided."
        ),
        notes=["You do not need to do anything else. If you did not make this request, ignore this email."],
        preheader="We will email you once we have reviewed it.",
    )
    text = (
        f"Hi {row_name.split()[0] if row_name.split() else 'there'},\n\n"
        f"Thanks for asking for access to CertifyPro for {organization}. We review every request by hand "
        "and will email you at this address once we have decided.\n\n"
        "If you did not make this request, ignore this email."
    )
    return "We have your CertifyPro access request", text, html


def _owner_mail(row: models.AccessRequest):
    link = f"{_base_url()}/access-requests"
    lines = [
        ("Name", row.name), ("Email", row.email), ("Organization", row.organization), ("Role", row.role or "-"),
        ("Issuing for", USE_LABELS.get(row.use_case or "", "-")), ("Certificates per year", VOLUME_LABELS.get(row.volume or "", "-")),
    ]
    body = "<br/>".join(f"<b>{escape(k)}:</b> {escape(v)}" for k, v in lines)
    if row.message:
        body += f"<br/><br/>{escape(row.message)}".replace("\n", "<br/>")
    html = build_branded_email(
        heading="New access request",
        label="For the owner",
        greeting=f"{escape(row.name)} from {escape(row.organization)} wants an account.",
        body_html=body,
        button_url=escape(link, quote=True),
        button_text="Review request",
        preheader=escape(f"{row.name}, {row.organization}"),
    )
    text = "\n".join(f"{k}: {v}" for k, v in lines) + (f"\n\n{row.message}" if row.message else "") + f"\n\nReview it: {link}"
    return f"Access request: {row.organization}", text, html


def _invite_mail(row_name: str, link: str):
    first = escape(row_name.split()[0]) if row_name.split() else "there"
    html = build_branded_email(
        heading="You're in",
        label="Access approved",
        greeting=f"Hi {first},",
        body_html=(
            "Your CertifyPro request is approved. Use the button below to create your account and set up your organization. "
            f"The link is personal to you, works once and expires in {INVITE_DAYS} days."
        ),
        button_url=escape(link, quote=True),
        button_text="Create your account",
        notes=["If the button does not work, copy this address into your browser: " + escape(link)],
        preheader="Create your CertifyPro account.",
    )
    text = (
        f"Hi {row_name.split()[0] if row_name.split() else 'there'},\n\n"
        f"Your CertifyPro request is approved. Create your account here (the link is personal, works once and expires in {INVITE_DAYS} days):\n\n{link}"
    )
    return "Your CertifyPro account is ready to create", text, html


def _decline_mail(row_name: str):
    first = escape(row_name.split()[0]) if row_name.split() else "there"
    html = build_branded_email(
        heading="About your request",
        label="Access request",
        greeting=f"Hi {first},",
        body_html=(
            "Thank you for your interest in CertifyPro. We are not able to offer you an account right now. "
            "You are welcome to ask again later."
        ),
        preheader="An update on your access request.",
    )
    text = (
        f"Hi {row_name.split()[0] if row_name.split() else 'there'},\n\n"
        "Thank you for your interest in CertifyPro. We are not able to offer you an account right now. "
        "You are welcome to ask again later."
    )
    return "An update on your CertifyPro request", text, html


# ── Public: submit a request ──────────────────────────────────

class AccessRequestIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=320)
    organization: str = Field(min_length=2, max_length=200)
    role: Optional[str] = Field(default=None, max_length=100)
    use_case: Optional[Literal["events", "training", "other"]] = None
    volume: Optional[Literal["under_500", "500_5000", "over_5000"]] = None
    message: Optional[str] = Field(default=None, max_length=1500)
    website: Optional[str] = Field(default=None, max_length=200)   # honeypot: real people leave it empty


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value).strip()
    return value or None


@router.post("/api/access-requests", status_code=202)
def create_access_request(
    payload: AccessRequestIn,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Ask for an account. The answer is the same whether or not the address is already known."""
    ip = ratelimit.client_ip(request)
    ratelimit.enforce((ratelimit.ACCESS_BY_IP, ip))
    ratelimit.ACCESS_BY_IP.record(ip)
    if payload.website:                      # a bot filled the hidden field: pretend it worked
        return ACK

    name, organization = _clean(payload.name), _clean(payload.organization)
    email = (_clean(payload.email) or "").lower()
    if not name or len(name) < 2:
        raise HTTPException(status_code=422, detail="Enter your name.")
    if not organization or len(organization) < 2:
        raise HTTPException(status_code=422, detail="Enter your organization.")
    if not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")

    ratelimit.enforce((ratelimit.ACCESS_BY_EMAIL, email))
    ratelimit.ACCESS_BY_EMAIL.record(email)

    if db.query(models.User.id).filter(models.User.email == email).first() is not None:
        return ACK                           # already has an account: say nothing about it
    open_request = db.query(models.AccessRequest.id).filter(
        models.AccessRequest.email == email,
        models.AccessRequest.status.in_(("pending", "approved")),
    ).first()
    if open_request is not None:
        return ACK

    row = models.AccessRequest(
        name=name, email=email, organization=organization, role=_clean(payload.role),
        use_case=payload.use_case, volume=payload.volume, message=_clean(payload.message), status="pending",
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    subject, text, html = _confirmation_mail(name, organization)
    background.add_task(_send, email, name, subject, text, html)
    owner = notify_address(db)
    if owner:
        subject, text, html = _owner_mail(row)
        background.add_task(_send, owner, "CertifyPro owner", subject, text, html)
    return ACK


# ── Public: look at an invite before signing up ───────────────

@router.get("/api/invites/{token}")
def look_up_invite(token: str, request: Request, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """What the sign-up page needs to greet the invited person. Reveals nothing for bad tokens."""
    ip = ratelimit.client_ip(request)
    ratelimit.enforce((ratelimit.INVITE_LOOKUP_BY_IP, ip))
    ratelimit.INVITE_LOOKUP_BY_IP.record(ip)
    row = find_invite(db, token)
    if row is None:
        raise HTTPException(status_code=404, detail="This invite link is invalid, has expired or was already used.")
    return {"email": row.email, "name": row.name, "organization": row.organization}


# ── Owner: review requests ────────────────────────────────────

def _serialize(row: models.AccessRequest) -> Dict[str, Any]:
    state = None
    if row.status == "approved":
        state = "active" if row.invite_expires_at and row.invite_expires_at > datetime.utcnow() else "expired"
    return {
        "id": row.id, "name": row.name, "email": row.email, "organization": row.organization, "role": row.role,
        "use_case": row.use_case, "volume": row.volume, "message": row.message, "status": row.status,
        "invite_state": state,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
        "invite_expires_at": row.invite_expires_at.isoformat() if row.invite_expires_at else None,
        "registered_at": row.registered_at.isoformat() if row.registered_at else None,
    }


@router.get("/api/admin/access-requests")
def list_access_requests(
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_platform_admin),
) -> Dict[str, Any]:
    query = db.query(models.AccessRequest)
    if status:
        if status not in STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status.")
        query = query.filter(models.AccessRequest.status == status)
    rows: List[models.AccessRequest] = query.order_by(models.AccessRequest.created_at.desc(), models.AccessRequest.id.desc()).limit(500).all()
    counts = {s: 0 for s in STATUSES}
    for s, n in db.query(models.AccessRequest.status, func.count(models.AccessRequest.id)).group_by(models.AccessRequest.status).all():
        counts[s] = n
    return {"requests": [_serialize(r) for r in rows], "counts": counts}


def _get_row(db: Session, request_id: int) -> models.AccessRequest:
    row = db.query(models.AccessRequest).filter(models.AccessRequest.id == request_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found.")
    return row


@router.post("/api/admin/access-requests/{request_id}/approve")
def approve_access_request(
    request_id: int,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_platform_admin),
) -> Dict[str, Any]:
    """Approve (or re-issue an invite for) a request. The invite link is emailed and also returned once."""
    row = _get_row(db, request_id)
    if row.status == "registered":
        raise HTTPException(status_code=409, detail="This person already created their account.")
    if db.query(models.User.id).filter(models.User.email == row.email).first() is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    token = _issue_invite(row, admin)
    db.commit()
    link = f"{_base_url()}/signup?invite={token}"
    subject, text, html = _invite_mail(row.name, link)
    background.add_task(_send, row.email, row.name, subject, text, html)
    return {"request": _serialize(row), "invite_url": link}


class DeclineIn(BaseModel):
    send_email: bool = True


@router.post("/api/admin/access-requests/{request_id}/decline")
def decline_access_request(
    request_id: int,
    background: BackgroundTasks,
    payload: Optional[DeclineIn] = None,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_platform_admin),
) -> Dict[str, Any]:
    row = _get_row(db, request_id)
    if row.status == "registered":
        raise HTTPException(status_code=409, detail="This person already created their account.")
    row.status = "declined"
    row.invite_hash = None
    row.invite_expires_at = None
    row.decided_at = datetime.utcnow()
    row.decided_by_user_id = admin.id
    db.commit()
    if payload is None or payload.send_email:
        subject, text, html = _decline_mail(row.name)
        background.add_task(_send, row.email, row.name, subject, text, html)
    return {"request": _serialize(row)}
