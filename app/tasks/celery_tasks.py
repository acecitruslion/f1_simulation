from celery import Celery
from app.services.simulation import run_monte_carlo_simulation
from app.models import SimulationRequest

# Initialize Celery and point it to the Redis container we spun up earlier
celery_app = Celery(
    "apexstrat_worker",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/0"
)

# This decorator tells Celery that this function can be sent to the background queue
@celery_app.task(bind=True)
def run_simulation_task(self, request_data: dict):
    # 1. Celery receives raw JSON dictionary, so we parse it back into our Pydantic model
    request = SimulationRequest(**request_data)
    
    # 2. Run the heavy NumPy math engine
    results_data = run_monte_carlo_simulation(request)
    
    # 3. Convert the results back to dictionaries so Celery can save them in Redis
    return {name: result.model_dump() for name, result in results_data.items()}