"""Health-check endpoint."""

from fastapi import APIRouter

router = APIRouter(tags=["system"])


@router.get("/health")
def get_health() -> dict[str, str]:
    return {"status": "ok"}
