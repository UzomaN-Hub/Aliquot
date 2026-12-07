"""The audit log screen (PAGES 34, decision 044): read-only, newest first."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.audit import service
from app.modules.audit.schemas import AuditPage, AuditQuery
from app.modules.auth.dependencies import CurrentUser

router = APIRouter(prefix="/v1/audit", tags=["audit"])


@router.get("", summary="Who did what, newest first (Manager; Chief Scientists: own sections)")
async def browse(claims: CurrentUser, query: Annotated[AuditQuery, Query()]) -> AuditPage:
    return await service.browse(claims, query)
