from fastapi import APIRouter

from src.api.health.router import router as health_router
from src.api.payments.router import router as payments_router
from src.bootstrap.config import Settings


def create_api_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    router.include_router(health_router)
    router.include_router(payments_router, prefix=settings.app.api_v1_prefix)
    return router
