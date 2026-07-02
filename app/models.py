from pydantic import BaseModel, Field
from typing import List, Dict

class TireStint(BaseModel):
    tire: str = Field(..., description="Tire compound: Soft, Medium, or Hard")
    laps: int = Field(..., description="Number of laps to run on this compound", gt=0)

class Strategy(BaseModel):
    name: str = Field(..., description="Name of the strategy (e.g., 'One-Stop')")
    stints: List[TireStint] = Field(..., description="Sequence of stints for this strategy")

class SimulationRequest(BaseModel):
    driver: str = Field(..., description="3-letter driver code (e.g., 'VER')")
    year: int = Field(..., description="F1 season year (e.g., 2024)")
    track_event: str = Field(..., description="Official FastF1 event name (e.g., 'Italian Grand Prix')")
    session: str = Field(..., description="Session code: 'R' (Race), 'Q' (Qualifying), 'FP1', 'FP2', 'FP3'")
    strategies_to_test: List[Strategy] = Field(..., description="List of pit stop strategies to evaluate")
    simulations: int = Field(default=10000, description="Number of Monte Carlo iterations", ge=100)

class SimulationSubmitResponse(BaseModel):
    task_id: str
    status: str
    message: str

class StrategyResult(BaseModel):
    average_time: float
    best_case: float
    worst_case: float
    std_dev: float
    win_probability: float
    risk_factor: float

class SimulationResultResponse(BaseModel):
    task_id: str
    status: str
    winning_strategy: str | None = None
    results: Dict[str, StrategyResult] = {}
    base_pace: float | None = None
    track_temp: float | None = None
    sc_probability: float | None = None