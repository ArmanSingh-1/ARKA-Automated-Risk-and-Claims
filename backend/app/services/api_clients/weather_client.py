import os
import logging

from ._http import get_json, to_float

logger = logging.getLogger(__name__)


def fetch_weather_data(lat: float, lon: float) -> dict:
    """
    Fetches real-time weather data from OpenWeatherMap (Current Weather API).
    Requires WEATHER_API_KEY environment variable.

    Returns {} when the key is missing or the call fails. Individual fields the
    provider omits come back as None (never as a made-up 0), except rainfall_mm
    which OpenWeatherMap omits when there is no precipitation (0.0).
    rainfall_window_h says whether rainfall_mm is a 3-hour or a 1-hour total.
    """
    api_key = os.getenv("WEATHER_API_KEY")
    if not api_key:
        logger.warning("WEATHER_API_KEY is missing. Returning empty weather data.")
        return {}

    data = get_json(
        "OpenWeatherMap",
        "https://api.openweathermap.org/data/2.5/weather",
        {"lat": lat, "lon": lon, "appid": api_key, "units": "metric"},
    )
    if not isinstance(data, dict):
        return {}

    main = data.get("main")
    if not isinstance(main, dict):
        return {}

    wind = data.get("wind") if isinstance(data.get("wind"), dict) else {}
    rain = data.get("rain") if isinstance(data.get("rain"), dict) else {}

    wind_ms = to_float(wind.get("speed"))
    rain_1h = to_float(rain.get("1h"))
    rain_3h = to_float(rain.get("3h"))
    # The heavy-rainfall trigger is "> 15 mm in 3 hours", so prefer the 3-hour total.
    # A 1-hour total is only a LOWER BOUND of the 3-hour total: it can miss an alert but
    # never raise a false one. rainfall_window_h records which window rainfall_mm covers,
    # so the two are never mixed up downstream. No precipitation reported -> 0.0, window None.
    if rain_3h is not None:
        rainfall, window_h = rain_3h, 3
    elif rain_1h is not None:
        rainfall, window_h = rain_1h, 1
    else:
        rainfall, window_h = 0.0, None
    feels_like = to_float(main.get("feels_like"))

    return {
        "temperature_c": to_float(main.get("temp")),
        "feels_like_c":  feels_like,
        "heat_index_c":  feels_like,
        "wind_speed":    round(wind_ms * 3.6, 2) if wind_ms is not None else None,
        "rainfall_mm":   rainfall,
        "rainfall_window_h": window_h,
        "humidity_pct":  to_float(main.get("humidity")),
        "visibility":    to_float(data.get("visibility")),
    }
