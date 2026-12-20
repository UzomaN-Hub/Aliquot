"""File storage for PDFs and logos (decision 041).

Two backends behind one interface:
- `local`: a folder on disk (`STORAGE_DIR`), for the laptop and tests;
- `s3`: a private bucket on any S3-compatible store, through boto3's S3 client:
  Supabase Storage for the showcase, Cloudflare R2 once funded (decision 069).

Nothing here is public. Files are read back through the API, which checks who is asking
first; there are no public bucket URLs. Keys are made by our code, never by a user,
and are checked anyway so a bad key can never escape the storage folder.
"""

import asyncio
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import get_settings

_KEY = re.compile(r"^[a-z0-9][a-z0-9/_.-]*$")


class StorageError(Exception):
    """The file store couldn't be reached or the file is missing. The message names
    no patient: keys are made of ids only."""


def _checked(key: str) -> str:
    if not _KEY.fullmatch(key) or ".." in key or "//" in key:
        raise ValueError("Invalid storage key")
    return key


async def put(key: str, data: bytes, content_type: str) -> None:
    key = _checked(key)
    if get_settings().storage_backend == "s3":
        await asyncio.to_thread(_s3_put, key, data, content_type)
    else:
        await asyncio.to_thread(_local_put, key, data)


async def get(key: str) -> bytes:
    key = _checked(key)
    if get_settings().storage_backend == "s3":
        return await asyncio.to_thread(_s3_get, key)
    return await asyncio.to_thread(_local_get, key)


# ── Local folder ─────────────────────────────────────────────────────────
def _path(key: str) -> Path:
    return Path(get_settings().storage_dir).resolve() / key


def _local_put(key: str, data: bytes) -> None:
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(path)  # appears whole or not at all


def _local_get(key: str) -> bytes:
    try:
        return _path(key).read_bytes()
    except FileNotFoundError as error:
        raise StorageError("File not found in storage") from error


# ── S3-compatible bucket (Supabase Storage now, Cloudflare R2 later) ──────
@lru_cache
def _s3() -> Any:
    import boto3
    from botocore.config import Config

    settings = get_settings()
    if settings.s3_access_key_id is None or settings.s3_secret_access_key is None:
        raise StorageError("S3 keys are not set")  # settings refuse this at start-up
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
        region_name=settings.s3_region,
        config=Config(
            connect_timeout=5,
            read_timeout=20,
            retries={"max_attempts": 3},
            # endpoint/bucket/key addresses: Supabase needs them, R2 accepts them.
            s3={"addressing_style": "path"},
        ),
    )


def _s3_put(key: str, data: bytes, content_type: str) -> None:
    try:
        _s3().put_object(
            Bucket=get_settings().s3_bucket, Key=key, Body=data, ContentType=content_type
        )
    except Exception as error:
        raise StorageError("File storage not reachable") from error


def _s3_get(key: str) -> bytes:
    try:
        response = _s3().get_object(Bucket=get_settings().s3_bucket, Key=key)
        body: bytes = response["Body"].read()
    except Exception as error:
        raise StorageError("File not found or storage not reachable") from error
    return body
