from typing import Annotated, Any

from fastapi import APIRouter, File, Request, Response, UploadFile

from app.modules.auth.dependencies import CurrentUser, client_info
from app.modules.idempotency.dependencies import IdempotencyKey
from app.modules.tenants import service
from app.modules.tenants.schemas import LabBrandingResponse, LabSettingsOut, LabSettingsUpdate

router = APIRouter(prefix="/v1/labs", tags=["labs"])


@router.get("/{slug}/branding", summary="Public branding of a lab")
async def get_branding(slug: str) -> LabBrandingResponse:
    """Lab name and status for the sign-in page. No sign-in needed; no private data."""
    lab = await service.get_branding(slug)
    return LabBrandingResponse(
        name=lab.name,
        slug=lab.slug,
        status=lab.status,
        logo_version=service.logo_version(lab.logo_key),
    )


@router.get(
    "/{slug}/logo",
    summary="Public: the lab's logo (PNG or JPEG)",
    response_class=Response,
    responses={200: {"content": {"image/png": {}, "image/jpeg": {}}}},
)
async def get_logo(slug: str) -> Response:
    data, media_type = await service.public_logo(slug)
    return Response(
        content=data,
        media_type=media_type,
        # Each upload has a new address (?v=…), so a cached copy is never stale.
        headers={"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )


# ── The signed-in lab's own settings (PAGES 32, decision 046) ────────────
lab_router = APIRouter(prefix="/v1/lab", tags=["lab settings"])


@lab_router.get("/settings", summary="The lab's details, logo, signatories and timings")
async def settings(claims: CurrentUser) -> LabSettingsOut:
    return await service.lab_settings(claims)


@lab_router.patch("/settings", summary="Change details, signatories or timings (Manager)")
async def update_settings(
    body: LabSettingsUpdate, request: Request, claims: CurrentUser, key: IdempotencyKey
) -> LabSettingsOut | dict[str, Any]:
    return await service.update_lab_settings(claims, body, key, client_info(request))


@lab_router.put("/logo", summary="Upload the logo: PNG or JPEG, 300 KB at most (Manager)")
async def upload_logo(
    logo: Annotated[UploadFile, File()], request: Request, claims: CurrentUser, key: IdempotencyKey
) -> LabSettingsOut:
    # Read one byte past the limit: enough to refuse a big file without holding it all.
    data = await logo.read(service.MAX_LOGO_BYTES + 1)
    del key  # a repeat upload of the same file simply sets the same logo again
    return await service.set_logo(claims, data, client_info(request))


@lab_router.delete("/logo", summary="Stop using the logo (Manager); the file is kept")
async def remove_logo(request: Request, claims: CurrentUser, key: IdempotencyKey) -> LabSettingsOut:
    del key
    return await service.remove_logo(claims, client_info(request))
