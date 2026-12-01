"""
Object Storage Service — Supports S3-compatible (Supabase S3 / MinIO / R2)
AND Supabase Storage REST API fallback (via SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY).
Private buckets, signed short-lived URLs, encryption at rest.
"""

from __future__ import annotations

import logging
from typing import Any

import boto3
import httpx
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class StorageService:
    """Private object storage with short-lived signed URLs."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        access_key: str | None = None,
        secret_key: str | None = None,
        bucket_name: str | None = None,
        region: str | None = None,
        presigned_expiry: int | None = None,
    ):
        settings = get_settings()
        self.endpoint_url = endpoint_url or settings.s3_endpoint_url or None
        self.access_key = access_key or settings.s3_access_key_id
        self.secret_key = secret_key or settings.s3_secret_access_key
        self.bucket_name = bucket_name or settings.s3_bucket_name
        self.region = region or settings.s3_region
        self.presigned_expiry = presigned_expiry or settings.s3_presigned_url_expiry
        self.supabase_url = (settings.supabase_url or "").rstrip("/")
        self.supabase_key = settings.supabase_service_role_key or ""

        self._use_supabase_rest = bool(self.supabase_url and self.supabase_key and not (self.access_key and self.secret_key))

        self._client = None
        if not self._use_supabase_rest:
            client_kwargs: dict[str, Any] = {
                "service_name": "s3",
                "region_name": self.region,
                "config": BotoConfig(signature_version="s3v4"),
            }
            if self.endpoint_url:
                client_kwargs["endpoint_url"] = self.endpoint_url
            if self.access_key and self.secret_key:
                client_kwargs["aws_access_key_id"] = self.access_key
                client_kwargs["aws_secret_access_key"] = self.secret_key
            self._client = boto3.client(**client_kwargs)

    def _sb_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.supabase_key}",
            "apikey": self.supabase_key,
        }

    def ensure_bucket_exists(self) -> None:
        if self._use_supabase_rest:
            try:
                r = httpx.get(
                    f"{self.supabase_url}/storage/v1/bucket/{self.bucket_name}",
                    headers=self._sb_headers(),
                    timeout=10,
                )
                if r.status_code in (400, 404):
                    httpx.post(
                        f"{self.supabase_url}/storage/v1/bucket",
                        headers={**self._sb_headers(), "Content-Type": "application/json"},
                        json={"id": self.bucket_name, "name": self.bucket_name, "public": False},
                        timeout=10,
                    )
            except Exception as exc:
                logger.warning("Supabase bucket ensure warning: %s", exc)
            return

        assert self._client is not None
        try:
            self._client.head_bucket(Bucket=self.bucket_name)
        except ClientError:
            try:
                self._client.create_bucket(Bucket=self.bucket_name)
            except Exception as e:
                logger.warning("Could not create bucket %s: %s", self.bucket_name, e)

    def upload_file(
        self,
        file_bytes: bytes,
        key: str,
        content_type: str = "application/octet-stream",
        metadata: dict[str, str] | None = None,
    ) -> str:
        if self._use_supabase_rest:
            r = httpx.post(
                f"{self.supabase_url}/storage/v1/object/{self.bucket_name}/{key}",
                headers={
                    **self._sb_headers(),
                    "Content-Type": content_type,
                    "x-upsert": "true",
                },
                content=file_bytes,
                timeout=30,
            )
            r.raise_for_status()
            return key

        assert self._client is not None
        extra_args: dict[str, Any] = {"ContentType": content_type}
        if metadata:
            extra_args["Metadata"] = metadata
        if not self.endpoint_url or "amazonaws.com" in self.endpoint_url:
            extra_args["ServerSideEncryption"] = "AES256"

        self._client.put_object(Bucket=self.bucket_name, Key=key, Body=file_bytes, **extra_args)
        return key

    def download_file(self, key: str) -> bytes:
        if self._use_supabase_rest:
            r = httpx.get(
                f"{self.supabase_url}/storage/v1/object/authenticated/{self.bucket_name}/{key}",
                headers=self._sb_headers(),
                timeout=30,
            )
            r.raise_for_status()
            return r.content

        assert self._client is not None
        response = self._client.get_object(Bucket=self.bucket_name, Key=key)
        return response["Body"].read()

    def get_signed_url(self, key: str, expiry_seconds: int | None = None) -> str:
        expires = expiry_seconds or self.presigned_expiry
        if self._use_supabase_rest:
            r = httpx.post(
                f"{self.supabase_url}/storage/v1/object/sign/{self.bucket_name}/{key}",
                headers={**self._sb_headers(), "Content-Type": "application/json"},
                json={"expiresIn": expires},
                timeout=10,
            )
            r.raise_for_status()
            signed_path = r.json().get("signedURL", "")
            if signed_path.startswith("http"):
                return signed_path
            return f"{self.supabase_url}/storage/v1{signed_path}"

        assert self._client is not None
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": key},
            ExpiresIn=expires,
        )

    def delete_file(self, key: str) -> None:
        if self._use_supabase_rest:
            httpx.delete(
                f"{self.supabase_url}/storage/v1/object/{self.bucket_name}/{key}",
                headers=self._sb_headers(),
                timeout=15,
            )
            return

        assert self._client is not None
        self._client.delete_object(Bucket=self.bucket_name, Key=key)

    def file_exists(self, key: str) -> bool:
        if self._use_supabase_rest:
            r = httpx.head(
                f"{self.supabase_url}/storage/v1/object/authenticated/{self.bucket_name}/{key}",
                headers=self._sb_headers(),
                timeout=10,
            )
            return r.status_code == 200

        assert self._client is not None
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError:
            return False

    def check_health(self) -> bool:
        if self._use_supabase_rest:
            try:
                r = httpx.get(
                    f"{self.supabase_url}/storage/v1/bucket/{self.bucket_name}",
                    headers=self._sb_headers(),
                    timeout=8,
                )
                return r.status_code == 200
            except Exception:
                return False

        if not self.access_key or not self.secret_key:
            return False
        assert self._client is not None
        try:
            self._client.head_bucket(Bucket=self.bucket_name)
            return True
        except Exception:
            return False


_storage_instance: StorageService | None = None


def get_storage_service() -> StorageService:
    global _storage_instance  # noqa: PLW0603
    if _storage_instance is None:
        _storage_instance = StorageService()
    return _storage_instance
