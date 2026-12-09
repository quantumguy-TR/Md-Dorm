from fastapi import APIRouter

from mdorm.ui.belge_routes import router as belge_router
from mdorm.ui.routes import router as page_router

router = APIRouter()
router.include_router(page_router)
router.include_router(belge_router)

__all__ = ["router"]
