import os
import logging

from celery import Celery
from app.services.simulation import run_monte_carlo_simulation
from app.services.telemetry import fetch_telemetry
from app.models import SimulationRequest

logger = logging.getLogger(__name__)

# Initialize Celery — resolves hostname dynamically for Docker vs native dev
_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "apexstrat_worker",
    broker=_REDIS_URL,
    backend=_REDIS_URL
)

# ---------------------------------------------------------------------------
# Historical Safety Car Probability Lookup Table
# ---------------------------------------------------------------------------
_DEFAULT_SC_PROBABILITY: float = 15.0

_SC_PROBABILITY_TABLE: dict[str, float] = {
    "monaco":      78.0,
    "baku":        72.0,
    "singapore":   65.0,
    "jeddah":      60.0,
    "melbourne":   55.0,
    "brazil":      50.0,
    "spa":         45.0,
    "silverstone": 35.0,
    "monza":       30.0,
    "suzuka":      25.0,
    "zandvoort":   20.0,
    "bahrain":     18.0,
    "abu dhabi":   15.0,
}


def _resolve_sc_probability(event_name: str) -> float:
    """Fuzzy-match the event name against the lookup table."""
    event_lower = event_name.lower()
    for key, probability in _SC_PROBABILITY_TABLE.items():
        if key in event_lower:
            logger.info("SC lookup: matched '%s' → '%s' (%.1f%%)", event_name, key, probability)
            return probability
    logger.info("SC lookup: no match for '%s' — using default %.1f%%", event_name, _DEFAULT_SC_PROBABILITY)
    return _DEFAULT_SC_PROBABILITY


@celery_app.task(bind=True)
def run_simulation_task(self, request_data: dict):
    request = SimulationRequest(**request_data)

    # 1. Fetch real-world telemetry from FastF1 (synchronous — no asyncio needed)
    logger.info(
        "Fetching FastF1 telemetry for %d %s [%s] driver=%s",
        request.year, request.track_event, request.session, request.driver,
    )
    telemetry = fetch_telemetry(
        year=request.year,
        event=request.track_event,
        session=request.session,
        driver=request.driver,
    )

    base_pace = telemetry["base_pace"]
    track_temp = telemetry["track_temp"]

    # 2. Resolve historical safety car probability for this circuit
    sc_probability = _resolve_sc_probability(request.track_event)

    logger.info(
        "Injecting into engine — base_pace=%.3fs, track_temp=%.1f°C, sc_probability=%.1f%%",
        base_pace, track_temp, sc_probability,
    )

    # 3. Run the NumPy Monte Carlo engine with injected real-world parameters
    results_data = run_monte_carlo_simulation(
        request,
        base_pace=base_pace,
        track_temp=track_temp,
        sc_probability=sc_probability,
    )

    # 4. Return results alongside telemetry metadata
    return {
        "results": {name: result.model_dump() for name, result in results_data.items()},
        "telemetry": {
            "base_pace": base_pace,
            "track_temp": track_temp,
            "sc_probability": sc_probability
        }
    }