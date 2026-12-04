"""
FastAPI Application Factory
===========================
Configures and initializes the PMIS FastAPI service with routing, middleware,
database session bindings, and OpenAPI documentation metadata.
"""

from __future__ import annotations
from typing import Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

from src.database.config import DatabaseConfig, get_session_factory
from src.logging_config import configure_logging
from src.api.config import APIConfig
from src.api.middleware import RequestCorrelationMiddleware
from src.api.errors import register_exception_handlers
from src.api.routers.v1.router import api_v1_router
from src.api.routers.v1.health import router as root_health_router


def create_app(
    api_config: Optional[APIConfig] = None,
    db_config: Optional[DatabaseConfig] = None,
    session_factory: Optional[sessionmaker] = None,
) -> FastAPI:
    """
    Constructs and configures a FastAPI application instance.
    Supports dependency injection of database config or session_factory for testing.
    """
    cfg = api_config or APIConfig()
    configure_logging()

    app = FastAPI(
        title=cfg.api_title,
        version=cfg.api_version,
        description=(
            "AI-Based Smart Internship Allocation Engine for Prime Minister's Internship Scheme (PMIS).\n"
            "Provides durable queue submission, lifecycle status tracking, quota-compliant "
            "allocation outcomes, and privacy-preserving candidate explanations."
        ),
        docs_url="/docs" if cfg.enable_docs else None,
        redoc_url="/redoc" if cfg.enable_docs else None,
        openapi_url="/openapi.json" if cfg.enable_docs else None,
    )

    app.state.api_config = cfg

    # Database Initialization
    if session_factory is not None:
        app.state.session_factory = session_factory
    else:
        database_cfg = db_config or DatabaseConfig(cfg.database_url)
        engine = database_cfg.create_engine()
        app.state.engine = engine
        app.state.session_factory = get_session_factory(engine)

    # Middleware
    app.add_middleware(RequestCorrelationMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-API-Key",
            "Idempotency-Key",
            "X-Correlation-ID",
        ],
    )

    # Exception Handlers
    register_exception_handlers(app)

    # Routers
    app.include_router(root_health_router)  # /health root alias
    app.include_router(api_v1_router)       # /api/v1 prefix

    return app
