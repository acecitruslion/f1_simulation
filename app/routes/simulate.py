from fastapi import APIRouter, status
from app.models import SimulationRequest, SimulationSubmitResponse
from app.tasks.celery_tasks import run_simulation_task

router = APIRouter()

@router.post("/simulate", response_model=SimulationSubmitResponse, status_code=status.HTTP_202_ACCEPTED)
async def trigger_simulation(request: SimulationRequest):
    """
    Accepts the request and dispatches it to the Redis queue for the Celery worker.
    """
    # .delay() is the magic Celery function. It sends the job to Redis immediately 
    # instead of running it on the main server thread.
    task = run_simulation_task.delay(request.model_dump())
    
    return SimulationSubmitResponse(
        task_id=task.id,
        status="queued",
        message="Simulation queued. Poll /api/v1/results/{task_id} for results."
    )