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
    rainfall = rain_1h if rain_1h is not None else (rain_3h if rain_3h is not None else 0.0)
    feels_like = to_float(main.get("feels_like"))

    return {
        "temperature_c": to_float(main.get("temp")),
        "feels_like_c":  feels_like,
        "heat_index_c":  feels_like,
        "wind_speed":    round(wind_ms * 3.6, 2) if wind_ms is not None else None,
        "rainfall_mm":   rainfall,
        "humidity_pct":  to_float(main.get("humidity")),
        "visibility":    to_float(data.get("visibility")),
    }
