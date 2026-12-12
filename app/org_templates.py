"""Per-organization certificate background, kept on local disk and in durable storage.

The local file is a cache: hosts with an ephemeral disk (Render free) lose it on
restart, so the copy in the storage backend is the source of truth.
"""

import logging
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from . import models
from .certificate_generator import DATA_DIR, TEMPLATE_PATH, get_certificate_storage

logger = logging.getLogger(__name__)


class TemplateStorageError(RuntimeError):
    """The template could not be written to durable storage."""


def template_storage_key(org: models.Organization) -> str:
    return f"templates/org_{org.id}/certificate.png"


def _local_path(filename: str) -> Path:
    return DATA_DIR / "templates" / filename


def effective_template_path(org: Optional[models.Organization]) -> Path:
    """The organization's template, restored from storage if the local copy is gone."""
    if org and org.custom_template_filename:
        custom_path = _local_path(org.custom_template_filename)
        if custom_path.exists():
            return custom_path
        if org.template_storage_key:
            try:
                data = get_certificate_storage().get_file(org.template_storage_key)
                custom_path.parent.mkdir(parents=True, exist_ok=True)
                custom_path.write_bytes(data)
                return custom_path
            except Exception:
                logger.exception("Could not restore template for org %s from storage", org.id)
    return TEMPLATE_PATH


def save_org_template(db: Session, org: models.Organization, png_bytes: bytes) -> None:
    """Make png_bytes the organization's template, locally and in durable storage."""
    filename = f"org_{org.id}_certificate.png"
    target_path = _local_path(filename)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(png_bytes)
    storage_key = template_storage_key(org)
    try:
        get_certificate_storage().save_file(storage_key, png_bytes, "image/png")
    except Exception as exc:
        logger.exception("Could not store template for org %s", org.id)
        raise TemplateStorageError("Template could not be saved to storage.") from exc
    org.custom_template_filename = filename
    org.template_storage_key = storage_key
    db.add(org)
    db.commit()


def delete_org_template(db: Session, org: models.Organization) -> None:
    """Remove the organization's template from local disk and durable storage."""
    if not org.custom_template_filename:
        return
    custom_path = _local_path(org.custom_template_filename)
    if custom_path.exists():
        custom_path.unlink()
    if org.template_storage_key:
        try:
            get_certificate_storage().delete_file(org.template_storage_key)
        except FileNotFoundError:
            pass
        except Exception:
            logger.exception("Could not delete stored template for org %s", org.id)
        org.template_storage_key = None
    org.custom_template_filename = None
    db.add(org)
    db.commit()
