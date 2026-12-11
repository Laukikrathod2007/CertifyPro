"""Tests for storage abstraction layer."""

import os
import pytest
from pathlib import Path

# Set test environment before importing storage
os.environ["STORAGE_BACKEND"] = "local"
os.environ["CERTIFYPRO_DATA_DIR"] = str(Path(__file__).parent / "test_data")

from app.storage import get_storage, StorageBackend
from app.storage.local import LocalStorage


@pytest.fixture
def storage():
    """Get a storage backend for testing."""
    backend = get_storage()
    yield backend
    # Cleanup after tests
    if isinstance(backend, LocalStorage):
        storage_root = backend.root
        if storage_root.exists():
            for file in storage_root.rglob("*"):
                if file.is_file():
                    file.unlink()
            # Remove empty directories
            for dir in sorted(storage_root.rglob("*"), reverse=True):
                if dir.is_dir():
                    try:
                        dir.rmdir()
                    except OSError:
                        pass


def test_save_and_get_file(storage):
    """Test saving and retrieving a file."""
    key = "test/document.txt"
    content = b"Hello, CertifyPro!"
    
    # Save
    returned_key = storage.save_file(key, content, "text/plain")
    assert returned_key == key
    
    # Retrieve
    retrieved = storage.get_file(key)
    assert retrieved == content


def test_file_exists(storage):
    """Test file existence checking."""
    key = "test/exists.txt"
    
    # Should not exist initially
    assert not storage.file_exists(key)
    
    # Save file
    storage.save_file(key, b"content", "text/plain")
    
    # Should exist now
    assert storage.file_exists(key)


def test_delete_file(storage):
    """Test file deletion."""
    key = "test/to_delete.txt"
    
    # Save file
    storage.save_file(key, b"temporary", "text/plain")
    assert storage.file_exists(key)
    
    # Delete
    storage.delete_file(key)
    assert not storage.file_exists(key)


def test_delete_nonexistent_file(storage):
    """Test deleting a file that doesn't exist."""
    with pytest.raises(FileNotFoundError):
        storage.delete_file("test/nonexistent.txt")


def test_get_nonexistent_file(storage):
    """Test retrieving a file that doesn't exist."""
    with pytest.raises(FileNotFoundError):
        storage.get_file("test/nonexistent.txt")


def test_list_files(storage):
    """Test listing files with prefix."""
    # Create multiple files
    files = [
        "certificates/cert_001.pdf",
        "certificates/cert_002.pdf",
        "templates/template_001.png",
        "templates/template_002.png",
    ]
    
    for key in files:
        storage.save_file(key, b"content", "application/octet-stream")
    
    # List all files
    all_files = storage.list_files()
    assert len(all_files) == 4
    
    # List only certificates
    certs = storage.list_files("certificates/")
    assert len(certs) == 2
    assert all(f.startswith("certificates/") for f in certs)
    
    # List only templates
    templates = storage.list_files("templates/")
    assert len(templates) == 2
    assert all(f.startswith("templates/") for f in templates)


def test_list_empty_prefix(storage):
    """Test listing files when prefix doesn't exist."""
    files = storage.list_files("nonexistent/")
    assert files == []


def test_nested_directories(storage):
    """Test files in nested directory structure."""
    key = "org_123/events/2026/certificates/cert_001.pdf"
    content = b"nested certificate"
    
    storage.save_file(key, content, "application/pdf")
    retrieved = storage.get_file(key)
    
    assert retrieved == content


def test_path_traversal_protection(storage):
    """Test that path traversal attacks are prevented."""
    if isinstance(storage, LocalStorage):
        dangerous_keys = [
            "../../../etc/passwd",
            "../../secrets.txt",
            "valid/../../../etc/passwd",
        ]
        
        for key in dangerous_keys:
            with pytest.raises(ValueError, match="path traversal"):
                storage.save_file(key, b"malicious", "text/plain")


def test_signed_url_generation(storage):
    """Test signed URL generation."""
    key = "test/signed_document.pdf"
    content = b"confidential"
    
    storage.save_file(key, content, "application/pdf")
    
    # Get signed URL
    url = storage.get_signed_url(key, expires_in=3600)
    
    # For local storage, should return a relative path
    # For R2, would return a presigned URL
    assert isinstance(url, str)
    assert len(url) > 0
    
    if isinstance(storage, LocalStorage):
        assert url.startswith("/storage/")
        assert key in url


def test_binary_content_integrity(storage):
    """Test that binary content is preserved exactly."""
    key = "test/binary.dat"
    
    # Create binary content with all byte values
    content = bytes(range(256))
    
    storage.save_file(key, content, "application/octet-stream")
    retrieved = storage.get_file(key)
    
    assert retrieved == content
    assert len(retrieved) == 256


def test_large_file_handling(storage):
    """Test handling of large files (1MB)."""
    key = "test/large_file.bin"
    
    # Create 1MB of random data
    content = b"X" * (1024 * 1024)  # 1MB
    
    storage.save_file(key, content, "application/octet-stream")
    retrieved = storage.get_file(key)
    
    assert len(retrieved) == len(content)
    assert retrieved == content


def test_unicode_filenames(storage):
    """Test handling of Unicode characters in filenames."""
    key = "test/сертификат_证书_📜.pdf"
    content = b"unicode certificate"
    
    storage.save_file(key, content, "application/pdf")
    retrieved = storage.get_file(key)
    
    assert retrieved == content


def test_concurrent_operations(storage):
    """Test that multiple operations don't interfere."""
    keys = [f"test/concurrent_{i}.txt" for i in range(10)]
    
    # Save multiple files
    for i, key in enumerate(keys):
        storage.save_file(key, f"content_{i}".encode(), "text/plain")
    
    # Verify all files exist
    for i, key in enumerate(keys):
        content = storage.get_file(key)
        assert content == f"content_{i}".encode()


def test_content_type_preservation(storage):
    """Test that content type is correctly set."""
    test_cases = [
        ("test/document.pdf", b"PDF content", "application/pdf"),
        ("test/image.png", b"PNG content", "image/png"),
        ("test/data.json", b'{"key": "value"}', "application/json"),
        ("test/style.css", b".class { color: red; }", "text/css"),
    ]
    
    for key, content, content_type in test_cases:
        storage.save_file(key, content, content_type)
        # Note: LocalStorage doesn't store content type metadata,
        # but R2Storage would. This test ensures the API accepts it.
        retrieved = storage.get_file(key)
        assert retrieved == content


def test_storage_factory_local():
    """Test storage factory returns LocalStorage for local backend."""
    os.environ["STORAGE_BACKEND"] = "local"
    storage = get_storage()
    assert isinstance(storage, LocalStorage)


def test_storage_factory_invalid():
    """Test storage factory raises error for invalid backend."""
    os.environ["STORAGE_BACKEND"] = "invalid_backend"
    with pytest.raises(ValueError, match="Unknown storage backend"):
        get_storage()
    # Reset to valid backend
    os.environ["STORAGE_BACKEND"] = "local"


@pytest.mark.skipif(
    not all([
        os.getenv("R2_ENDPOINT"),
        os.getenv("R2_ACCESS_KEY_ID"),
        os.getenv("R2_SECRET_ACCESS_KEY"),
        os.getenv("R2_BUCKET_NAME"),
    ]),
    reason="R2 credentials not configured"
)
def test_r2_storage_integration():
    """Integration test for R2 storage (requires real credentials)."""
    os.environ["STORAGE_BACKEND"] = "r2"
    
    from app.storage.r2 import R2Storage
    
    storage = get_storage()
    assert isinstance(storage, R2Storage)
    
    # Test basic operations
    key = "test/r2_integration.txt"
    content = b"R2 integration test"
    
    try:
        # Save
        storage.save_file(key, content, "text/plain")
        
        # Verify exists
        assert storage.file_exists(key)
        
        # Retrieve
        retrieved = storage.get_file(key)
        assert retrieved == content
        
        # Get signed URL
        url = storage.get_signed_url(key, expires_in=300)
        assert url.startswith("https://")
        assert "X-Amz-Algorithm" in url  # Signed URL signature
        
        # List
        files = storage.list_files("test/")
        assert key in files
        
    finally:
        # Cleanup
        if storage.file_exists(key):
            storage.delete_file(key)
    
    # Reset to local
    os.environ["STORAGE_BACKEND"] = "local"


_R2_ENV = {
    "R2_ENDPOINT": "https://example.storage.test",
    "R2_ACCESS_KEY_ID": "test-access",
    "R2_SECRET_ACCESS_KEY": "test-secret",
    "R2_BUCKET_NAME": "test-bucket",
}


def _r2_client_settings(monkeypatch, extra=None):
    from app.storage.r2 import R2Storage

    for key in ("R2_REGION", "R2_FORCE_PATH_STYLE"):
        monkeypatch.delenv(key, raising=False)
    for key, value in {**_R2_ENV, **(extra or {})}.items():
        monkeypatch.setenv(key, value)
    client = R2Storage().client
    return client.meta.region_name, client.meta.config.s3


def test_r2_defaults_match_cloudflare(monkeypatch):
    region, s3_config = _r2_client_settings(monkeypatch)
    assert region == "auto"
    assert not (s3_config or {}).get("addressing_style")


def test_r2_region_and_path_style_for_neon(monkeypatch):
    region, s3_config = _r2_client_settings(monkeypatch, {
        "R2_REGION": "ap-southeast-1",
        "R2_FORCE_PATH_STYLE": "true",
    })
    assert region == "ap-southeast-1"
    assert s3_config["addressing_style"] == "path"


def test_r2_path_style_presigned_url(monkeypatch):
    from app.storage.r2 import R2Storage

    _r2_client_settings(monkeypatch, {"R2_REGION": "ap-southeast-1", "R2_FORCE_PATH_STYLE": "true"})
    url = R2Storage().get_signed_url("certificates/org_1/a.pdf", expires_in=3600)
    assert url.startswith("https://example.storage.test/test-bucket/certificates/org_1/a.pdf?")
    assert "ap-southeast-1" in url
