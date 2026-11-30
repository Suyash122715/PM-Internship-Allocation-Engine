"""
API Configuration Settings
==========================
Defines environment-driven configuration for the FastAPI service,
including database connectivity, security settings, pagination limits,
and request timeouts. Enforces strict cryptographic secret requirements
in production environments.
"""

from __future__ import annotations
import os
from typing import Optional

KNOWN_INSECURE_SECRETS = {
    "pmis-admin-secret-key",
    "pmis-jwt-secret-key",
    "test-admin-key",
    "admin",
    "secret",
    "password",
    "change-me",
}


class APIConfig:
    """Configuration container for the PMIS API service."""

    def __init__(
        self,
        database_url: Optional[str] = None,
        env: Optional[str] = None,
        api_prefix: str = "/api/v1",
        api_title: str = "PMIS Smart Internship Allocation Engine API",
        api_version: str = "1.0.0",
        admin_api_key: Optional[str] = None,
        jwt_secret_key: Optional[str] = None,
        default_page_size: int = 50,
        max_page_size: int = 200,
        enable_docs: Optional[bool] = None,
    ):
        self.env = (env or os.getenv("PMIS_ENV", "development")).lower().strip()
        self.database_url = database_url or os.getenv("DATABASE_URL", "sqlite:///pmis.db")
        self.api_prefix = api_prefix
        self.api_title = api_title
        self.api_version = api_version

        # In production, require strong explicitly configured secrets
        raw_admin_key = admin_api_key or os.getenv("PMIS_ADMIN_API_KEY")
        raw_jwt_secret = jwt_secret_key or os.getenv("PMIS_JWT_SECRET")

        if self.env == "production":
            if not raw_admin_key or raw_admin_key in KNOWN_INSECURE_SECRETS or len(raw_admin_key) < 32:
                raise ValueError(
                    "Production startup rejected: PMIS_ADMIN_API_KEY must be configured "
                    "with a cryptographically secure key of at least 32 characters."
                )
            if not raw_jwt_secret or raw_jwt_secret in KNOWN_INSECURE_SECRETS or len(raw_jwt_secret) < 32:
                raise ValueError(
                    "Production startup rejected: PMIS_JWT_SECRET must be configured "
                    "with a cryptographically secure key of at least 32 characters."
                )
            self.admin_api_key = raw_admin_key
            self.jwt_secret_key = raw_jwt_secret
            self.enable_docs = False if enable_docs is None else enable_docs
        else:
            # Isolated Development / Test defaults
            self.admin_api_key = raw_admin_key or "test-admin-key"
            self.jwt_secret_key = raw_jwt_secret or "test-jwt-secret-key-32-chars-long"
            self.enable_docs = True if enable_docs is None else enable_docs

        self.default_page_size = default_page_size
        self.max_page_size = max_page_size
