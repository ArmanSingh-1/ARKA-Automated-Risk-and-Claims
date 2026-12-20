import os
import logging

from ._http import get_json, to_int

logger = logging.getLogger(__name__)


def fetch_traffic_data(lat: float, lon: float) -> dict:
    """
    Fetches TomTom Flow Segment Data (absolute speeds, zoom level 10).
    Requires TRAFFIC_API_KEY environment variable.

    Returns {} when the key is missing or the call fails; fields TomTom omits
    come back as None.
    """
    api_key = os.getenv("TRAFFIC_API_KEY")
    if not api_key:
        logger.warning("TRAFFIC_API_KEY is missing. Returning empty traffic data.")
        return {}

    data = get_json(
        "TomTom",
        "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json",
        {"point": f"{lat},{lon}", "key": api_key},
    )
    flow = (data or {}).get("flowSegmentData")
    if not isinstance(flow, dict) or not flow:
        return {}

    closure = flow.get("roadClosure")
    return {
        "currentSpeed":       to_int(flow.get("currentSpeed")),
        "freeFlowSpeed":      to_int(flow.get("freeFlowSpeed")),
        "currentTravelTime":  to_int(flow.get("currentTravelTime")),
        "freeFlowTravelTime": to_int(flow.get("freeFlowTravelTime")),
        "roadClosure":        closure if isinstance(closure, bool) else None,
    }
