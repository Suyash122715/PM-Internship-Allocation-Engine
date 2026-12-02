"""
API v1 Router Aggregator
========================
Combines allocation, auth, student, company, and health endpoints into /api/v1.
"""

from fastapi import APIRouter
from src.api.routers.v1.allocations import router as allocations_router
from src.api.routers.v1.auth import router as auth_router
from src.api.routers.v1.companies import router as companies_router
from src.api.routers.v1.health import router as health_router
from src.api.routers.v1.students import router as students_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(allocations_router)
api_v1_router.include_router(students_router)
api_v1_router.include_router(companies_router)
