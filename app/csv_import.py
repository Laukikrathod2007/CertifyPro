"""Bounded CSV parsing and validation for participant imports."""

import io
from typing import Any, Dict, Set

import pandas as pd
from fastapi import HTTPException, UploadFile


MAX_CSV_BYTES = 10 * 1024 * 1024
MAX_CSV_ROWS = 50_000
PREVIEW_SAMPLE_LIMIT = 20
PREVIEW_ISSUE_LIMIT = 100


def _normalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize common participant headers and reject ambiguous aliases."""
    bom = chr(0xFEFF)
    aliases = {
        "name": {"name", "full name", "fullname", "participant", "participant name", "student name"},
        "email": {"email", "email address", "email id", "recipient email", "mail"},
        "display_name": {"display name", "displayname", "certificate name"},
        "backup_email": {
            "backup email", "backup_email", "fallback email", "alternate email",
            "team lead email", "team_lead_email", "lead email", "friend email", "secondary email"
        },
        "event_name": {
            "event", "event name", "event_name", "course", "course name",
            "workshop", "program", "certification title"
        },
    }
    canonical_by_alias = {alias: canonical for canonical, values in aliases.items() for alias in values}
    mapping = {}
    for column in frame.columns:
        key = str(column).strip().lstrip(bom).strip().replace('"', "").replace("'", "").lower()
        mapping[column] = canonical_by_alias.get(key, key)

    normalized = frame.rename(columns=mapping)
    duplicates = sorted({str(column) for column in normalized.columns[normalized.columns.duplicated()]})
    if duplicates:
        raise HTTPException(
            status_code=400,
            detail=f"CSV contains multiple columns that map to the same field: {', '.join(duplicates)}.",
        )
    return normalized


def parse_participant_csv_bytes(content: bytes, require_email: bool = True) -> tuple[pd.DataFrame, int]:
    """Parse and validate raw CSV bytes against the shared participant schema."""
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV file must be 10 MB or smaller.")
    try:
        frame = pd.read_csv(io.BytesIO(content))
    except Exception as exc:
        # Parser exceptions can quote source rows; never echo participant data.
        raise HTTPException(
            status_code=400,
            detail="Could not parse this CSV. Check its encoding, delimiters, and quoted fields.",
        ) from exc

    frame = _normalize_columns(frame)
    total = len(frame)
    if total > MAX_CSV_ROWS:
        raise HTTPException(status_code=413, detail="CSV file cannot contain more than 50,000 rows.")

    if require_email:
        if "name" not in frame.columns or "email" not in frame.columns:
            found_columns = ", ".join(str(column) for column in frame.columns)
            raise HTTPException(
                status_code=400,
                detail=f"CSV must contain 'Name' and 'Email' columns. Found columns: [{found_columns}]",
            )
    else:
        if "name" not in frame.columns:
            found_columns = ", ".join(str(column) for column in frame.columns)
            raise HTTPException(
                status_code=400,
                detail=f"CSV must contain at least a 'Name' column. Found columns: [{found_columns}]",
            )
        if "email" not in frame.columns:
            frame["email"] = ""

    return frame, total


def read_participant_csv(file: UploadFile, require_email: bool = True) -> tuple[pd.DataFrame, int]:
    """Read a bounded CSV and enforce the shared participant import schema."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are supported.")

    file.file.seek(0)
    content = file.file.read(MAX_CSV_BYTES + 1)
    return parse_participant_csv_bytes(content, require_email=require_email)


def preview_participant_csv(
    frame: pd.DataFrame,
    existing_emails: Set[str],
    allow_offline: bool = False,
) -> Dict[str, Any]:
    """Summarize import readiness without writing participant records."""
    seen_emails: Set[str] = set()
    ready = skipped = invalid = 0
    sample_rows = []
    issues = []

    for index, row in frame.iterrows():
        row_number = int(index) + 2
        name_value = row.get("name", "")
        email_value = row.get("email", "")
        display_value = row.get("display_name", "")
        backup_value = row.get("backup_email", "")

        name = "" if pd.isna(name_value) else str(name_value).strip()
        email = "" if pd.isna(email_value) else str(email_value).strip().lower()
        display_name = "" if pd.isna(display_value) else str(display_value).strip()
        display_name = display_name or name
        backup_email = "" if pd.isna(backup_value) else str(backup_value).strip().lower()

        reason = None
        row_status = "ready"

        # Check name validity
        if not name or len(name) > 255 or len(display_name) > 255:
            invalid += 1
            row_status = "invalid"
            reason = "Name or display name is missing or too long."
        elif not email:
            # No email provided
            if allow_offline:
                ready += 1
                row_status = "ready"
            else:
                invalid += 1
                row_status = "invalid"
                reason = "Email is missing or invalid."
        elif (
            len(email) > 320
            or "@" not in email
            or any(character.isspace() for character in email)
        ):
            invalid += 1
            row_status = "invalid"
            reason = "Name or email is missing or invalid."
        elif email in seen_emails or email in existing_emails:
            skipped += 1
            row_status = "duplicate"
            reason = "Email already exists in this import or participant list."
        else:
            ready += 1
            row_status = "ready"
            seen_emails.add(email)

        # Validate backup email format if present
        if backup_email and row_status != "invalid":
            if (
                len(backup_email) > 320
                or "@" not in backup_email
                or any(character.isspace() for character in backup_email)
            ):
                # We flag as issue if backup email is malformed
                reason = "Backup email format is invalid."
                invalid += 1
                row_status = "invalid"
                if email in seen_emails:
                    seen_emails.remove(email)
                ready -= 1

        if len(sample_rows) < PREVIEW_SAMPLE_LIMIT:
            sample_entry = {
                "row": row_number,
                "name": name[:255],
                "email": email[:320],
                "display_name": display_name[:255],
                "status": row_status,
                "issue": reason,
            }
            if backup_email:
                sample_entry["backup_email"] = backup_email[:320]
            sample_rows.append(sample_entry)

        if reason and len(issues) < PREVIEW_ISSUE_LIMIT:
            issues.append({"row": row_number, "issue": reason})

    supported_columns = {"name", "email", "display_name", "backup_email", "event_name"}
    custom_columns = [str(column) for column in frame.columns if column not in supported_columns]
    return {
        "summary": {"total": len(frame), "ready": ready, "skipped": skipped, "invalid": invalid},
        "sample_rows": sample_rows,
        "issues": issues,
        "ignored_columns": custom_columns,
        "custom_attributes": custom_columns,
        "issues_truncated": max(0, invalid + skipped - len(issues)),
    }
