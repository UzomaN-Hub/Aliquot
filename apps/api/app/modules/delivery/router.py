"""Result reports for staff (decision 041). Patients and doctors get theirs through
expiring links (next slice), never through these routes."""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from app.modules.auth.dependencies import CurrentUser, client_info
from app.modules.delivery import service
from app.modules.delivery.schemas import SampleReports

router = APIRouter(prefix="/v1/reports", tags=["reports"])


@router.get("/sample/{sample_id}", summary="A sample's report PDFs, newest first")
async def for_sample(sample_id: UUID, claims: CurrentUser) -> SampleReports:
    return await service.reports_for_sample(claims, sample_id)


@router.get(
    "/{report_id}/pdf",
    summary="Open one report (audited)",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def open_pdf(report_id: UUID, request: Request, claims: CurrentUser) -> Response:
    found = await service.open_report(claims, report_id, client_info(request))
    return Response(
        content=found.content,
        media_type="application/pdf",
        headers={
            # Shown in the browser's viewer; the name has the lab no., never the patient.
            "Content-Disposition": f'inline; filename="{found.filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
