"""
Common API Schemas
==================
Shared pagination, error, and health check schemas.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ErrorDetails(BaseModel):
    code: str
    message: str
    status_code: int
    correlation_id: Optional[str] = None
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    error: ErrorDetails


class PaginationMetadata(BaseModel):
    current_page: int = Field(..., ge=1, description="Current page number")
    page_size: int = Field(..., ge=1, le=500, description="Items per page")
    total_pages: int = Field(..., ge=0, description="Total number of pages")
    total_records: int = Field(..., ge=0, description="Total records matching criteria")


class HealthResponse(BaseModel):
    status: str = Field(default="HEALTHY", description="Service health state")
    database_connected: bool = Field(..., description="Whether database connection probe succeeded")
    dialect: Optional[str] = Field(default=None, description="Database dialect in use")
    timestamp: str = Field(..., description="UTC timestamp of the health check")
    version: str = Field(default="1.0.0", description="API Service version")
