from fastapi import APIRouter
from celery.result import AsyncResult
from app.models import SimulationResultResponse
from app.tasks.celery_tasks import celery_app

router = APIRouter()

@router.get("/results/{task_id}", response_model=SimulationResultResponse)
async def get_results(task_id: str):
    # Check the status of the task in Redis
    task_result = AsyncResult(task_id, app=celery_app)
    
    if not task_result.ready():
        return SimulationResultResponse(
            task_id=task_id,
            status=task_result.status,
        )
        
    # If the task is finished, format the winning strategy logic
    task_data = task_result.result
    
    # Handle backward compatibility if task_data is the old flat results dict
    if isinstance(task_data, dict) and "results" in task_data:
        results = task_data["results"]
        telemetry = task_data.get("telemetry", {})
    else:
        results = task_data
        telemetry = {}
    
    # Simple logic to find the winning strategy (lowest average time)
    winning_strategy = min(results, key=lambda k: results[k]['average_time']) if results else None
    
    return SimulationResultResponse(
        task_id=task_id,
        status="completed",
        winning_strategy=winning_strategy,
        results=results,
        base_pace=telemetry.get("base_pace"),
        track_temp=telemetry.get("track_temp"),
        sc_probability=telemetry.get("sc_probability")
    )