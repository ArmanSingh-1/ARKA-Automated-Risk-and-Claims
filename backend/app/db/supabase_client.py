import base64
import json
import logging
import os
import threading
from importlib.metadata import PackageNotFoundError, version

from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

logger = logging.getLogger(__name__)

_supabase_client: Client | None = None
_client_lock = threading.Lock()

MIN_SUPABASE_VERSION = (2, 15)   # first releases that accept sb_secret_... keys


def _check_library_version() -> None:
    """A stale virtualenv (old supabase-py) rejects new-style keys with 'Invalid API key'."""
    try:
        installed = version("supabase")
        parts = tuple(int(p) for p in installed.split(".")[:2])
    except (PackageNotFoundError, ValueError):
        return
    if parts < MIN_SUPABASE_VERSION:
        raise EnvironmentError(
            f"supabase-py {installed} is installed but this project needs >= "
            f"{'.'.join(map(str, MIN_SUPABASE_VERSION))}. Run `uv sync` in backend/ to update the virtualenv."
        )


def _check_service_key(key: str) -> None:
    """Fail early, with a clear message, when the wrong kind of key is configured."""
    if key.startswith("sb_publishable_"):
        raise EnvironmentError(
            "SUPABASE_SERVICE_ROLE_KEY is a *publishable* key. The backend needs the "
            "secret key (sb_secret_...) or the legacy service_role JWT — see "
            "Supabase → Project Settings → API Keys."
        )
    if key.count(".") == 2:  # legacy JWT: make sure it is service_role, not anon
        try:
            payload = key.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
            if claims.get("role") and claims["role"] != "service_role":
                raise EnvironmentError(
                    f"SUPABASE_SERVICE_ROLE_KEY has role '{claims['role']}', expected 'service_role'."
                )
        except (ValueError, IndexError):
            pass  # not decodable — let Supabase decide


def get_supabase() -> Client:
    """
    Returns a singleton Supabase client using the SERVICE ROLE / secret key.
    This key bypasses Row Level Security so the backend can freely insert into
    trigger_data and update policy columns that clients may not touch.

    Both key formats work (requires supabase-py >= 2.15):
      * new secret keys:        sb_secret_...
      * legacy service_role JWT: eyJ...
    """
    global _supabase_client
    if _supabase_client is not None:
        return _supabase_client

    with _client_lock:                      # cold-start requests must not each build a client
        if _supabase_client is None:
            url = os.getenv("SUPABASE_URL")
            key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

            if not url or not key:
                raise EnvironmentError(
                    "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in backend/.env"
                )
            _check_service_key(key)
            _check_library_version()

            _supabase_client = create_client(url, key)
            logger.info("Supabase client initialized successfully.")

    return _supabase_client
