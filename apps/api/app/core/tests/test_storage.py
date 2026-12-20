"""File storage (decision 041): keys can't escape the folder, files appear whole, and
production refuses to keep reports on the server's own (wiped-on-deploy) disk."""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any

import pytest
from pydantic import ValidationError

from app.core import storage
from app.core.config import Settings, get_settings


def _run[T](coroutine: Coroutine[Any, Any, T]) -> T:
    options: dict[str, Any] = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    return asyncio.run(coroutine, **options)


def test_a_file_is_stored_and_read_back() -> None:
    _run(storage.put("labs/x/reports/a/v1.pdf", b"%PDF-1.7 hello", "application/pdf"))
    assert _run(storage.get("labs/x/reports/a/v1.pdf")) == b"%PDF-1.7 hello"


def test_a_missing_file_is_a_storage_error() -> None:
    with pytest.raises(storage.StorageError):
        _run(storage.get("labs/x/reports/none.pdf"))


@pytest.mark.parametrize(
    "key", ["../secrets.txt", "labs/../../etc/passwd", "/etc/passwd", "Labs/X.pdf", "a//b"]
)
def test_keys_never_escape_the_storage_folder(key: str) -> None:
    with pytest.raises(ValueError, match="Invalid storage key"):
        _run(storage.put(key, b"x", "text/plain"))


def test_production_must_use_a_bucket() -> None:
    base = get_settings().model_dump()
    with pytest.raises(ValidationError, match="Production needs STORAGE_BACKEND=s3"):
        Settings(**{**base, "environment": "production", "storage_backend": "local"})
    with pytest.raises(ValidationError, match="needs S3_ENDPOINT_URL"):
        Settings(**{**base, "environment": "staging", "storage_backend": "s3"})
    with pytest.raises(ValidationError, match="must start with https://"):
        Settings(
            **{
                **base,
                "environment": "staging",
                "storage_backend": "s3",
                "s3_endpoint_url": "http://storage.example",
                "s3_bucket": "files",
                "s3_access_key_id": "id",
                "s3_secret_access_key": "secret",
            }
        )


def test_the_bucket_client_uses_the_configured_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Supabase now, R2 later: same client, only the settings differ (decision 069)."""
    import boto3

    seen: dict[str, Any] = {}
    monkeypatch.setattr(boto3, "client", lambda service, **options: seen.update(options))
    for name, value in {
        "STORAGE_BACKEND": "s3",
        "S3_ENDPOINT_URL": "https://ref.storage.supabase.co/storage/v1/s3",
        "S3_REGION": "eu-central-1",
        "S3_BUCKET": "aliquot-files",
        "S3_ACCESS_KEY_ID": "test-id",
        "S3_SECRET_ACCESS_KEY": "test-secret",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    storage._s3.cache_clear()
    try:
        storage._s3()
    finally:
        storage._s3.cache_clear()
        for name in ("STORAGE_BACKEND", "S3_ENDPOINT_URL", "S3_REGION", "S3_BUCKET"):
            monkeypatch.delenv(name)
        get_settings.cache_clear()
    assert seen["endpoint_url"] == "https://ref.storage.supabase.co/storage/v1/s3"
    assert seen["region_name"] == "eu-central-1"
    assert seen["config"].s3 == {"addressing_style": "path"}
