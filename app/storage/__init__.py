"""
Storage abstraction layer for CertifyPro.

Provides a unified interface for file storage that works with:
- Local filesystem (development)
- Cloudflare R2 (production)
- Any S3-compatible storage

Usage:
    from app.storage import get_storage

    storage = get_storage()
    storage.save_file("certificates/cert_123.pdf", pdf_bytes, "application/pdf")
    url = storage.get_signed_url("certificates/cert_123.pdf", expires_in=3600)
"""

import os
from abc import ABC, abstractmethod
from typing import List, Optional


class StorageBackend(ABC):
    """Abstract base class for file storage backends."""

    @abstractmethod
    def save_file(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> str:
        """
        Save a file to storage.

        Args:
            key: Storage key/path (e.g., "certificates/cert_123.pdf")
            content: File content as bytes
            content_type: MIME type (e.g., "application/pdf", "image/png")

        Returns:
            Storage key (same as input, for confirmation)
        """
        pass

    @abstractmethod
    def get_file(self, key: str) -> bytes:
        """
        Retrieve a file from storage.

        Args:
            key: Storage key

        Returns:
            File content as bytes

        Raises:
            FileNotFoundError: If key doesn't exist
        """
        pass

    @abstractmethod
    def get_signed_url(self, key: str, expires_in: int = 3600) -> str:
        """
        Generate a signed URL for temporary access.

        Args:
            key: Storage key
            expires_in: URL validity in seconds (default: 1 hour)

        Returns:
            Signed URL string
        """
        pass

    @abstractmethod
    def delete_file(self, key: str) -> None:
        """
        Delete a file from storage.

        Args:
            key: Storage key

        Raises:
            FileNotFoundError: If key doesn't exist
        """
        pass

    @abstractmethod
    def list_files(self, prefix: str = "") -> List[str]:
        """
        List all files with a given prefix.

        Args:
            prefix: Key prefix to filter (e.g., "certificates/")

        Returns:
            List of storage keys
        """
        pass

    @abstractmethod
    def file_exists(self, key: str) -> bool:
        """
        Check if a file exists.

        Args:
            key: Storage key

        Returns:
            True if file exists, False otherwise
        """
        pass


def get_storage() -> StorageBackend:
    """
    Factory function that returns the configured storage backend.

    Configuration via environment variables:
    - STORAGE_BACKEND: "local" or "r2" (default: "local")
    - For R2:
        - R2_ENDPOINT: https://[account_id].r2.cloudflarestorage.com
        - R2_ACCESS_KEY_ID: Your R2 access key
        - R2_SECRET_ACCESS_KEY: Your R2 secret key
        - R2_BUCKET_NAME: Your bucket name
        - R2_PUBLIC_URL: (Optional) Custom domain for public URLs

    Returns:
        Configured storage backend instance
    """
    backend = os.getenv("STORAGE_BACKEND", "local").lower()

    if backend == "r2":
        from .r2 import R2Storage
        return R2Storage()
    elif backend == "local":
        from .local import LocalStorage
        return LocalStorage()
    else:
        raise ValueError(f"Unknown storage backend: {backend}. Use 'local' or 'r2'.")
