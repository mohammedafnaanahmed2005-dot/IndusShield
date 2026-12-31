"""WebSocket connection manager for real-time admin alerts & employee session monitoring."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.admin_connections: List[WebSocket] = []
        self.session_connections: Dict[str, List[WebSocket]] = {}

    async def connect_admin(self, ws: WebSocket) -> None:
        await ws.accept()
        self.admin_connections.append(ws)

    def disconnect_admin(self, ws: WebSocket) -> None:
        if ws in self.admin_connections:
            self.admin_connections.remove(ws)

    async def connect_session(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.session_connections.setdefault(session_id, []).append(ws)

    def disconnect_session(self, session_id: str, ws: WebSocket) -> None:
        conns = self.session_connections.get(session_id, [])
        if ws in conns:
            conns.remove(ws)
        if not conns and session_id in self.session_connections:
            del self.session_connections[session_id]

    async def broadcast_admin_alert(self, payload: Dict[str, Any]) -> None:
        stale: List[WebSocket] = []
        for ws in list(self.admin_connections):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect_admin(ws)

    async def send_session_event(self, session_id: str, payload: Dict[str, Any]) -> None:
        stale: List[WebSocket] = []
        for ws in list(self.session_connections.get(session_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect_session(session_id, ws)


ws_manager = ConnectionManager()
