# Engineering log: CSV import preview

**Date:** 2026-10-06  
**Status:** Implemented; runtime verification remains.

## User problem

Selecting a CSV previously imported immediately. An organizer could not catch duplicate emails, missing required values, or ignored columns before creating participant records.

## Change

- Added authenticated `POST /preview-import`. It applies the same file-size, row-count, header normalization, and supported-field rules as the import route.
- Preview returns aggregate ready/duplicate/invalid counts, a maximum of 20 sample rows, and at most 100 row issues. It does not create participant records.
- The browser now shows the preview and requires an explicit import action. Import re-runs validation and duplicate checks before writing, so the preview is advisory if another request changes the participant list between steps.
- Duplicate normalized headers are rejected rather than silently choosing a column.
- The interface tells users that unsupported columns are ignored.
- CSV parsing, header normalization, and preview classification are isolated in `app/csv_import.py`; API routes share the same bounded parser.

## Data and security notes

- The preview includes only rows from the uploaded CSV and does not return existing participant records.
- Responses are bounded to limit accidental large payloads.
- Import remains idempotent by organization/email duplicate checking, but a cross-process database uniqueness constraint is still needed to fully close concurrent-import races.
- Dynamic/custom credential fields are not implemented in this change.

## Verification

- Python AST parsing passed.
- Inline JavaScript syntax parsing passed.
- `git diff --check` passed.
- No application runtime or test suite was run in this step.

## Follow-up

Add flexible CSV field mapping and dynamic PDF text fields in a later migration-backed phase; preserve old imports and offer a preview of every mapped field before dispatch.
