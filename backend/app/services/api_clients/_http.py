"""Shared helpers for the third-party data-provider clients."""

import logging
import math
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)

# (connect timeout, read timeout) in seconds. A hung provider must never be able
# to stall the scheduler thread or the /api/trigger/run-now request.
REQUEST_TIMEOUT = (3.05, 10)


def get_json(service: str, url: str, params: dict) -> Optional[dict]:
    """
    GET `url` and return the decoded JSON object, or None on any failure.

    Failures are logged WITHOUT the exception text: requests embeds the full URL
    (including the API key in the query string) in its error messages, so
    logging `str(e)` would leak provider keys into the logs.
    """
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else None
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else "?"
        logger.error("%s request failed: HTTP %s", service, status)
    except requests.RequestException as e:
        logger.error("%s request failed: %s", service, type(e).__name__)
    except ValueError:
        logger.error("%s returned a non-JSON response", service)
    return None


def to_float(value: Any) -> Optional[float]:
    """Best-effort float conversion. Returns None for None, '', '-', NaN, junk."""
    if value is None or isinstance(value, bool):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def to_int(value: Any) -> Optional[int]:
    """Best-effort int conversion (rounds floats). Returns None when not numeric."""
    f = to_float(value)
    return None if f is None else int(round(f))
