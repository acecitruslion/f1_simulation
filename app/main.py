from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.routes import simulate, results

app = FastAPI(
    title="ApexStrat Engine",
    description="Probabilistic Formula 1 Pit Stop Strategy & Race Simulation Backend",
    version="1.0"
)

# Include our API routers
app.include_router(simulate.router, prefix="/api/v1", tags=["Simulation"])
app.include_router(results.router, prefix="/api/v1", tags=["Results"])

# Mount static files directory for CSS and JS assets
app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.get("/")
async def root():
    return FileResponse("app/static/index.html")