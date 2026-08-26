"""
Global application state. For the MVP/demo, live simulation state (graph,
facilities, ambulances, queue, log) lives in memory for algorithmic speed,
exactly as called out in the brief ("cached/static graph data where useful",
"avoid rebuilding entire graph unnecessarily"). A lightweight SQLite layer
persists the seed data + completed-request history so the architecture is a
straightforward swap to Postgres/PostGIS later (see db.py).
"""

import copy
from typing import List

from app.algorithms.simulation import SimulationEngine
from app.data.seed import build_demo_graph
from app.services.db import init_db, persist_completed_request


class ConnectionManager:
    def __init__(self):
        self.active: List = []

    async def connect(self, ws):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, message: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for d in dead:
            self.disconnect(d)


manager = ConnectionManager()


def _fresh_engine() -> SimulationEngine:
    g, facilities, ambulances = build_demo_graph()
    return SimulationEngine(g, facilities, ambulances, broadcast=manager.broadcast)


init_db()
engine: SimulationEngine = _fresh_engine()


def reset_engine():
    global engine
    engine = _fresh_engine()
    return engine
