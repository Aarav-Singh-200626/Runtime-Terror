from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class NewRequestIn(BaseModel):
    village_node: str
    specialty_required: Optional[str] = None
    urgency: str = Field(pattern="^(CRITICAL|HIGH|MEDIUM|LOW)$", default="CRITICAL")
    medicine_required: Optional[str] = None
    sla_minutes: Optional[int] = None
    profile: Optional[str] = "fastest"


class AIEmergencyRequestIn(BaseModel):
    message: Optional[str] = None
    transcript: Optional[str] = None
    history: Optional[List[Dict[str, Any]]] = []
    session_id: Optional[str] = None
    village_node: Optional[str] = None
    urgency: Optional[str] = None
    specialty_required: Optional[str] = None
    medicine_required: Optional[str] = None
    profile: Optional[str] = "fastest"


class RouteQueryIn(BaseModel):
    start: str
    goal: str
    algorithm: Optional[str] = "astar"
    profile: Optional[str] = "fastest"


class RoadActionIn(BaseModel):
    road_id: str


class CongestionUpdateIn(BaseModel):
    congestion: float = 1.0


class TickIn(BaseModel):
    minutes: float = 1.0
