import os
import logging

from ._http import get_json, to_int

logger = logging.getLogger(__name__)


def fetch_aqi_data(lat: float, lon: float) -> dict:
    """
    Fetches air quality index from the WAQI API (aqicn.org).
    Requires AQI_API_KEY environment variable.

    WAQI sometimes returns "-" (or another non-numeric string) when a station has
    no reading. That is treated as "no data" (empty dict) so it can never reach
    the INTEGER aqi_index column and fail the whole bulk insert.
    """
    api_key = os.getenv("AQI_API_KEY")
    if not api_key:
        logger.warning("AQI_API_KEY is missing. Returning empty AQI data.")
        return {}

    result = get_json(
        "WAQI",
        f"https://api.waqi.info/feed/geo:{lat};{lon}/",
        {"token": api_key},
    )
    if not result or result.get("status") != "ok":
        return {}

    data = result.get("data")
    aqi = to_int(data.get("aqi")) if isinstance(data, dict) else None
    if aqi is None:
        logger.warning("WAQI returned no numeric AQI for (%s, %s).", lat, lon)
        return {}
    return {"aqi_index": aqi}
