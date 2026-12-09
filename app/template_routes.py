"""Authenticated endpoints for browsing and activating built-in designs."""

import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from .auth import get_current_user
from .certificate_generator import TEMPLATE_PATH
from . import models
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
    _current_user: models.User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Atomically replace the active background with a selected built-in PNG."""
    template = get_template_bytes(template_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Built-in template not found.")

    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=".certificate-", suffix=".tmp",
            dir=TEMPLATE_PATH.parent, delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(template)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, TEMPLATE_PATH)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()

    return {"status": "ok", "template_id": template_id, "template_set": True}
