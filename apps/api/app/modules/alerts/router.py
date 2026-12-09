"""Critical alerts for Chief Scientists and the Manager (PAGES 10, decision 045)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from app.modules.alerts import service
from app.modules.alerts.schemas import AcknowledgeRequest, AlertOut, AlertsOut
from app.modules.auth.dependencies import CurrentUser, client_info
from app.modules.idempotency.dependencies import IdempotencyKey

router = APIRouter(prefix="/v1/alerts", tags=["alerts"])


@router.get("", summary="Open critical alerts, and those closed in the last 7 days")
async def list_alerts(claims: CurrentUser) -> AlertsOut:
    return await service.list_alerts(claims)


@router.post("/{alert_id}/acknowledge", summary="Acknowledge: stops the escalation")
async def acknowledge(
    alert_id: UUID,
    body: AcknowledgeRequest,
    request: Request,
    claims: CurrentUser,
    key: IdempotencyKey,
) -> AlertOut | dict[str, Any]:
    return await service.acknowledge(claims, alert_id, body.how, key, client_info(request))
