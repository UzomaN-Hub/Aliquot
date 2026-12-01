from typing import Annotated

from fastapi import Depends, Header


async def idempotency_key(
    idempotency_key: Annotated[str | None, Header(min_length=8, max_length=200)] = None,
) -> str | None:
    """The optional `Idempotency-Key` header (8 to 200 characters). Every lab write
    takes it as `key: IdempotencyKey` and passes it to `idempotency.run_once`."""
    return idempotency_key


IdempotencyKey = Annotated[str | None, Depends(idempotency_key)]
