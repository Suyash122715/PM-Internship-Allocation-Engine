"""
API v1 Router Aggregator
========================
Combines allocation endpoints and v1 health probe into a unified /api/v1 router.
"""

from fastapi import APIRouter
from src.api.routers.v1.allocations import router as allocations_router
from src.api.routers.v1.health import router as health_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(allocations_router)
