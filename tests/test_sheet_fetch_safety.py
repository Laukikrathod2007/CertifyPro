"""The Google Sheets importer fetches a URL a user typed; it must only ever reach Google."""
import urllib.request

import pytest
from fastapi import HTTPException

from app import main

GOOD = [
    "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0",
    "https://docs.google.com/spreadsheets/d/e/2PACX-1vAbCdEf/pub?output=csv",
    "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/export?format=csv&gid=0",
    "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms",
]
BAD = [
    "http://127.0.0.1:8000/admin?output=csv",
    "http://169.254.169.254/latest/meta-data?format=csv",
    "https://internal.service.local/export?format=csv",
    "https://evil.example/data.csv?output=csv",
    "https://docs.google.com.evil.example/export?format=csv",
    "http://docs.google.com/export?format=csv",          # not https
    "file:///etc/passwd?format=csv",
]


@pytest.mark.parametrize("url", GOOD)
def test_google_urls_are_accepted(url):
    assert main._extract_google_sheet_csv_url(url).startswith("https://docs.google.com/")


@pytest.mark.parametrize("url", BAD)
def test_non_google_urls_are_rejected(url):
    with pytest.raises(HTTPException) as err:
        main._extract_google_sheet_csv_url(url)
    assert err.value.status_code == 400


def test_a_google_lookalike_path_on_another_host_is_rewritten_to_google():
    """A path that merely looks like a sheet link can only ever produce a docs.google.com URL."""
    out = main._extract_google_sheet_csv_url("http://10.0.0.5/spreadsheets/d/abc123def456ghi789jkl/edit")
    assert out.startswith("https://docs.google.com/spreadsheets/d/")


def test_redirects_may_only_stay_on_google():
    handler = main._GoogleOnlyRedirect()
    req = urllib.request.Request("https://docs.google.com/spreadsheets/d/x/export?format=csv")
    ok = handler.redirect_request(req, None, 302, "Found", {}, "https://doc-0c-1-sheets.googleusercontent.com/export/x")
    assert ok is not None
    for target in ("http://169.254.169.254/latest", "https://evil.example/x", "http://docs.google.com/x"):
        with pytest.raises(urllib.error.HTTPError):
            handler.redirect_request(req, None, 302, "Found", {}, target)


def test_oversized_sheets_are_refused(monkeypatch):
    class Big:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return b"x" * (n if n and n > 0 else 10)

    class Opener:
        def open(self, req, timeout=None):
            return Big()

    monkeypatch.setattr(main.urllib.request, "build_opener", lambda *handlers: Opener())
    with pytest.raises(HTTPException) as err:
        main._fetch_sheet_csv_bytes("https://docs.google.com/spreadsheets/d/x/export?format=csv")
    assert err.value.status_code == 413
