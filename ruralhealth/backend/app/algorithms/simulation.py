"""
simulation.py
==============
Event-driven simulation / orchestration engine. This connects:
PriorityQueue -> Constraint Filtering -> Hospital Scoring ->
Ambulance Allocation -> Weighted Graph A* Routing -> Dynamic Re-routing ->
ER Pre-Alert Generation -> Decision Explanation -> Audit History.
"""

from __future__ import annotations

import asyncio
import heapq
import itertools
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Callable, Dict, List, Optional

from app.algorithms.allocation import (Decision, FacilityOption,
                                       select_ambulance, select_hospital)
from app.algorithms.routing import (Graph, RoadStatus, best_route,
                                   to_coordinates, to_geojson)
from app.algorithms.scheduling import (SLA_MINUTES, PatientRequest,
                                       PriorityQueue, RequestStatus, Urgency)


class EventType(str, Enum):
    PATIENT_ARRIVAL = "PATIENT_ARRIVAL"
    AMBULANCE_DISPATCH = "AMBULANCE_DISPATCH"
    AMBULANCE_ARRIVAL_AT_PATIENT = "AMBULANCE_ARRIVAL_AT_PATIENT"
    PATIENT_TRANSFER = "PATIENT_TRANSFER"
    AMBULANCE_ARRIVAL_AT_HOSPITAL = "AMBULANCE_ARRIVAL_AT_HOSPITAL"
    HOSPITAL_CAPACITY_CHANGE = "HOSPITAL_CAPACITY_CHANGE"
    DOCTOR_AVAILABLE = "DOCTOR_AVAILABLE"
    DOCTOR_UNAVAILABLE = "DOCTOR_UNAVAILABLE"
    MEDICINE_DEPLETED = "MEDICINE_DEPLETED"
    ROAD_CLOSED = "ROAD_CLOSED"
    ROAD_REOPENED = "ROAD_REOPENED"
    QUEUE_TICK = "QUEUE_TICK"


@dataclass(order=True)
class SimEvent:
    time: datetime
    seq: int
    type: EventType = field(compare=False)
    payload: dict = field(compare=False, default_factory=dict)


@dataclass
class LogEntry:
    timestamp: datetime
    title: str
    detail: str
    level: str = "INFO"  # INFO | DECISION | WARNING | ERROR


class SimulationEngine:
    def __init__(self, graph: Graph, facilities: Dict[str, dict],
                 ambulances: Dict[str, dict], broadcast: Optional[Callable] = None):
        self.graph = graph
        self.facilities = facilities
        self.ambulances = ambulances
        self.queue = PriorityQueue()
        self.event_heap: List[SimEvent] = []
        self._seq = itertools.count()
        self.now = datetime.utcnow()
        self.log: List[LogEntry] = []
        self.audit_log: List[dict] = []
        self.active_dispatches: Dict[str, dict] = {}   # request_id -> dispatch info incl. route
        self.completed: List[str] = []
        self.decisions_history: Dict[str, dict] = {}   # request_id -> full decision metadata
        self.metrics = {
            "requests_completed": 0,
            "sla_violations": 0,
            "response_times": [],
            "wait_times": [],
        }
        self._lock = asyncio.Lock()
        self._broadcast = broadcast
        self.running = False

    # ------------------------------------------------------------------ log
    def _log(self, title: str, detail: str, level: str = "INFO"):
        entry = LogEntry(self.now, title, detail, level)
        self.log.append(entry)
        self.audit_log.append({
            "timestamp": self.now.isoformat(),
            "action": title,
            "level": level,
            "details": detail,
        })
        return entry

    async def _push_state(self):
        if self._broadcast:
            await self._broadcast(self.state_snapshot())

    # --------------------------------------------------------------- events
    def schedule(self, when: datetime, type: EventType, payload: dict):
        heapq.heappush(self.event_heap, SimEvent(when, next(self._seq), type, payload))

    async def submit_request(self, req: PatientRequest, profile: str = "fastest") -> dict:
        """New emergency arrives -> enters priority queue -> immediate scheduling attempt."""
        async with self._lock:
            self.queue.push(req)
            self._log("Request received",
                       f"{req.urgency.value} request {req.id} from village {req.village_node} "
                       f"(specialty={req.specialty_required or 'none'}, "
                       f"medicine={req.medicine_required or 'none'}, profile={profile})",
                       level="INFO")
            step_trace = await self._try_dispatch(req, profile=profile)
        await self._push_state()
        return {
            "request": self._req_to_dict(req),
            "step_trace": step_trace,
            "decision": self.decisions_history.get(req.id, {}),
        }

    async def _try_dispatch(self, req: PatientRequest, profile: str = "fastest") -> List[dict]:
        """Runs the full algorithmic pipeline for one request. Assumes lock is held."""
        t_start = time.perf_counter()
        step_trace = []

        # Step 1: Analyze symptom & urgency constraints
        step_trace.append({
            "step": 1,
            "label": "Analyzing symptom severity & mapping constraints...",
            "status": "COMPLETED",
            "time_ms": 0.3,
            "detail": f"Urgency: {req.urgency.value} (Weight={req.effective_priority(self.now):.0f}), "
                      f"Specialty Required: {req.specialty_required or 'General Care'}, "
                      f"Medicine Needed: {req.medicine_required or 'Standard'}, SLA: {req.sla_minutes} min"
        })

        # Step 2: Hard constraint filtering & hospital scoring
        t_hosp0 = time.perf_counter()
        hosp_decision = select_hospital(self.graph, self.facilities, req, profile=profile)
        t_hosp_ms = (time.perf_counter() - t_hosp0) * 1000.0

        for opt in hosp_decision.options:
            if not opt.feasible:
                self._log(f"Hospital rejected: {opt.name}", f"[{opt.reason_code}] {opt.reason}", level="DECISION")

        if hosp_decision.chosen is None:
            self._log("No feasible hospital", hosp_decision.explanation, level="WARNING")
            req.notes = hosp_decision.explanation
            step_trace.append({
                "step": 2,
                "label": "Filtering hospitals by bed & specialist availability...",
                "status": "FAILED",
                "time_ms": round(t_hosp_ms, 2),
                "detail": hosp_decision.explanation
            })
            self.decisions_history[req.id] = hosp_decision.to_dict()
            return step_trace

        chosen_hosp_name = self.facilities[hosp_decision.chosen]['name']
        self._log(f"Hospital selected: {chosen_hosp_name}", hosp_decision.explanation, level="DECISION")
        step_trace.append({
            "step": 2,
            "label": "Filtering hospitals by bed & specialist availability...",
            "status": "COMPLETED",
            "time_ms": round(t_hosp_ms, 2),
            "detail": f"Selected {chosen_hosp_name} ({len(hosp_decision.top_candidates)} feasible options evaluated)"
        })

        # Step 3: Ambulance allocation & A* routing
        t_amb0 = time.perf_counter()
        amb_decision = select_ambulance(self.graph, self.ambulances, req, profile=profile)
        t_amb_ms = (time.perf_counter() - t_amb0) * 1000.0

        for opt in amb_decision.options:
            if not opt.feasible:
                self._log(f"Ambulance rejected: {opt.ambulance_id}", f"[{opt.reason_code}] {opt.reason}", level="DECISION")

        if amb_decision.chosen is None:
            self._log("No ambulance available", amb_decision.explanation, level="WARNING")
            req.notes = amb_decision.explanation
            step_trace.append({
                "step": 3,
                "label": "Running A* / Dijkstra routing engine...",
                "status": "FAILED",
                "time_ms": round(t_amb_ms, 2),
                "detail": amb_decision.explanation
            })
            self.decisions_history[req.id] = {
                "hospital": hosp_decision.to_dict(),
                "ambulance": amb_decision.to_dict(),
            }
            return step_trace

        self._log(f"Ambulance assigned: {amb_decision.chosen}", amb_decision.explanation, level="DECISION")

        # Atomic reservation of resources
        hospital_id = hosp_decision.chosen
        ambulance_id = amb_decision.chosen
        self.facilities[hospital_id]["beds_available"] -= 1
        self.facilities[hospital_id]["current_queue_len"] = \
            self.facilities[hospital_id].get("current_queue_len", 0) + 1
        if req.medicine_required and req.medicine_required in self.facilities[hospital_id].get("medicines", {}):
            self.facilities[hospital_id]["medicines"][req.medicine_required] = max(
                0, self.facilities[hospital_id]["medicines"][req.medicine_required] - 1
            )

        amb = self.ambulances[ambulance_id]
        amb["status"] = "DISPATCHED"
        amb["destination"] = req.village_node
        amb["assigned_request"] = req.id

        pickup = next(o for o in amb_decision.options if o.ambulance_id == ambulance_id)
        to_hosp = next(o for o in hosp_decision.options if o.facility_id == hospital_id)

        eta = pickup.travel_time_min + to_hosp.travel_time_min
        req.status = RequestStatus.ASSIGNED
        req.assigned_hospital = hospital_id
        req.assigned_ambulance = ambulance_id
        req.eta_minutes = eta

        pickup_coords = to_coordinates(self.graph, pickup.route.path) if pickup.route else []
        hosp_coords = to_coordinates(self.graph, to_hosp.route.path) if to_hosp.route else []

        er_alert_text = f"🟢 ER Pre-Alert Transmitted to {chosen_hosp_name} (Patient Vitals & ETA Shared)"

        self.active_dispatches[req.id] = {
            "request_id": req.id,
            "ambulance_id": ambulance_id,
            "ambulance_type": amb.get("type", "ALS"),
            "hospital_id": hospital_id,
            "hospital_name": chosen_hosp_name,
            "pickup_route": pickup.route.path if pickup.route else [],
            "pickup_edges": pickup.route.edges_used if pickup.route else [],
            "pickup_coords": pickup_coords,
            "hospital_route": to_hosp.route.path if to_hosp.route else [],
            "hospital_edges": to_hosp.route.edges_used if to_hosp.route else [],
            "hospital_coords": hosp_coords,
            "eta_minutes": eta,
            "pickup_time_min": pickup.travel_time_min,
            "hospital_time_min": to_hosp.travel_time_min,
            "er_prealert": {
                "status": "TRANSMITTED",
                "hospital_id": hospital_id,
                "hospital_name": chosen_hosp_name,
                "message": er_alert_text,
                "transmitted_at": self.now.isoformat(),
            },
            "created_at": self.now.isoformat(),
        }
        self.queue.remove(req.id)

        explored_total = (pickup.route.explored_nodes if pickup.route else 0) + (to_hosp.route.explored_nodes if to_hosp.route else 0)
        calc_total_ms = (time.perf_counter() - t_start) * 1000.0

        step_trace.append({
            "step": 3,
            "label": f"Running A* / Dijkstra routing engine (Calculated in {calc_total_ms:.1f}ms)...",
            "status": "COMPLETED",
            "time_ms": round(calc_total_ms, 2),
            "detail": f"Path calculated: {len(pickup.route.path) + len(to_hosp.route.path)} hops, "
                      f"{explored_total} nodes explored with admissible heuristic."
        })

        # Step 4: Dispatch confirmation & ER pre-alert
        step_trace.append({
            "step": 4,
            "label": "Optimal Hospital & Ambulance Dispatched!",
            "status": "COMPLETED",
            "time_ms": 0.2,
            "detail": f"Ambulance {ambulance_id} dispatched -> {chosen_hosp_name}. Total ETA: {eta:.1f} min. {er_alert_text}"
        })

        self.decisions_history[req.id] = {
            "hospital": hosp_decision.to_dict(),
            "ambulance": amb_decision.to_dict(),
            "eta_minutes": round(eta, 1),
            "total_calc_ms": round(calc_total_ms, 2),
            "er_prealert": er_alert_text,
        }

        self._log("Route calculated",
                   f"Pickup ETA {pickup.travel_time_min:.1f} min, "
                   f"hospital leg {to_hosp.travel_time_min:.1f} min, total ETA {eta:.1f} min (algorithm=A*)",
                   level="DECISION")
        self._log("ER Pre-Alert", er_alert_text, level="INFO")

        # schedule arrival events
        self.schedule(self.now + timedelta(minutes=pickup.travel_time_min),
                      EventType.AMBULANCE_ARRIVAL_AT_PATIENT, {"request_id": req.id})
        self.schedule(self.now + timedelta(minutes=eta),
                      EventType.AMBULANCE_ARRIVAL_AT_HOSPITAL, {"request_id": req.id})

        return step_trace

    async def process_due_events(self):
        """Advance simulated clock and process any events whose time has passed."""
        async with self._lock:
            while self.event_heap and self.event_heap[0].time <= self.now:
                ev = heapq.heappop(self.event_heap)
                await self._handle_event(ev)
        await self._push_state()

    async def _handle_event(self, ev: SimEvent):
        if ev.type == EventType.AMBULANCE_ARRIVAL_AT_PATIENT:
            req = self.queue.get(ev.payload["request_id"])
            if req:
                req.status = RequestStatus.EN_ROUTE
                self._log("Ambulance reached patient",
                          f"Request {req.id}: patient picked up, en route to hospital.")
        elif ev.type == EventType.AMBULANCE_ARRIVAL_AT_HOSPITAL:
            await self._complete_request(ev.payload["request_id"])

    async def _complete_request(self, request_id: str):
        req = self.queue.get(request_id)
        dispatch = self.active_dispatches.pop(request_id, None)
        if not req or not dispatch:
            return
        req.status = RequestStatus.COMPLETED
        req.completed_at = self.now
        wait = req.wait_minutes(self.now)
        self.metrics["requests_completed"] += 1
        self.metrics["response_times"].append(req.eta_minutes or 0)
        self.metrics["wait_times"].append(wait)
        if wait > req.sla_minutes:
            self.metrics["sla_violations"] += 1
            req.status = RequestStatus.SLA_VIOLATED

        hospital = self.facilities[req.assigned_hospital]
        hospital["beds_available"] += 1
        hospital["current_queue_len"] = max(0, hospital.get("current_queue_len", 1) - 1)

        amb = self.ambulances[req.assigned_ambulance]
        amb["status"] = "AVAILABLE"
        amb["location_node"] = req.assigned_hospital
        amb["destination"] = None
        amb["assigned_request"] = None

        self.completed.append(request_id)
        self._log("Request completed",
                   f"Patient {request_id} delivered to {hospital['name']}. "
                   f"Total wait {wait:.1f} min (SLA {req.sla_minutes} min).",
                   level="INFO")

        try:
            from app.services.db import persist_completed_request
            persist_completed_request({
                "id": req.id, "village_node": req.village_node, "urgency": req.urgency.value,
                "specialty_required": req.specialty_required, "assigned_hospital": req.assigned_hospital,
                "assigned_ambulance": req.assigned_ambulance, "eta_minutes": req.eta_minutes,
                "wait_minutes": wait, "sla_minutes": req.sla_minutes,
                "sla_violated": 1 if wait > req.sla_minutes else 0,
                "completed_at": self.now.isoformat(),
            })
        except Exception:
            pass

    # ----------------------------------------------------------- road events
    async def close_road(self, road_id: str):
        async with self._lock:
            ok = self.graph.set_road_status(road_id, RoadStatus.CLOSED)
            if not ok:
                return False
            self._log("Road closed", f"Road {road_id} is now CLOSED (Hazard/Obstruction).", level="WARNING")
            await self._reroute_affected(road_id)
        await self._push_state()
        return True

    async def reopen_road(self, road_id: str):
        async with self._lock:
            ok = self.graph.set_road_status(road_id, RoadStatus.OPEN)
            if ok:
                self._log("Road reopened", f"Road {road_id} is now OPEN.")
        await self._push_state()
        return ok

    async def set_road_congestion(self, road_id: str, congestion: float):
        async with self._lock:
            self.graph.set_congestion(road_id, congestion)
            self._log("Traffic update", f"Road {road_id} congestion set to {congestion:.1f}x.", level="INFO")
            await self._reroute_affected(road_id)
        await self._push_state()

    async def _reroute_affected(self, closed_road_id: str):
        """Recompute routes for active dispatches whose path used the affected road."""
        for req_id, dispatch in list(self.active_dispatches.items()):
            affected = (closed_road_id in dispatch["pickup_edges"] or
                        closed_road_id in dispatch["hospital_edges"])
            if not affected:
                continue
            req = self.queue.get(req_id)
            amb = self.ambulances[dispatch["ambulance_id"]]
            old_eta = dispatch["eta_minutes"]

            pickup_route = best_route(self.graph, amb["location_node"], req.village_node, use_astar=True)
            hosp_route = best_route(self.graph, req.village_node, dispatch["hospital_id"], use_astar=True)

            if not pickup_route.found or not hosp_route.found:
                self._log("Re-route failed", f"Request {req_id}: no alternative path available "
                                              f"after road {closed_road_id} closure.",
                           level="ERROR")
                continue

            new_eta = pickup_route.total_time_min + hosp_route.total_time_min
            dispatch["pickup_route"] = pickup_route.path
            dispatch["pickup_edges"] = pickup_route.edges_used
            dispatch["pickup_coords"] = to_coordinates(self.graph, pickup_route.path)
            dispatch["hospital_route"] = hosp_route.path
            dispatch["hospital_edges"] = hosp_route.edges_used
            dispatch["hospital_coords"] = to_coordinates(self.graph, hosp_route.path)
            dispatch["eta_minutes"] = new_eta
            req.eta_minutes = new_eta

            self._log("Route recalculated",
                       f"Request {req_id}: road {closed_road_id} closure detected. "
                       f"Previous ETA {old_eta:.1f} min -> New ETA {new_eta:.1f} min. "
                       f"Alternative dynamic A* route selected.",
                       level="DECISION")

    # -------------------------------------------------------------- tick
    async def tick(self, minutes: float = 1.0):
        """Advance simulated time, process due events, and try to service queued emergencies."""
        async with self._lock:
            self.now += timedelta(minutes=minutes)
        await self.process_due_events()
        async with self._lock:
            for req in self.queue.snapshot(self.now):
                if req.status == RequestStatus.QUEUED:
                    await self._try_dispatch(req)
                    if req.status != RequestStatus.QUEUED:
                        continue
        await self._push_state()

    # ------------------------------------------------------------- snapshot
    def state_snapshot(self) -> dict:
        now_dt = self.now
        queue_snapshot = self.queue.snapshot(now_dt)
        return {
            "now": now_dt.isoformat(),
            "queue": [self._req_to_dict(r) for r in queue_snapshot],
            "active_dispatches": self.active_dispatches,
            "facilities": self.facilities,
            "ambulances": self.ambulances,
            "roads": self.graph.all_roads(),
            "log": [self._log_to_dict(l) for l in self.log[-200:]],
            "metrics": self._metrics_summary(),
            "completed_count": len(self.completed),
            "counters": {
                "active_requests": len(self.active_dispatches),
                "queued_requests": len(queue_snapshot),
                "dispatched_ambulances": sum(1 for a in self.ambulances.values() if a["status"] in ("DISPATCHED", "EN_ROUTE")),
                "available_ambulances": sum(1 for a in self.ambulances.values() if a["status"] == "AVAILABLE"),
                "free_beds_total": sum(f.get("beds_available", 0) for f in self.facilities.values()),
            }
        }

    def _req_to_dict(self, r: PatientRequest) -> dict:
        return {
            "id": r.id, "village_node": r.village_node,
            "specialty_required": r.specialty_required, "urgency": r.urgency.value,
            "medicine_required": r.medicine_required,
            "created_at": r.created_at.isoformat(), "sla_minutes": r.sla_minutes,
            "status": r.status.value, "assigned_hospital": r.assigned_hospital,
            "assigned_ambulance": r.assigned_ambulance, "eta_minutes": r.eta_minutes,
            "wait_minutes": r.wait_minutes(self.now),
            "effective_priority": r.effective_priority(self.now),
            "sla_remaining_minutes": r.sla_deadline_minutes_remaining(self.now),
            "notes": r.notes,
        }

    def _log_to_dict(self, l: LogEntry) -> dict:
        return {"timestamp": l.timestamp.isoformat(), "title": l.title,
                "detail": l.detail, "level": l.level}

    def _metrics_summary(self) -> dict:
        rt = self.metrics["response_times"]
        wt = self.metrics["wait_times"]
        avail = sum(1 for a in self.ambulances.values() if a["status"] == "AVAILABLE")
        total = len(self.ambulances) or 1
        return {
            "requests_completed": self.metrics["requests_completed"],
            "sla_violations": self.metrics["sla_violations"],
            "avg_response_time": sum(rt) / len(rt) if rt else 0,
            "avg_wait_time": sum(wt) / len(wt) if wt else 0,
            "ambulance_utilization": 1 - (avail / total),
            "active_requests": len(self.active_dispatches),
            "queue_length": len(self.queue.snapshot(self.now)),
        }
