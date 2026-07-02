# ApexStrat Engine — Complete Project Documentation

## Table of Contents
1. [Project Overview](#1-project-overview)
2. [System Architecture](#2-system-architecture)
3. [Tech Stack & Purpose](#3-tech-stack--purpose)
4. [Project Structure](#4-project-structure)
5. [Code Walkthrough](#5-code-walkthrough)
6. [Input Parameters](#6-input-parameters)
7. [Output Parameters](#7-output-parameters)
8. [Key Libraries & APIs](#8-key-libraries--apis)
9. [Things to Know](#9-things-to-know)
10. [Interview Questions & Answers](#10-interview-questions--answers)

---

## 1. Project Overview

**ApexStrat Engine** is a distributed, real-time Formula 1 pit stop strategy simulator. Given a driver, race event, and a set of candidate pit stop strategies, it:

1. **Fetches real telemetry** (driver's fastest lap time, track surface temperature) from the official F1 timing database via the FastF1 API.
2. **Resolves historical safety car probability** for the circuit from a built-in lookup table.
3. **Runs a Monte Carlo simulation** (5,000–50,000 parallel race iterations) using vectorized NumPy to model fuel burn, tire degradation, random driver variance, pit stop losses, and probabilistic safety car deployments.
4. **Returns statistical comparisons** (average time, best/worst case, win probability, risk factor) across all tested strategies.
5. **Visualizes results** on a dark-themed F1 dashboard with Chart.js doughnut charts and a detailed statistics table.

> [!IMPORTANT]
> The core innovation is that **no parameters are hardcoded or guessed by the user**. The system autonomously fetches real-world data and injects it into the mathematical engine.

---

## 2. System Architecture

```mermaid
graph LR
    subgraph Frontend
        A["Browser (HTML/CSS/JS)"]
    end

    subgraph Backend
        B["FastAPI Web Server"]
        C["Redis (Broker + Backend)"]
        D["Celery Worker"]
    end

    subgraph External
        E["FastF1 API (F1 Timing Data)"]
        F["Docker Volume (fastf1_cache)"]
    end

    A -->|"POST /api/v1/simulate"| B
    B -->|".delay() → push job"| C
    C -->|"pick up job"| D
    D -->|"fetch telemetry"| E
    E -->|"cache to disk"| F
    D -->|"run NumPy Monte Carlo"| D
    D -->|"save results"| C
    A -->|"GET /api/v1/results/{id}"| B
    B -->|"read results"| C
```

### Data Flow (Step by Step)

```
1. User fills in race config on the dashboard → clicks "Run Simulation"
2. Browser sends POST /api/v1/simulate with JSON payload
3. FastAPI validates the payload via Pydantic → pushes a Celery task to Redis
4. FastAPI immediately returns { task_id, status: "queued" } (HTTP 202)
5. Browser starts polling GET /api/v1/results/{task_id} every 2 seconds
6. Celery worker picks up the task from Redis:
   a. Calls fetch_telemetry() → downloads session data from FastF1 API
   b. Extracts driver's fastest lap time (base_pace) and mean TrackTemp
   c. Resolves safety car probability from the historical lookup table
   d. Runs run_monte_carlo_simulation() with injected real-world values
   e. Saves results dict back to Redis
7. Browser poll detects status: "completed" → renders charts and table
```

---

## 3. Tech Stack & Purpose

| Technology | Layer | Purpose |
|---|---|---|
| **FastAPI** | Backend Web Framework | High-performance async Python web framework with automatic Swagger UI generation and Pydantic validation |
| **Celery** | Task Queue | Offloads heavy simulation work to background workers so the web server stays responsive |
| **Redis** | Message Broker + Result Store | Acts as both the job queue (broker) for Celery and the key-value store where simulation results are saved |
| **NumPy** | Computation Engine | Vectorized array operations to run 5,000+ race simulations in parallel without Python loops |
| **FastF1** | Telemetry Data Source | Official Python library to access F1 timing data, lap times, weather, and session metadata |
| **Pandas** | Data Manipulation | Used internally by FastF1 to structure lap data as DataFrames for filtering and aggregation |
| **Docker & Docker Compose** | Containerization | Packages the entire stack (Redis, Web, Celery) into reproducible containers with shared volumes |
| **Pydantic** | Data Validation | Validates all API request/response payloads with type checking and auto-generated JSON schemas |
| **Chart.js** | Frontend Visualization | Renders interactive doughnut charts for strategy win probability comparisons |
| **Vanilla HTML/CSS/JS** | Frontend UI | Zero-dependency dashboard with no build tools required |

---

## 4. Project Structure

```
f1_simulation/
├── Dockerfile                      # Python 3.11-slim image, pip install, COPY project
├── docker-compose.yml              # Redis + Web + Celery services, shared cache volume
├── requirements.txt                # All Python dependencies
│
└── app/
    ├── __init__.py                 # Makes app/ a Python package
    ├── main.py                     # FastAPI app initialization, static file mounting
    ├── models.py                   # Pydantic request/response schemas
    │
    ├── routes/
    │   ├── __init__.py
    │   ├── simulate.py             # POST /api/v1/simulate endpoint
    │   └── results.py              # GET /api/v1/results/{task_id} endpoint
    │
    ├── services/
    │   ├── __init__.py
    │   ├── simulation.py           # NumPy Monte Carlo engine
    │   └── telemetry.py            # FastF1 data fetching with fallback
    │
    ├── tasks/
    │   ├── __init__.py
    │   └── celery_tasks.py         # Celery worker task + SC lookup table
    │
    └── static/
        ├── index.html              # Dashboard HTML structure
        ├── styles.css              # Dark theme CSS design system
        └── app.js                  # Frontend logic, polling, Chart.js rendering
```

---

## 5. Code Walkthrough

### 5.1 Docker Infrastructure

**`Dockerfile`** — Builds the Python application image:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
```

**`docker-compose.yml`** — Orchestrates three services with a shared cache volume:

```yaml
version: '3.8'

services:
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  web:
    build: .
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    volumes:
      - fastf1_cache:/app/cache
    environment:
      - FASTF1_CACHE_PATH=/app/cache
      - REDIS_URL=redis://redis:6379/0
    ports:
      - "8000:8000"
    depends_on:
      - redis

  celery:
    build: .
    command: celery -A app.tasks.celery_tasks worker --loglevel=info
    volumes:
      - fastf1_cache:/app/cache
    environment:
      - FASTF1_CACHE_PATH=/app/cache
      - REDIS_URL=redis://redis:6379/0
    depends_on:
      - redis

volumes:
  fastf1_cache:
```

> [!NOTE]
> The `fastf1_cache` named volume is shared between `web` and `celery`. This means if the web server pre-warms the cache, the worker benefits from it, and vice versa.

---

### 5.2 Data Models (`app/models.py`)

Pydantic models enforce strict type validation on all API boundaries:

```python
from pydantic import BaseModel, Field
from typing import List, Dict

class TireStint(BaseModel):
    tire: str = Field(..., description="Tire compound: Soft, Medium, or Hard")
    laps: int = Field(..., description="Number of laps on this compound", gt=0)

class Strategy(BaseModel):
    name: str = Field(..., description="Name of the strategy")
    stints: List[TireStint]

class SimulationRequest(BaseModel):
    driver: str          # 3-letter driver code (e.g., "VER")
    year: int            # F1 season year (e.g., 2023)
    track_event: str     # Official FastF1 event name
    session: str         # Session code: "R", "Q", "FP1", etc.
    strategies_to_test: List[Strategy]
    simulations: int = Field(default=10000, ge=100)

class StrategyResult(BaseModel):
    average_time: float
    best_case: float       # 10th percentile
    worst_case: float      # 90th percentile
    std_dev: float
    win_probability: float
    risk_factor: float

class SimulationResultResponse(BaseModel):
    task_id: str
    status: str
    winning_strategy: str | None = None
    results: Dict[str, StrategyResult] = {}
    base_pace: float | None = None      # Injected telemetry
    track_temp: float | None = None     # Injected telemetry
    sc_probability: float | None = None # Injected telemetry
```

---

### 5.3 API Routes

**`app/routes/simulate.py`** — Dispatches the simulation to the Celery queue:

```python
@router.post("/simulate", status_code=status.HTTP_202_ACCEPTED)
async def trigger_simulation(request: SimulationRequest):
    task = run_simulation_task.delay(request.model_dump())
    return SimulationSubmitResponse(
        task_id=task.id,
        status="queued",
        message="Simulation queued. Poll /api/v1/results/{task_id}."
    )
```

> [!TIP]
> `.delay()` is a Celery shortcut. It serializes the arguments to JSON, pushes them into the Redis queue, and returns immediately with a unique `task.id`.

**`app/routes/results.py`** — Polls the Celery result backend:

```python
@router.get("/results/{task_id}")
async def get_results(task_id: str):
    task_result = AsyncResult(task_id, app=celery_app)

    if not task_result.ready():
        return SimulationResultResponse(
            task_id=task_id, status=task_result.status
        )

    task_data = task_result.result

    # Parse structured response (results + telemetry metadata)
    if isinstance(task_data, dict) and "results" in task_data:
        results = task_data["results"]
        telemetry = task_data.get("telemetry", {})
    else:
        results = task_data
        telemetry = {}

    winning_strategy = min(
        results, key=lambda k: results[k]['average_time']
    ) if results else None

    return SimulationResultResponse(
        task_id=task_id,
        status="completed",
        winning_strategy=winning_strategy,
        results=results,
        base_pace=telemetry.get("base_pace"),
        track_temp=telemetry.get("track_temp"),
        sc_probability=telemetry.get("sc_probability")
    )
```

---

### 5.4 Telemetry Service (`app/services/telemetry.py`)

Fetches real F1 data and falls back to defaults on failure:

```python
import fastf1, pandas as pd

_CACHE_DIR = os.getenv("FASTF1_CACHE_PATH", "./cache")
fastf1.Cache.enable_cache(_CACHE_DIR)

_DEFAULT_BASE_PACE = 80.0   # seconds
_DEFAULT_TRACK_TEMP = 35.0  # °C

def fetch_telemetry(year, event, session, driver) -> dict:
    try:
        ff1_session = fastf1.get_session(year, event, session)
        ff1_session.load(telemetry=False)  # Skip raw GPS/throttle data
        laps = ff1_session.laps

        # 1. Mean track temperature across all laps
        track_temp = float(laps["TrackTemp"].mean())

        # 2. Driver's fastest lap time as base pace
        driver_laps = laps.pick_drivers(driver)
        fastest_lap = driver_laps.pick_fastest()
        base_pace = float(fastest_lap["LapTime"].total_seconds())

        return {"base_pace": base_pace, "track_temp": track_temp}

    except Exception:
        return {"base_pace": _DEFAULT_BASE_PACE,
                "track_temp": _DEFAULT_TRACK_TEMP}
```

> [!IMPORTANT]
> `telemetry=False` is critical. Loading full telemetry (GPS coordinates, throttle %, brake pressure for every meter of every lap) would take 60+ seconds. Loading just lap summaries takes ~5 seconds.

---

### 5.5 Celery Worker Task (`app/tasks/celery_tasks.py`)

Orchestrates telemetry fetch → SC lookup → Monte Carlo execution:

```python
_SC_PROBABILITY_TABLE = {
    "monaco": 78.0, "baku": 72.0, "singapore": 65.0,
    "jeddah": 60.0, "melbourne": 55.0, "brazil": 50.0,
    "spa": 45.0, "silverstone": 35.0, "monza": 30.0,
    "suzuka": 25.0, "zandvoort": 20.0, "bahrain": 18.0,
    "abu dhabi": 15.0,
}

def _resolve_sc_probability(event_name: str) -> float:
    event_lower = event_name.lower()
    for key, prob in _SC_PROBABILITY_TABLE.items():
        if key in event_lower:
            return prob
    return 15.0  # Default

@celery_app.task(bind=True)
def run_simulation_task(self, request_data: dict):
    request = SimulationRequest(**request_data)

    telemetry = fetch_telemetry(
        year=request.year, event=request.track_event,
        session=request.session, driver=request.driver
    )

    base_pace = telemetry["base_pace"]
    track_temp = telemetry["track_temp"]
    sc_probability = _resolve_sc_probability(request.track_event)

    results_data = run_monte_carlo_simulation(
        request,
        base_pace=base_pace,
        track_temp=track_temp,
        sc_probability=sc_probability,
    )

    return {
        "results": {name: r.model_dump() for name, r in results_data.items()},
        "telemetry": {
            "base_pace": base_pace,
            "track_temp": track_temp,
            "sc_probability": sc_probability
        }
    }
```

---

### 5.6 Monte Carlo Simulation Engine (`app/services/simulation.py`)

This is the mathematical core. The key formula for each lap:

$$\text{LapTime}_i = \text{BasePace} - \text{FuelBurnEffect} + (\text{TireAge} \times \text{DegRate} \times \text{TempMult}) + \mathcal{N}(0, 0.4)$$

Where:
- $\text{FuelBurnEffect} = (110 - \text{FuelLoad}) \times 0.054$ — cars get faster as they burn fuel
- $\text{DegRate} \in \{0.15_{\text{Soft}},\ 0.09_{\text{Medium}},\ 0.05_{\text{Hard}}\}$
- $\text{TempMult} = 1.0 + \max(0,\ \text{TrackTemp} - 25) \times 0.01$
- $\mathcal{N}(0, 0.4)$ — random driver variance (normal distribution)

**Safety Car Logic** (per lap, per simulation):

$$P(\text{SC triggered on lap } l) = \frac{\text{sc\_probability}}{55}$$

If triggered: $\text{LapTime} \mathrel{+}= 15.0\text{s}$ and $\text{TireAge} \mathrel{-}= 3$ (tires cool under SC).

**Pit Stop Penalty**:

$$\text{PitLoss} = 23.0 + \text{Uniform}(0, 3.0) \text{ seconds}$$

```python
def run_monte_carlo_simulation(
    request, base_pace=80.0, track_temp=35.0, sc_probability=15.0
):
    num_sims = request.simulations
    total_laps = 55
    temp_mult = 1.0 + (max(0, track_temp - 25.0) * 0.01)

    for strategy in request.strategies_to_test:
        total_race_times = np.zeros(num_sims)
        fuel_load = 110.0
        tire_age = np.zeros(num_sims)

        for lap in range(1, total_laps + 1):
            # Base pace + fuel effect
            fuel_burn_effect = (110.0 - fuel_load) * 0.054
            lap_times = np.full(num_sims, base_pace) - fuel_burn_effect

            # Tire degradation
            deg_rates = {"SOFT": 0.15, "MEDIUM": 0.09, "HARD": 0.05}
            base_deg = deg_rates.get(current_tire, 0.08)
            lap_times += (tire_age * base_deg * temp_mult)

            # Random chaos
            lap_times += np.random.normal(0.0, 0.4, num_sims)

            # Safety car check
            sc_triggered = np.random.uniform(0, 100, num_sims) < (
                sc_probability / total_laps
            )
            lap_times = np.where(sc_triggered, lap_times + 15.0, lap_times)

            total_race_times += lap_times
            fuel_load -= 1.1
            tire_age += 1

            # Pit stop check at stint boundary
            if pit_stop_due:
                total_race_times += 23.0 + np.random.uniform(0, 3.0, num_sims)
                tire_age = np.zeros(num_sims)

        results[strategy.name] = StrategyResult(
            average_time = np.mean(total_race_times),
            best_case    = np.percentile(total_race_times, 10),
            worst_case   = np.percentile(total_race_times, 90),
            std_dev      = np.std(total_race_times),
            risk_factor  = np.std(total_race_times) / np.mean(total_race_times)
        )
```

> [!NOTE]
> All 5,000 simulations run **simultaneously** via NumPy array operations. There is no Python `for` loop over individual simulations — only a loop over the 55 laps. This is what makes it fast.

---

## 6. Input Parameters

| Parameter | Type | Example | Description |
|---|---|---|---|
| `driver` | `str` | `"VER"` | Official 3-letter FIA driver abbreviation |
| `year` | `int` | `2023` | F1 season year (2018–2026 for best FastF1 coverage) |
| `track_event` | `str` | `"Italian Grand Prix"` | Official event name as recognized by FastF1 |
| `session` | `str` | `"R"` | Session code: `R` (Race), `Q` (Qualifying), `FP1`/`FP2`/`FP3` |
| `simulations` | `int` | `5000` | Number of Monte Carlo iterations (min: 100, max: 50,000) |
| `strategies_to_test` | `List[Strategy]` | See below | Array of named strategies, each containing an array of tire stints |
| `strategies_to_test[].stints[].tire` | `str` | `"Medium"` | Tire compound: `Soft`, `Medium`, or `Hard` |
| `strategies_to_test[].stints[].laps` | `int` | `28` | Number of laps to run on this compound before pitting |

---

## 7. Output Parameters

### Telemetry Metadata (Resolved Automatically)

| Parameter | Unit | Example | Source | Meaning |
|---|---|---|---|---|
| `base_pace` | seconds | `83.52` | FastF1 API | Driver's real fastest lap time in that session |
| `track_temp` | °C | `44.7` | FastF1 API | Mean track surface temperature across all laps |
| `sc_probability` | % | `30.0` | Lookup Table | Historical safety car deployment probability for this circuit |

### Simulation Results (Per Strategy)

| Parameter | Unit | Example | Meaning |
|---|---|---|---|
| `average_time` | seconds | `4683.25` | Mean total race duration across all N simulations |
| `best_case` | seconds | `4677.92` | 10th percentile — the "perfect race" scenario |
| `worst_case` | seconds | `4692.24` | 90th percentile — the "everything goes wrong" scenario |
| `std_dev` | seconds | `5.77` | Standard deviation — measures consistency/volatility |
| `win_probability` | % | `75.0` | Percentage of simulations where this strategy was fastest |
| `risk_factor` | ratio | `0.00123` | $\frac{\text{std\_dev}}{\text{avg\_time}}$ — lower is safer |

---

## 8. Key Libraries & APIs

### FastF1
- **What**: Official open-source Python library for accessing Formula 1 timing and telemetry data.
- **Data Source**: Pulls from the F1 Live Timing API (the same feed used by TV broadcasters).
- **Key Methods Used**:
  - `fastf1.get_session(year, event, session)` — loads a specific race weekend session.
  - `session.load(telemetry=False)` — downloads lap summaries without raw telemetry channels.
  - `laps.pick_drivers("VER")` — filters laps to a specific driver.
  - `driver_laps.pick_fastest()` — returns the single fastest lap.
- **Caching**: FastF1 has a built-in HTTP cache. We enable it via `fastf1.Cache.enable_cache(path)` and persist it in a Docker named volume.

### NumPy
- **What**: The fundamental package for numerical computing in Python.
- **Why Not Plain Python**: A Python `for` loop over 5,000 simulations × 55 laps = 275,000 iterations. NumPy does this as a single vectorized array operation in C, making it ~100× faster.
- **Key Functions Used**:
  - `np.zeros(n)` — initialize arrays.
  - `np.full(n, value)` — create arrays filled with a constant.
  - `np.random.normal(mean, std, n)` — generate random driver variance.
  - `np.random.uniform(low, high, n)` — generate random pit stop traffic and SC dice rolls.
  - `np.where(condition, x, y)` — vectorized if/else (used for safety car logic).
  - `np.mean()`, `np.std()`, `np.percentile()` — statistical aggregation.

### Celery + Redis
- **Celery**: A distributed task queue. Workers run in separate processes/containers and pick up jobs from a broker.
- **Redis**: An in-memory key-value store used as both the message broker (job queue) and the result backend (where completed results are stored).
- **Key Concept**: The `@celery_app.task` decorator turns a regular Python function into a distributable task. Calling `.delay(args)` pushes it to Redis instead of running it locally.

### Pydantic
- **What**: Data validation library using Python type hints.
- **Why**: Every API request is automatically validated. If a user sends `year: "not_a_number"`, Pydantic rejects it with a clear 422 error before any code runs.
- **Key Feature**: `model_dump()` converts Pydantic objects to plain dictionaries for JSON serialization.

### Chart.js
- **What**: A JavaScript charting library loaded via CDN (`<script>` tag).
- **Chart Types Used**: Doughnut chart for win probability visualization.
- **Key Feature**: `chart.destroy()` is called before creating a new chart to prevent memory leaks when re-running simulations.

---

## 9. Things to Know

### Why Async Task Queue (Celery) Instead of Running Directly?
A single Monte Carlo simulation with 5,000 iterations takes 5–15 seconds. If this ran on the FastAPI web server thread:
- The HTTP connection would block for 15 seconds.
- Other users couldn't access the API.
- Nginx/load balancers would time out (default 30s).

By offloading to Celery, FastAPI returns instantly with a `task_id`, and the frontend polls for results.

### Why Docker Named Volume for Cache?
FastF1 downloads ~5–10 MB of data per session from the F1 servers. Without caching, every simulation request would re-download this data. The Docker named volume (`fastf1_cache`) persists across container restarts, making repeat requests instant.

### Why `telemetry=False`?
FastF1 can load two levels of data:
- **Lap summaries** (`telemetry=False`): ~5 seconds, ~2 MB. Contains lap times, tire compounds, track temperatures.
- **Full telemetry** (`telemetry=True`): ~60 seconds, ~50 MB. Contains GPS coordinates, throttle %, brake pressure, gear, speed at every meter of every lap.

We only need lap times and temperatures, so we skip the heavy download.

### Why Fuzzy-Match for Safety Car Lookup?
FastF1 event names vary slightly across seasons (e.g., "Italian Grand Prix" vs "Formula 1 Gran Premio d'Italia"). The fuzzy substring match (`"monza" in event_name.lower()`) handles this without needing an exact string match table.

### Why `np.where()` Instead of Python `if/else`?
`np.where(condition, x, y)` operates on entire arrays simultaneously. A Python `if/else` would require looping over each of the 5,000 simulations individually, which is ~100× slower.

---

## 10. Interview Questions & Answers

### Architecture & System Design

**Q1: Why did you choose FastAPI over Flask or Django?**
> FastAPI provides automatic request validation via Pydantic, auto-generated Swagger documentation at `/docs`, native async support, and is significantly faster than Flask for I/O-bound workloads. Django would be overkill since we don't need an ORM, admin panel, or template engine.

**Q2: Explain the role of Redis in your architecture.**
> Redis serves a dual purpose: (1) as the **message broker** for Celery — it holds the job queue that workers consume from, and (2) as the **result backend** — completed simulation results are stored as key-value pairs keyed by `task_id`, which the frontend polls.

**Q3: What happens if the Celery worker crashes mid-simulation?**
> Celery has built-in retry and acknowledgment mechanisms. If a worker crashes before acknowledging a task, Redis keeps the message in the queue, and another worker (or the same worker after restart) will pick it up. We can also configure `@celery_app.task(acks_late=True)` to ensure tasks are only acknowledged after completion.

**Q4: How would you scale this system for 1,000 concurrent users?**
> Three approaches: (1) Scale Celery workers horizontally — spin up more worker containers via `docker-compose up --scale celery=10`. (2) Put a load balancer (Nginx) in front of multiple FastAPI instances. (3) Use Redis Cluster for the broker if a single Redis instance becomes a bottleneck.

**Q5: Why Vanilla HTML/JS instead of React?**
> The frontend is a single-page dashboard with no complex state management, routing, or component reuse patterns. Vanilla JS eliminates the need for Node.js, npm, webpack, and a build pipeline, keeping the project lightweight and easy to deploy. It also makes the code easier to explain since there's no framework abstraction layer.

---

### Monte Carlo & Mathematics

**Q6: What is a Monte Carlo simulation?**
> It's a computational technique that uses repeated random sampling to estimate the probability distribution of an outcome. Instead of calculating an exact answer, we simulate the race 5,000 times with random variables (driver mistakes, traffic, safety cars) and analyze the statistical distribution of results.

**Q7: Why 5,000 iterations? Why not 100 or 1,000,000?**
> At 100 iterations, the statistical estimates are noisy and unreliable. At 5,000, the Central Limit Theorem ensures our mean estimates are stable (standard error ≈ $\frac{\sigma}{\sqrt{n}}$). At 1,000,000, the computation takes too long for a real-time web application with diminishing returns on accuracy.

**Q8: Explain the tire degradation model.**
> Each tire compound has a base degradation rate (Soft: 0.15s/lap, Medium: 0.09s/lap, Hard: 0.05s/lap). The penalty per lap is: $\text{TireAge} \times \text{DegRate} \times \text{TempMultiplier}$. This means a 20-lap-old Soft tire at 40°C track temperature adds: $20 \times 0.15 \times 1.15 = 3.45\text{s}$ per lap compared to a fresh tire.

**Q9: What does the risk_factor metric represent?**
> It's the **Coefficient of Variation**: $\frac{\sigma}{\mu}$. It normalizes volatility relative to the expected outcome. Two strategies might have similar average times, but the one with a higher risk factor is more "swingy" — it could produce a brilliant result or a disaster.

**Q10: How does the safety car model work?**
> On every lap of every simulation, we roll a random number between 0 and 100. If it's less than $\frac{\text{sc\_probability}}{55}$, a safety car is triggered for that simulation on that lap. When triggered: lap time increases by 15 seconds (slow pace behind the safety car), and tire age decreases by 3 (tires cool down under caution).

---

### Data & Telemetry

**Q11: What data does FastF1 provide?**
> FastF1 accesses the official F1 Live Timing feed. It provides: lap times, sector times, speed trap data, tire compounds used, track and air temperatures, weather conditions, pit stop durations, and optionally full telemetry (GPS, throttle, brake, gear at ~300Hz).

**Q12: What happens if FastF1 is down or returns no data?**
> The `fetch_telemetry()` function wraps the entire FastF1 call in a `try/except`. If any exception occurs (network failure, invalid year, driver not found, NaT lap time), it returns safe fallback defaults: `base_pace=80.0s` and `track_temp=35.0°C`. The simulation still runs — it just uses generic values instead of real ones.

**Q13: Why is the safety car probability hardcoded in a lookup table instead of fetched from FastF1?**
> FastF1 provides historical lap data but doesn't have a direct "safety car probability" metric. Calculating it would require analyzing 10+ years of race data programmatically. The lookup table is a practical approximation derived from historical F1 statistics and can be expanded in future phases.

---

### Docker & DevOps

**Q14: Explain the purpose of the Docker named volume `fastf1_cache`.**
> FastF1 downloads race data from F1 servers (~5–10 MB per session). Without caching, every simulation request would trigger a fresh download (5–20 seconds). The named volume persists this cache across container restarts and is shared between the `web` and `celery` containers so both benefit from cached data.

**Q15: Why does the Celery worker use `redis://redis:6379` instead of `redis://localhost:6379`?**
> Inside Docker Compose, each service runs in its own container with its own network namespace. `localhost` inside the Celery container refers to the Celery container itself, not the Redis container. Docker Compose creates an internal DNS entry where the service name (`redis`) resolves to the Redis container's IP.

**Q16: How would you add CI/CD to this project?**
> Use GitHub Actions with three steps: (1) **Build**: `docker-compose build` to verify the image builds. (2) **Test**: Run unit tests with `pytest` inside the container. (3) **Deploy**: Push images to Docker Hub or AWS ECR, then deploy via `docker-compose pull && docker-compose up -d` on the server.

---

### Frontend & API

**Q17: How does the frontend know when the simulation is complete?**
> It uses **polling**. After submitting the simulation (POST), the frontend receives a `task_id`. It then calls `GET /api/v1/results/{task_id}` every 2 seconds using `setInterval()`. When the response contains `status: "completed"`, it clears the interval and renders the results. An alternative would be WebSockets for real-time push notifications.

**Q18: Why do you destroy the Chart.js instance before creating a new one?**
> Chart.js binds to a `<canvas>` element. If you create a new chart on the same canvas without destroying the old one, both charts exist in memory, causing visual glitches (old chart briefly flashing) and memory leaks. `chart.destroy()` properly cleans up the old instance.

**Q19: How does Pydantic validation protect the API?**
> If a user sends `year: "abc"` or omits a required field, Pydantic automatically returns a 422 Unprocessable Entity response with a detailed error message before any business logic runs. This prevents crashes, SQL injection (if we had a database), and invalid simulation configurations.

**Q20: What would you improve in the next iteration?**
> Three enhancements: (1) **WebSocket-based results** instead of polling to reduce unnecessary HTTP requests. (2) **Non-linear tire degradation curves** — real tires degrade exponentially, not linearly. (3) **Automatic strategy optimization** using a genetic algorithm to find the mathematically optimal pit stop lap and compound sequence, rather than requiring the user to manually specify strategies.
