"""
allocation.py
=============
Capacity-aware resource allocation:

1. select_hospital()  - hard-filters facilities on feasibility (specialist,
   beds, medicine, reachability, SLA) then ranks the survivors by a weighted
   cost function. Every candidate (feasible or rejected) gets a structured
   reason code, human-readable description, and scoring components.

2. select_ambulance() - filters AVAILABLE ambulances, ranks by travel time
   to the patient (not raw distance), returns best + reasons for the rest.

Both functions return a `Decision` object with rich comparison metadata so the
API and UI can render the Multi-Hospital Comparison Card and full explainability trail.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.algorithms.routing import Graph, RouteResult, best_route
from app.algorithms.scheduling import PatientRequest, SLA_MINUTES, Urgency


# Cost function weights. CRITICAL cases weight waiting time far more heavily
# than routine travel efficiency, per spec section 15.
def cost_weights(urgency: Urgency):
    if urgency == Urgency.CRITICAL:
        return dict(alpha=1.0, beta=3.0, gamma=1.0, delta=1.5)   # beta = waiting weight
    if urgency == Urgency.HIGH:
        return dict(alpha=1.2, beta=1.8, gamma=1.0, delta=1.2)
    if urgency == Urgency.MEDIUM:
        return dict(alpha=1.5, beta=1.0, gamma=0.8, delta=1.0)
    return dict(alpha=1.8, beta=0.6, gamma=0.6, delta=0.8)        # LOW


@dataclass
class FacilityOption:
    facility_id: str
    name: str
    feasible: bool
    reason_code: str
    reason: str
    travel_time_min: float = 0.0
    distance_km: float = 0.0
    waiting_time_min: float = 0.0
    capacity_penalty: float = 0.0
    congestion_penalty: float = 0.0
    score: float = float("inf")
    route: Optional[RouteResult] = None
    beds_available: int = 0
    specialists_available: int = 0
    medicine_stock: int = 0

    def to_dict(self) -> dict:
        safe_score = round(self.score, 2) if (self.score is not None and not math.isinf(self.score) and not math.isnan(self.score)) else 999.0
        safe_travel = round(self.travel_time_min, 1) if (self.travel_time_min is not None and not math.isinf(self.travel_time_min) and not math.isnan(self.travel_time_min)) else 0.0
        safe_dist = round(self.distance_km, 1) if (self.distance_km is not None and not math.isinf(self.distance_km) and not math.isnan(self.distance_km)) else 0.0
        safe_wait = round(self.waiting_time_min, 1) if (self.waiting_time_min is not None and not math.isinf(self.waiting_time_min) and not math.isnan(self.waiting_time_min)) else 0.0

        return {
            "facility_id": self.facility_id,
            "name": self.name,
            "feasible": self.feasible,
            "reason_code": self.reason_code,
            "reason": self.reason,
            "travel_time_min": safe_travel,
            "distance_km": safe_dist,
            "waiting_time_min": safe_wait,
            "capacity_penalty": round(self.capacity_penalty, 1),
            "congestion_penalty": round(self.congestion_penalty, 1),
            "score": safe_score,
            "beds_available": self.beds_available,
            "specialists_available": self.specialists_available,
            "medicine_stock": self.medicine_stock,
            "route_path": self.route.path if self.route else [],
        }


@dataclass
class Decision:
    chosen: Optional[str]
    options: List[FacilityOption] = field(default_factory=list)
    explanation: str = ""
    calc_time_ms: float = 0.0
    top_candidates: List[dict] = field(default_factory=list)
    rejected_candidates: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "chosen": self.chosen,
            "explanation": self.explanation,
            "calc_time_ms": round(self.calc_time_ms, 2),
            "top_candidates": self.top_candidates,
            "rejected_candidates": self.rejected_candidates,
            "options": [o.to_dict() for o in self.options],
        }


def select_hospital(graph: Graph, facilities: Dict[str, dict], request: PatientRequest,
                    profile: str = "fastest") -> Decision:
    weights = cost_weights(request.urgency)
    options: List[FacilityOption] = []

    for fid, f in facilities.items():
        if f["type"] not in ("HOSPITAL", "CLINIC"):
            continue

        beds_avail = f.get("beds_available", 0)
        spec_avail = f.get("specialists", {}).get(request.specialty_required, 0) if request.specialty_required else 1
        med_avail = f.get("medicines", {}).get(request.medicine_required, 0) if request.medicine_required else 1

        # --- hard constraints -------------------------------------------------
        if request.specialty_required and spec_avail <= 0:
            options.append(FacilityOption(
                facility_id=fid, name=f["name"], feasible=False,
                reason_code="SPECIALIST_UNAVAILABLE",
                reason=f"Required specialist ({request.specialty_required}) unavailable",
                beds_available=beds_avail, specialists_available=spec_avail, medicine_stock=med_avail
            ))
            continue

        if beds_avail <= 0:
            options.append(FacilityOption(
                facility_id=fid, name=f["name"], feasible=False,
                reason_code="BEDS_UNAVAILABLE",
                reason="No ICU / emergency beds available (Full capacity)",
                beds_available=beds_avail, specialists_available=spec_avail, medicine_stock=med_avail
            ))
            continue

        if request.medicine_required and med_avail <= 0:
            options.append(FacilityOption(
                facility_id=fid, name=f["name"], feasible=False,
                reason_code="MEDICINE_OUT_OF_STOCK",
                reason=f"Required medicine ({request.medicine_required}) out of stock",
                beds_available=beds_avail, specialists_available=spec_avail, medicine_stock=med_avail
            ))
            continue

        if not f.get("operational", True):
            options.append(FacilityOption(
                facility_id=fid, name=f["name"], feasible=False,
                reason_code="FACILITY_OFFLINE",
                reason="Facility temporarily closed or non-operational",
                beds_available=beds_avail, specialists_available=spec_avail, medicine_stock=med_avail
            ))
            continue

        route = best_route(graph, request.village_node, fid, use_astar=True, profile=profile)
        if not route.found:
            options.append(FacilityOption(
                facility_id=fid, name=f["name"], feasible=False,
                reason_code="UNREACHABLE",
                reason=f"No open road path available ({route.reason})",
                beds_available=beds_avail, specialists_available=spec_avail, medicine_stock=med_avail
            ))
            continue

        waiting_time = f.get("current_queue_len", 0) * 6.0  # queueing time estimate in minutes
        total_eta_plus_wait = route.total_time_min + waiting_time
        if total_eta_plus_wait > request.sla_minutes:
            options.append(FacilityOption(
                facility_id=fid, name=f["name"], feasible=False,
                reason_code="SLA_BREACH",
                reason=f"Cannot meet SLA target ({request.sla_minutes} min): ETA+wait {total_eta_plus_wait:.1f} min",
                travel_time_min=route.total_time_min, distance_km=route.total_distance_km,
                waiting_time_min=waiting_time, beds_available=beds_avail,
                specialists_available=spec_avail, medicine_stock=med_avail, route=route
            ))
            continue

        # --- feasible: score it -----------------------------------------------
        capacity_penalty = max(0, 5 - beds_avail) * 2.0
        congestion_penalty = sum(
            e.effective_cost(profile) - e.base_time_min for e in _route_edges(graph, route)
        )
        score = (weights["alpha"] * route.total_time_min
                 + weights["beta"] * waiting_time
                 + weights["gamma"] * max(0.0, congestion_penalty)
                 + weights["delta"] * capacity_penalty)

        options.append(FacilityOption(
            facility_id=fid, name=f["name"], feasible=True,
            reason_code="FEASIBLE", reason="All constraints satisfied",
            travel_time_min=route.total_time_min, distance_km=route.total_distance_km,
            waiting_time_min=waiting_time, capacity_penalty=capacity_penalty,
            congestion_penalty=congestion_penalty, score=score, route=route,
            beds_available=beds_avail, specialists_available=spec_avail,
            medicine_stock=med_avail
        ))

    feasible = [o for o in options if o.feasible]
    feasible.sort(key=lambda o: o.score)
    rejected = [o for o in options if not o.feasible]

    top_candidates = [f.to_dict() for f in feasible[:3]]
    rejected_candidates = [r.to_dict() for r in rejected]

    if not feasible:
        return Decision(
            chosen=None, options=options,
            explanation="No facility satisfies the hard constraints (specialist / beds / medicine / SLA / reachability).",
            top_candidates=[], rejected_candidates=rejected_candidates
        )

    chosen = feasible[0]
    explanation = (
        f"{chosen.name} selected: Score {chosen.score:.1f} "
        f"(Travel: {chosen.travel_time_min:.1f} min, Wait: {chosen.waiting_time_min:.1f} min, "
        f"Free Beds: {chosen.beds_available}). "
        f"Constraints: {'Specialist verified, ' if request.specialty_required else ''}"
        f"Beds confirmed, {'Medicine in stock, ' if request.medicine_required else ''}"
        f"Reachable within SLA ({request.sla_minutes} min)."
    )
    return Decision(
        chosen=chosen.facility_id, options=options, explanation=explanation,
        top_candidates=top_candidates, rejected_candidates=rejected_candidates
    )


def _route_edges(graph: Graph, route: RouteResult):
    edges = []
    for i in range(len(route.path) - 1):
        u = route.path[i]
        for e in graph.adj.get(u, []):
            if e.road_id in route.edges_used and e.to == route.path[i + 1]:
                edges.append(e)
                break
    return edges


@dataclass
class AmbulanceOption:
    ambulance_id: str
    feasible: bool
    reason_code: str
    reason: str
    travel_time_min: float = float("inf")
    distance_km: float = 0.0
    type: str = "BASIC"
    location_node: str = ""
    route: Optional[RouteResult] = None

    def to_dict(self) -> dict:
        safe_travel = round(self.travel_time_min, 1) if (self.travel_time_min is not None and not math.isinf(self.travel_time_min) and not math.isnan(self.travel_time_min)) else 999.0
        safe_dist = round(self.distance_km, 1) if (self.distance_km is not None and not math.isinf(self.distance_km) and not math.isnan(self.distance_km)) else 0.0

        return {
            "ambulance_id": self.ambulance_id,
            "feasible": self.feasible,
            "reason_code": self.reason_code,
            "reason": self.reason,
            "travel_time_min": safe_travel,
            "distance_km": safe_dist,
            "type": self.type,
            "location_node": self.location_node,
            "route_path": self.route.path if self.route else [],
        }


def select_ambulance(graph: Graph, ambulances: Dict[str, dict], request: PatientRequest,
                     profile: str = "fastest") -> Decision:
    options: List[AmbulanceOption] = []
    for aid, amb in ambulances.items():
        atype = amb.get("type", "BASIC")
        loc = amb.get("location_node", "")

        if amb["status"] != "AVAILABLE":
            options.append(AmbulanceOption(
                ambulance_id=aid, feasible=False, reason_code="STATUS_UNAVAILABLE",
                reason=f"Status is {amb['status']} (Currently engaged)",
                type=atype, location_node=loc
            ))
            continue

        if request.urgency == Urgency.CRITICAL and atype == "BASIC":
            options.append(AmbulanceOption(
                ambulance_id=aid, feasible=False, reason_code="EQUIPMENT_INCOMPATIBLE",
                reason="Basic ambulance not equipped with Advanced Life Support (ALS) for CRITICAL case",
                type=atype, location_node=loc
            ))
            continue

        route = best_route(graph, loc, request.village_node, use_astar=True, profile=profile)
        if not route.found:
            options.append(AmbulanceOption(
                ambulance_id=aid, feasible=False, reason_code="PATIENT_UNREACHABLE",
                reason=f"Cannot reach patient location ({route.reason})",
                type=atype, location_node=loc
            ))
            continue

        options.append(AmbulanceOption(
            ambulance_id=aid, feasible=True, reason_code="FEASIBLE",
            reason=f"Available at {loc}, arrival ETA {route.total_time_min:.1f} min",
            travel_time_min=route.total_time_min, distance_km=route.total_distance_km,
            type=atype, location_node=loc, route=route
        ))

    feasible = [o for o in options if o.feasible]
    feasible.sort(key=lambda o: o.travel_time_min)
    rejected = [o for o in options if not o.feasible]

    top_candidates = [a.to_dict() for a in feasible]
    rejected_candidates = [r.to_dict() for r in rejected]

    if not feasible:
        return Decision(
            chosen=None, options=options,
            explanation="No ambulance is currently available and compatible for this emergency.",
            top_candidates=[], rejected_candidates=rejected_candidates
        )

    chosen = feasible[0]
    explanation = (
        f"Ambulance {chosen.ambulance_id} ({chosen.type}) allocated: closest available unit "
        f"with {chosen.travel_time_min:.1f} min arrival ETA from {chosen.location_node}."
    )
    return Decision(
        chosen=chosen.ambulance_id, options=options, explanation=explanation,
        top_candidates=top_candidates, rejected_candidates=rejected_candidates
    )
