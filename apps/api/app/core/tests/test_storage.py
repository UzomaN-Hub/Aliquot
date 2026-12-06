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


def test_production_must_use_r2() -> None:
    base = get_settings().model_dump()
    with pytest.raises(ValidationError, match="Production needs STORAGE_BACKEND=r2"):
        Settings(**{**base, "environment": "production", "storage_backend": "local"})
    with pytest.raises(ValidationError, match="needs R2_ACCOUNT_ID"):
        Settings(**{**base, "environment": "staging", "storage_backend": "r2"})
