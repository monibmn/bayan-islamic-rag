from fastapi import APIRouter

from app.api.routers import admin, auth, chat, misc, sources

router = APIRouter()
router.include_router(misc.router)
router.include_router(auth.router)
router.include_router(chat.router)
router.include_router(sources.router)
router.include_router(admin.router)
