"""File storage for PDFs and logos (decision 041).

Two backends behind one interface:
- `local`: a folder on disk (`STORAGE_DIR`), for the laptop and tests;
- `r2`: a private Cloudflare R2 bucket, through boto3's S3 client (R2 speaks the S3 API).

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
    if get_settings().storage_backend == "r2":
        await asyncio.to_thread(_r2_put, key, data, content_type)
    else:
        await asyncio.to_thread(_local_put, key, data)


async def get(key: str) -> bytes:
    key = _checked(key)
    if get_settings().storage_backend == "r2":
        return await asyncio.to_thread(_r2_get, key)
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


# ── Cloudflare R2 ────────────────────────────────────────────────────────
@lru_cache
def _r2() -> Any:
    import boto3
    from botocore.config import Config

    settings = get_settings()
    if settings.r2_access_key_id is None or settings.r2_secret_access_key is None:
        raise StorageError("R2 keys are not set")  # settings refuse this at start-up
    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.r2_access_key_id.get_secret_value(),
        aws_secret_access_key=settings.r2_secret_access_key.get_secret_value(),
        region_name="auto",
        config=Config(connect_timeout=5, read_timeout=20, retries={"max_attempts": 3}),
    )


def _r2_put(key: str, data: bytes, content_type: str) -> None:
    try:
        _r2().put_object(
            Bucket=get_settings().r2_bucket, Key=key, Body=data, ContentType=content_type
        )
    except Exception as error:
        raise StorageError("File storage not reachable") from error


def _r2_get(key: str) -> bytes:
    try:
        response = _r2().get_object(Bucket=get_settings().r2_bucket, Key=key)
        body: bytes = response["Body"].read()
    except Exception as error:
        raise StorageError("File not found or storage not reachable") from error
    return body
