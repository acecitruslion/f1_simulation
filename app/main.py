from fastapi import FastAPI
from app.routes import simulate, results

app = FastAPI(
    title="ApexStrat Engine",
    description="Probabilistic Formula 1 Pit Stop Strategy & Race Simulation Backend",
    version="1.0"
)

# Include our API routers
app.include_router(simulate.router, prefix="/api/v1", tags=["Simulation"])
app.include_router(results.router, prefix="/api/v1", tags=["Results"])

@app.get("/")
async def root():
    return {"message": "ApexStrat Engine is running. Visit /docs for the API interface."}