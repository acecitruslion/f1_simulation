import os
import logging

import fastf1
import pandas as pd

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Cache Configuration
# ---------------------------------------------------------------------------
_CACHE_DIR = os.getenv("FASTF1_CACHE_PATH", "./cache")
os.makedirs(_CACHE_DIR, exist_ok=True)
fastf1.Cache.enable_cache(_CACHE_DIR)

# ---------------------------------------------------------------------------
# Fallback constants (used when the FastF1 API is unavailable or returns NaN)
# ---------------------------------------------------------------------------
_DEFAULT_BASE_PACE: float = 80.0   # ~1 min 20 s — generic mid-field baseline
_DEFAULT_TRACK_TEMP: float = 35.0  # degrees Celsius


def fetch_telemetry(year: int, event: str, session: str, driver: str) -> dict:
    """
    Fetch real-world telemetry from the FastF1 API for a given race weekend.

    Loads the session *without* raw telemetry data (telemetry=False) to keep
    the download fast. Extracts:
      - Mean track surface temperature across all laps.
      - The specified driver's fastest lap time (in seconds) as the base pace.

    Returns dict with keys: base_pace (float), track_temp (float).
    """
    try:
        logger.info(
            "FastF1: loading %s %d — session=%s, driver=%s",
            event, year, session, driver,
        )

        ff1_session = fastf1.get_session(year, event, session)
        ff1_session.load(telemetry=False)

        laps: pd.DataFrame = ff1_session.laps

        # 1. Mean Track Temperature
        if "TrackTemp" in laps.columns and laps["TrackTemp"].notna().any():
            track_temp = float(laps["TrackTemp"].mean())
        else:
            logger.warning("FastF1: TrackTemp data unavailable — using default %.1f°C", _DEFAULT_TRACK_TEMP)
            track_temp = _DEFAULT_TRACK_TEMP

        # 2. Driver's Fastest Lap Time (base pace)
        driver_laps = laps.pick_drivers(driver)

        if driver_laps.empty:
            raise ValueError(f"No laps found for driver '{driver}' in this session.")

        fastest_lap = driver_laps.pick_fastest()
        lap_time = fastest_lap["LapTime"]

        if lap_time is None or pd.isnull(lap_time):
            raise ValueError(f"Fastest lap time for driver '{driver}' is not set (NaT).")

        base_pace = float(lap_time.total_seconds())

        logger.info(
            "FastF1: telemetry fetched — base_pace=%.3fs, track_temp=%.1f°C",
            base_pace, track_temp,
        )
        return {"base_pace": base_pace, "track_temp": track_temp}

    except Exception as exc:
        logger.warning(
            "FastF1: failed to fetch telemetry (%s). Falling back to defaults — "
            "base_pace=%.1fs, track_temp=%.1f°C",
            exc, _DEFAULT_BASE_PACE, _DEFAULT_TRACK_TEMP,
        )
        return {"base_pace": _DEFAULT_BASE_PACE, "track_temp": _DEFAULT_TRACK_TEMP}
