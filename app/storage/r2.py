"""Cloudflare R2 storage backend for production."""

import os
from typing import List

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from . import StorageBackend


class R2Storage(StorageBackend):
    """
    Cloudflare R2 storage implementation using S3-compatible API.

    Required environment variables:
    - R2_ENDPOINT: https://[account_id].r2.cloudflarestorage.com
    - R2_ACCESS_KEY_ID: Your R2 access key
    - R2_SECRET_ACCESS_KEY: Your R2 secret key
    - R2_BUCKET_NAME: Your bucket name
    - R2_PUBLIC_URL: (Optional) Custom domain for public access
    - R2_REGION: (Optional) Signing region, default "auto" (R2). Other
      S3-compatible stores need their real region, e.g. "ap-southeast-1".
    - R2_FORCE_PATH_STYLE: (Optional) "true" for stores that only accept
      path-style URLs, such as Neon Object Storage and Supabase Storage.
    """

    def __init__(self):
        self.endpoint = os.getenv("R2_ENDPOINT")
        self.access_key = os.getenv("R2_ACCESS_KEY_ID")
        self.secret_key = os.getenv("R2_SECRET_ACCESS_KEY")
        self.bucket_name = os.getenv("R2_BUCKET_NAME")
        self.public_url = os.getenv("R2_PUBLIC_URL")  # Optional custom domain
        self.region = (os.getenv("R2_REGION") or "auto").strip()
        self.force_path_style = os.getenv("R2_FORCE_PATH_STYLE", "").strip().lower() in {"1", "true", "yes"}

        if not all([self.endpoint, self.access_key, self.secret_key, self.bucket_name]):
            raise ValueError(
                "R2 storage requires: R2_ENDPOINT, R2_ACCESS_KEY_ID, "
                "R2_SECRET_ACCESS_KEY, and R2_BUCKET_NAME environment variables"
            )

        config_kwargs = {"signature_version": "s3v4"}
        if self.force_path_style:
            config_kwargs["s3"] = {"addressing_style": "path"}

        # Create S3 client configured for R2 or another S3-compatible store
        self.client = boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            config=Config(**config_kwargs),
            region_name=self.region,
        )

    def save_file(self, key: str, content: bytes, content_type: str = "application/octet-stream") -> str:
        """Upload file to R2."""
        try:
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=content,
                ContentType=content_type,
                # Make objects private by default
                # Access via signed URLs only
            )
            return key
        except ClientError as e:
            raise RuntimeError(f"Failed to upload to R2: {e}")

    def get_file(self, key: str) -> bytes:
        """Download file from R2."""
        try:
            response = self.client.get_object(Bucket=self.bucket_name, Key=key)
            return response["Body"].read()
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                raise FileNotFoundError(f"File not found in R2: {key}")
            raise RuntimeError(f"Failed to download from R2: {e}")

    def get_signed_url(self, key: str, expires_in: int = 3600) -> str:
        """
        Generate a signed URL for temporary access.

        Args:
            key: Object key
            expires_in: URL validity in seconds (default: 1 hour)

        Returns:
            Pre-signed URL that expires after the specified time
        """
        try:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": key},
                ExpiresIn=expires_in,
            )
            return url
        except ClientError as e:
            raise RuntimeError(f"Failed to generate signed URL: {e}")

    def delete_file(self, key: str) -> None:
        """Delete file from R2."""
        try:
            self.client.delete_object(Bucket=self.bucket_name, Key=key)
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                raise FileNotFoundError(f"File not found in R2: {key}")
            raise RuntimeError(f"Failed to delete from R2: {e}")

    def list_files(self, prefix: str = "") -> List[str]:
        """List all objects with given prefix."""
        try:
            paginator = self.client.get_paginator("list_objects_v2")
            pages = paginator.paginate(Bucket=self.bucket_name, Prefix=prefix)

            files = []
            for page in pages:
                if "Contents" in page:
                    files.extend([obj["Key"] for obj in page["Contents"]])

            return sorted(files)
        except ClientError as e:
            raise RuntimeError(f"Failed to list R2 objects: {e}")

    def file_exists(self, key: str) -> bool:
        """Check if object exists in R2."""
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                return False
            raise RuntimeError(f"Failed to check R2 object existence: {e}")
