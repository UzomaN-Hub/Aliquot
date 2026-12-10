"""Home, by role (PAGES 9, decision 053). Read-only."""

from fastapi import APIRouter

from app.modules.auth.dependencies import CurrentUser
from app.modules.home import service
from app.modules.home.schemas import FrontDeskHome

router = APIRouter(prefix="/v1/home", tags=["home"])


@router.get("/front-desk", summary="Results to give out, samples to collect, requests to pay")
async def front_desk(claims: CurrentUser) -> FrontDeskHome:
    return await service.front_desk(claims)
