"""
API Configuration Settings
==========================
Defines environment-driven configuration for the FastAPI service,
including database connectivity, security settings, CORS allowlists, pagination limits,
and request timeouts. Enforces strict cryptographic secret and origin requirements
in production environments.
"""

from __future__ import annotations
import os
from typing import List, Optional, Sequence
from urllib.parse import urlparse

KNOWN_INSECURE_SECRETS = {
    "pmis-admin-secret-key",
    "pmis-jwt-secret-key",
    "test-admin-key",
    "admin",
    "secret",
    "password",
    "change-me",
}

DEFAULT_DEV_CORS_ORIGINS: List[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]


def parse_and_validate_cors_origins(
    raw_origins: Optional[Sequence[str] | str],
    *,
    env: str,
) -> List[str]:
    """
    Parses and validates CORS allowed origins.
    - Rejects wildcard '*' in all environments (credentials=True requires explicit origins).
    - In production, requires at least one explicit valid http(s)://host[:port] origin.
    - In development/test, falls back to explicit localhost frontend origins when unset.
    """
    if raw_origins is None:
        raw_env = os.getenv("PMIS_CORS_ORIGINS")
        if raw_env is None or not raw_env.strip():
            if env == "production":
                raise ValueError(
                    "Production startup rejected: PMIS_CORS_ORIGINS must be configured "
                    "with at least one explicit deployed frontend origin (e.g., https://pmis.example.gov.in)."
                )
            return list(DEFAULT_DEV_CORS_ORIGINS)
        candidates = [item.strip() for item in raw_env.split(",") if item.strip()]
    elif isinstance(raw_origins, str):
        candidates = [item.strip() for item in raw_origins.split(",") if item.strip()]
    else:
        candidates = [str(item).strip() for item in raw_origins if str(item).strip()]

    if not candidates:
        raise ValueError(
            "CORS configuration rejected: at least one explicit origin must be configured."
        )

    validated: List[str] = []
    for origin in candidates:
        if origin == "*" or "*" in origin:
            raise ValueError(
                f"CORS configuration rejected: wildcard origin '{origin}' is prohibited."
            )
        parsed = urlparse(origin)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                f"CORS configuration rejected: invalid origin '{origin}'. Expected http(s)://host[:port]."
            )
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError(
                f"CORS configuration rejected: origin '{origin}' must not include a path, query, or fragment."
            )
        normalized = f"{parsed.scheme}://{parsed.netloc}"
        if normalized not in validated:
            validated.append(normalized)

    return validated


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
        cors_origins: Optional[Sequence[str] | str] = None,
        default_page_size: int = 50,
        max_page_size: int = 200,
        enable_docs: Optional[bool] = None,
    ):
        self.env = (env or os.getenv("PMIS_ENV", "development")).lower().strip()
        if self.env == "prod":
            self.env = "production"
        self.database_url = database_url or os.getenv("DATABASE_URL", "sqlite:///pmis.db")
        self.api_prefix = api_prefix
        self.api_title = api_title
        self.api_version = api_version

        # In production, require strong explicitly configured secrets
        raw_admin_key = admin_api_key if admin_api_key is not None else os.getenv("PMIS_ADMIN_API_KEY")
        if raw_admin_key is not None:
            raw_admin_key = raw_admin_key.strip() or None
        raw_jwt_secret = jwt_secret_key if jwt_secret_key is not None else os.getenv("PMIS_JWT_SECRET")
        if raw_jwt_secret is not None:
            raw_jwt_secret = raw_jwt_secret.strip() or None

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

        self.cors_origins: List[str] = parse_and_validate_cors_origins(
            cors_origins,
            env=self.env,
        )
        self.default_page_size = default_page_size
        self.max_page_size = max_page_size
