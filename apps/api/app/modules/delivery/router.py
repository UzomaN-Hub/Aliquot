"""Result reports for staff (decisions 041, 042) and the patient's result link
(decision 043). The public routes take the link's token in the request body, never in
the URL, so it can't land in an access log."""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from app.modules.auth.dependencies import CurrentUser, client_info
from app.modules.delivery import service
from app.modules.delivery.schemas import (
    GrantIn,
    LinkIn,
    LinkOpened,
    LinkOpenIn,
    LinkState,
    PatientLinkOut,
    SampleReports,
)
from app.modules.idempotency.dependencies import IdempotencyKey

router = APIRouter(prefix="/v1/reports", tags=["reports"])


@router.get("/sample/{sample_id}", summary="A sample's report PDFs, newest first")
async def for_sample(sample_id: UUID, claims: CurrentUser) -> SampleReports:
    return await service.reports_for_sample(claims, sample_id)


@router.post(
    "/sample/{sample_id}/patient-link",
    summary="Make the patient's result link (Front Desk, Manager); replaces older ones",
)
async def patient_link(
    sample_id: UUID, request: Request, claims: CurrentUser, key: IdempotencyKey
) -> PatientLinkOut:
    # The key is accepted like every write, but the answer holds the only copy of the
    # token, so it isn't stored for replay; a repeat makes a newer link (decision 043).
    del key
    return await service.create_patient_link(claims, sample_id, client_info(request))


@router.get(
    "/{report_id}/pdf",
    summary="Open one report (audited)",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def open_pdf(report_id: UUID, request: Request, claims: CurrentUser) -> Response:
    found = await service.open_report(claims, report_id, client_info(request))
    return _pdf(found)


def _pdf(found: service.ReportFile) -> Response:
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


# ── Public: the patient's result link (PAGES 35-36) ──────────────────────
public = APIRouter(prefix="/v1/public/result-links", tags=["public"])


@public.post("/check", summary="Is this link usable, and whose lab is it?")
async def check(body: LinkIn) -> LinkState:
    return await service.check_link(body.token)


@public.post("/open", summary="Open the results with the last 4 digits of the phone")
async def open_link(body: LinkOpenIn, request: Request) -> LinkOpened:
    return await service.open_link(body.token, body.digits, client_info(request))


@public.post(
    "/pdf",
    summary="Download the report PDF (needs the 15-minute grant from /open)",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def patient_pdf(body: GrantIn, request: Request) -> Response:
    found = await service.patient_pdf(body.grant, client_info(request))
    response = _pdf(found)
    # The patient keeps their own copy: offered as a download.
    response.headers["Content-Disposition"] = f'attachment; filename="{found.filename}"'
    return response
