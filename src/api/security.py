"""
API Security and Role-Based Access Control (RBAC)
=================================================
Defines user principals, roles, cryptographic HMAC-SHA256 JWT issuance/verification,
constant-time API key verification, and server-side authorization guards.

Security Invariants:
- Unsigned role headers (e.g. X-User-Role) are NEVER trusted.
- Unsigned bearer strings (e.g. Bearer ADMIN:user) are NEVER trusted.
- Every Bearer token must carry a valid HMAC-SHA256 signature and non-expired `exp` claim.
- Production environments reject weak/default secrets via APIConfig.
"""

from __future__ import annotations
import base64
import hashlib
import hmac
import json
import secrets
import time
from enum import Enum
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field

from fastapi import Header, HTTPException, Request, Security, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

PBKDF2_ALGORITHM = "sha256"
PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    """Hashes a plaintext password with a per-user random salt using PBKDF2-HMAC-SHA256."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        PBKDF2_ALGORITHM,
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return (
        f"pbkdf2_{PBKDF2_ALGORITHM}${PBKDF2_ITERATIONS}$"
        f"{_b64url_encode(salt)}${_b64url_encode(digest)}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifies a plaintext password against a stored PBKDF2 hash in constant time."""
    if not password or not stored_hash:
        return False
    try:
        scheme, iter_str, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if scheme != f"pbkdf2_{PBKDF2_ALGORITHM}":
            return False
        iterations = int(iter_str)
        if iterations < 100_000:
            return False
        salt = _b64url_decode(salt_b64)
        expected_digest = _b64url_decode(digest_b64)
        actual_digest = hashlib.pbkdf2_hmac(
            PBKDF2_ALGORITHM,
            password.encode("utf-8"),
            salt,
            iterations,
        )
        return hmac.compare_digest(actual_digest, expected_digest)
    except Exception:
        return False


security_bearer = HTTPBearer(auto_error=False)


class Role(str, Enum):
    """User roles recognized by PMIS."""
    SCHEME_ADMIN = "SCHEME_ADMIN"
    SYSTEM_AUDITOR = "SYSTEM_AUDITOR"
    EMPLOYER = "EMPLOYER"
    APPLICANT = "APPLICANT"


@dataclass
class UserPrincipal:
    """Authenticated user context."""
    user_id: str
    role: Role
    organization_id: Optional[str] = None
    scopes: List[str] = field(default_factory=list)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_access_token(
    *,
    user_id: str,
    role: Role,
    secret_key: str,
    organization_id: Optional[str] = None,
    expires_in_seconds: int = 3600,
) -> str:
    """
    Mints a cryptographically signed HS256 JWT containing user_id, role,
    optional organization_id, and expiration timestamp.
    """
    if not secret_key:
        raise ValueError("JWT secret key must not be empty.")
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: Dict[str, Any] = {
        "sub": user_id,
        "role": role.value,
        "iat": now,
        "exp": now + max(1, int(expires_in_seconds)),
    }
    if organization_id:
        payload["org_id"] = organization_id

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_access_token(token: str, secret_key: str) -> UserPrincipal:
    """
    Verifies an HS256 JWT signature, expiration, and claims.
    Raises HTTPException(401) on any tampering, expiry, or malformed payload.
    """
    if not secret_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Server JWT verification key is not configured.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token format.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if header.get("alg") != "HS256":
            raise ValueError("Unsupported JWT algorithm")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Signature mismatch")

        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        exp = payload.get("exp")
        if not isinstance(exp, (int, float)) or time.time() >= float(exp):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bearer token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        role = Role(str(payload.get("role", "")).upper().strip())
        sub = str(payload.get("sub", "")).strip()
        if not sub:
            raise ValueError("Missing subject")
        org_id = payload.get("org_id")
        if org_id is not None:
            org_id = str(org_id).strip() or None
        return UserPrincipal(user_id=sub, role=role, organization_id=org_id)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or tampered bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def authenticate_user(
    request: Request,
    authorization: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> UserPrincipal:
    """
    Authenticates incoming request and establishes a verified UserPrincipal.
    Accepts ONLY:
    1. X-API-Key verified in constant time against app.state.api_config.admin_api_key
    2. Signed HS256 Bearer JWT verified against app.state.api_config.jwt_secret_key
    """
    cfg = getattr(request.app.state, "api_config", None)
    expected_api_key = getattr(cfg, "admin_api_key", None)
    jwt_secret = getattr(cfg, "jwt_secret_key", None) or ""

    # 1. X-API-Key authentication (constant-time)
    if x_api_key:
        cleaned_api_key = x_api_key.strip()
        if cleaned_api_key and expected_api_key and secrets.compare_digest(cleaned_api_key, expected_api_key):
            return UserPrincipal(
                user_id="admin-service",
                role=Role.SCHEME_ADMIN,
                scopes=["all"],
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API Key.",
        )

    # 2. Signed Bearer JWT authentication
    if authorization and authorization.credentials:
        return verify_access_token(authorization.credentials, jwt_secret)

    # Missing credentials entirely
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing authentication credentials. Provide a signed Bearer JWT or valid X-API-Key.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_roles(*allowed_roles: Role):
    """Factory creating dependency enforcing that principal holds one of the allowed roles."""
    def role_checker(principal: UserPrincipal = Security(authenticate_user)) -> UserPrincipal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access forbidden: User role '{principal.role.value}' does not have required "
                    f"permissions. Required: {[r.value for r in allowed_roles]}"
                ),
            )
        return principal
    return role_checker
