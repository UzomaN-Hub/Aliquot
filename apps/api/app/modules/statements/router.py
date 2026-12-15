"""Lab statements (PAGES 33, decision 060): the Manager only."""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from app.modules.auth.dependencies import ManagerOnly, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.statements import service
from app.modules.statements.schemas import (
    DownloadRequest,
    StatementOut,
    StatementRequest,
    StatementView,
)

router = APIRouter(prefix="/v1/statements", tags=["statements"])


@router.post("", summary="Ask for a statement (authenticator code); the worker makes it")
async def request_statement(
    body: StatementRequest, request: Request, claims: ManagerOnly, key: IdempotencyKey
) -> StatementOut:
    del key  # the authenticator code works once: a repeat is refused, never duplicated
    return await service.request_statement(claims, body, client_info(request))


@router.get("", summary="The lab's statements, newest first")
async def list_statements(claims: ManagerOnly) -> list[StatementOut]:
    return await service.list_statements(claims)


@router.get("/{statement_id}", summary="Read a statement on screen (audited)")
async def view(statement_id: UUID, request: Request, claims: ManagerOnly) -> StatementView:
    return await service.view(claims, statement_id, client_info(request))


@router.post(
    "/{statement_id}/download",
    summary="Download the PDF: the authenticator code again and a written reason (audited)",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download(
    statement_id: UUID,
    body: DownloadRequest,
    request: Request,
    claims: ManagerOnly,
    key: IdempotencyKey,
) -> Response:
    del key  # as above: the code makes each download its own request
    document, name = await service.download(claims, statement_id, body, client_info(request))
    return Response(
        content=document,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
