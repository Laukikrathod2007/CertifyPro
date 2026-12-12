"""Authenticated endpoints for browsing and activating built-in designs."""

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from . import models, org_templates
from .template_generator import (
    get_template_list,
    get_template_bytes,
    get_template_preview_bytes,
)

router = APIRouter(tags=["templates"])


@router.get("/builtin-templates")
def list_builtin_templates(
    _current_user: models.User = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """List the built-in designs available to the authenticated organizer."""
    return get_template_list()


@router.get("/builtin-templates/{template_id}/preview")
def preview_builtin_template(
    template_id: str,
    _current_user: models.User = Depends(get_current_user),
) -> Response:
    """Serve a thumbnail suitable for the template picker."""
    preview = get_template_preview_bytes(template_id)
    if preview is None:
        raise HTTPException(status_code=404, detail="Built-in template not found.")
    return Response(
        content=preview,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post("/builtin-templates/{template_id}/use")
def activate_builtin_template(
    template_id: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Make a built-in design the organization's template, in durable storage."""
    org = current_user.organization
    if org is None:
        raise HTTPException(status_code=409, detail="Create your organization before choosing a template.")
    template = get_template_bytes(template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Built-in template not found.")
    try:
        org_templates.save_org_template(db, org, template)
    except org_templates.TemplateStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail="Template could not be saved to storage. Please try again.",
        ) from exc
    return {"status": "ok", "template_id": template_id, "template_set": True}
