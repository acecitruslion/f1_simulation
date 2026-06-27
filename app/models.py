from pydantic import BaseModel, Field
from typing import List, Dict, Any

class TireStint(BaseModel):
    tire: str = Field(..., description="Tire compound: Soft, Medium, or Hard")
    laps: int = Field(..., description="Number of laps to run on this compound", gt=0)

class Strategy(BaseModel):
    name: str = Field(..., description="Name of the strategy (e.g., 'One-Stop')")
    stints: List[TireStint] = Field(..., description="Sequence of stints for this strategy")

class SimulationRequest(BaseModel):
    driver: str = Field(..., description="3-letter driver code (e.g., 'VER')")
    track_event: str = Field(..., description="Circuit name and year (e.g., 'Monza 2023')")
    track_temperature_celsius: float = Field(..., description="Track surface temperature")
    safety_car_probability_percent: float = Field(..., description="Circuit safety car probability", ge=0, le=100)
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