"""Local filesystem storage backend for development."""

import os
from pathlib import Path
from typing import List
from urllib.parse import quote

from . import StorageBackend

# Use CERTIFYPRO_DATA_DIR or default to project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(os.getenv("CERTIFYPRO_DATA_DIR", str(PROJECT_ROOT))).expanduser().resolve()
STORAGE_ROOT = DATA_DIR / "storage"


class LocalStorage(StorageBackend):
    """
    Local filesystem storage implementation.

    Files are stored in CERTIFYPRO_DATA_DIR/storage/
    Signed URLs are just relative paths (since there's no auth in dev).
    """

    def __init__(self):
        self.root = STORAGE_ROOT
        self.root.mkdir(parents=True, exist_ok=True)

    def _get_path(self, key: str) -> Path:
        """Convert storage key to filesystem path."""
        # Remove leading slash if present
        key = key.lstrip("/")
        full_path = (self.root / key).resolve()

        # Security: ensure path is within storage root
        if not str(full_path).startswith(str(self.root)):
            raise ValueError(f"Invalid key: {key} (path traversal detected)")

        return full_path

    def save_file(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> str:
        """Save file to local filesystem."""
        path = self._get_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, "wb") as f:
            f.write(content)

        return key

    def get_file(self, key: str) -> bytes:
        """Read file from local filesystem."""
        path = self._get_path(key)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {key}")

        with open(path, "rb") as f:
            return f.read()

    def get_signed_url(self, key: str, expires_in: int = 3600) -> str:
        """
        Return a local URL path.

        In development, this returns a relative path.
        In production with R2, this would be a signed URL.

        Note: This doesn't actually sign anything for local storage.
        The caller should serve these files through a route.
        """
        # For local development, return a path that the app can serve
        # The main app should have a route like GET /storage/{key:path}
        return f"/storage/{key}"

    def delete_file(self, key: str) -> None:
        """Delete file from local filesystem."""
        path = self._get_path(key)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {key}")

        path.unlink()

        # Clean up empty parent directories
        try:
            path.parent.rmdir()
        except OSError:
            pass  # Directory not empty, that's fine

    def list_files(self, prefix: str = "") -> List[str]:
        """List all files with given prefix."""
        prefix_path = self._get_path(prefix) if prefix else self.root

        if not prefix_path.exists():
            return []

        files = []
        if prefix_path.is_file():
            files.append(prefix)
        elif prefix_path.is_dir():
            for path in prefix_path.rglob("*"):
                if path.is_file():
                    # Return relative path from storage root
                    relative = path.relative_to(self.root)
                    files.append(str(relative).replace("\\", "/"))

        return sorted(files)

    def file_exists(self, key: str) -> bool:
        """Check if file exists."""
        try:
            path = self._get_path(key)
            return path.exists() and path.is_file()
        except ValueError:
            return False
