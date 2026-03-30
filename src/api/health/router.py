from fastapi import APIRouter

router = APIRouter()


@router.get("/health", tags=["health"], include_in_schema=False)
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}
