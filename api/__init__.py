from fastapi import APIRouter

from .income import router as income_router

api_router = APIRouter(prefix="/api")
api_router.include_router(income_router)
