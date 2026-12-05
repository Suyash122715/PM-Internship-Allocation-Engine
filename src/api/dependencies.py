"""
API FastAPI Dependencies
========================
Dependency injection providers for database sessions, repositories, and application services.
"""

from __future__ import annotations
from typing import Generator
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from src.database.repository import AllocationRepository
from src.api.services.allocation_service import AllocationApiService
from src.api.services.auth_service import AuthApiService
from src.api.services.portal_service import PortalApiService


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Provides a transactional database session from the application session factory."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is None:
        raise RuntimeError("Database session factory is not initialized on app.state.")

    session: Session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_allocation_repository(
    session: Session = Depends(get_db_session),
) -> AllocationRepository:
    """Provides an AllocationRepository instance bound to the active request session."""
    return AllocationRepository(session)


def get_allocation_api_service(
    session: Session = Depends(get_db_session),
) -> AllocationApiService:
    """Provides an AllocationApiService instance."""
    return AllocationApiService(session)


def get_portal_api_service(
    session: Session = Depends(get_db_session),
) -> PortalApiService:
    """Provides a PortalApiService instance for student/company workflows."""
    return PortalApiService(session)


def get_auth_api_service(
    request: Request,
    session: Session = Depends(get_db_session),
) -> AuthApiService:
    """Provides an AuthApiService instance bound to configured JWT secret."""
    cfg = getattr(request.app.state, "api_config", None)
    jwt_secret = getattr(cfg, "jwt_secret_key", None) or ""
    return AuthApiService(session=session, jwt_secret_key=jwt_secret)
