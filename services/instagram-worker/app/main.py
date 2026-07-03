from fastapi import FastAPI

from app.routers.auth import router as auth_router
from app.routers.health import router as health_router
from app.routers.jobs import router as jobs_router
from app.routers.session import router as session_router

app = FastAPI(title="Instagram Worker", version="0.1.0")

app.include_router(auth_router)
app.include_router(health_router)
app.include_router(jobs_router)
app.include_router(session_router)
