"""Main FastAPI entrypoint for Industrial Adaptive Authentication & AI Security Intelligence Platform."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, analytics, auth, employee, security_ml
from app.core.config import settings
from app.database.seed import seed_database
from app.database.session import Base, SessionLocal, engine
from app.models import models as _models  # noqa: F401
from app.websocket.manager import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Enterprise adaptive authentication, computer vision, behavioural biometrics, risk engine, and SOC intelligence.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(security_ml.router)
app.include_router(employee.router)
app.include_router(analytics.router)


@app.get("/")
def root():
    return {
        "name": settings.APP_NAME,
        "status": "online",
        "docs": "/docs",
        "location_provider": settings.LOCATION_PROVIDER,
        "ultralytics_configured": bool(settings.ULTRALYTICS_API_KEY),
        "fortiguard_configured": bool(settings.FORTIGUARD_API_KEY),
    }


@app.get("/api/health")
def health():
    return {"status": "healthy", "database": "connected"}


@app.websocket("/ws/admin/alerts")
async def ws_admin_alerts(websocket: WebSocket):
    await ws_manager.connect_admin(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_admin(websocket)


@app.websocket("/ws/monitor/{session_id}")
async def ws_monitor_session(websocket: WebSocket, session_id: str):
    await ws_manager.connect_session(session_id, websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            await ws_manager.send_session_event(session_id, {"type": "HEARTBEAT_ACK", "echo": msg[:60]})
    except WebSocketDisconnect:
        ws_manager.disconnect_session(session_id, websocket)
