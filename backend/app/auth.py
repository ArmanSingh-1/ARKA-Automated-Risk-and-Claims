"""Authentication helpers for protected API routes."""

import logging
import os
import secrets
from typing import Optional

from fastapi import Header, HTTPException

logger = logging.getLogger(__name__)


def require_admin(x_admin_token: Optional[str] = Header(default=None)) -> None:
    """
    Guards operational endpoints (e.g. POST /api/trigger/run-now).

    Requires the `X-Admin-Token` header to equal the ADMIN_API_KEY env var.
    If ADMIN_API_KEY is not configured the endpoint is disabled (503) rather than
    left open.
    """
    expected = os.getenv("ADMIN_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin endpoints are disabled (ADMIN_API_KEY is not set).")
    if not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing admin token.")


def get_current_user(authorization: Optional[str] = Header(default=None)):
    """
    Resolves the signed-in Supabase user from `Authorization: Bearer <access_token>`.
    The token is verified by Supabase Auth, so a client can not impersonate anyone.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer token.")

    from app.db.supabase_client import get_supabase
    try:
        result = get_supabase().auth.get_user(token)
    except EnvironmentError:
        raise HTTPException(status_code=503, detail="Authentication service is not configured.")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")

    user = getattr(result, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    return user
