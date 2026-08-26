import time
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router

app = FastAPI(title="Rural Healthcare Routing & Dispatch Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Execution-Time-Ms"],
)


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = (time.perf_counter() - start_time) * 1000.0
    response.headers["X-Execution-Time-Ms"] = f"{process_time:.2f}"
    return response


# Include routes both at root and with /api prefix for maximum proxy compatibility
app.include_router(router)
app.include_router(router, prefix="/api")


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "rural-healthcare-routing-engine",
        "features": [
            "A* / Dijkstra Routing",
            "Anti-Starvation Priority Queue",
            "Hard Constraint Hospital Filtering",
            "Multi-Criteria Profiles (Fastest/Safest/Shortest)",
            "Local AI Emergency Voice Agent",
            "Dynamic Re-routing on Road Closure",
            "ER Pre-Alert Transmissions",
        ],
    }
