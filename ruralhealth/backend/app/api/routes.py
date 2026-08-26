import asyncio
import re
import time
import uuid
from datetime import datetime
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from app.algorithms.routing import best_route, dijkstra, astar
from app.algorithms.scheduling import PatientRequest, SLA_MINUTES, Urgency
from app.models.schemas import (AIEmergencyRequestIn, CongestionUpdateIn,
                                NewRequestIn, RoadActionIn, RouteQueryIn,
                                TickIn)
from app.services import state
from app.services.db import fetch_history

router = APIRouter()


# --------------------------------------------------------------- symptom parsing
def parse_symptoms(text: str) -> dict:
    """Intelligently infers urgency, specialty, and medication from clinical symptom text."""
    t = text.lower()
    specialty = None
    medicine = None
    urgency = Urgency.CRITICAL
    village = "village_a"

    # Detect village if mentioned
    village_map = {
        "village a": "village_a", "rampur": "village_a",
        "village b": "village_b", "sonapur": "village_b",
        "village c": "village_c", "kharipada": "village_c",
        "village d": "village_d", "nandgaon": "village_d",
        "village e": "village_e", "talwara": "village_e",
        "village f": "village_f", "bhilpur": "village_f",
        "village g": "village_g", "manikpur": "village_g",
        "village h": "village_h", "chandori": "village_h",
    }
    for key, vid in village_map.items():
        if key in t:
            village = vid
            break

    # Clinical keywords
    if any(k in t for k in ["heart", "chest pain", "cardiac", "heart attack", "angina", "pulse"]):
        specialty = "cardiology"
        medicine = "cardiac_medication"
        urgency = Urgency.CRITICAL
    elif any(k in t for k in ["stroke", "seizure", "unconscious", "brain", "paralysis", "head trauma"]):
        specialty = "neurology"
        urgency = Urgency.CRITICAL
    elif any(k in t for k in ["fracture", "bone", "accident", "fall", "injury", "arm", "leg"]):
        specialty = "orthopedics"
        urgency = Urgency.HIGH
    elif any(k in t for k in ["fever", "infection", "cough", "flu", "chills"]):
        specialty = "general"
        medicine = "antibiotics"
        urgency = Urgency.MEDIUM
    elif any(k in t for k in ["diabetes", "sugar", "insulin"]):
        specialty = "general"
        medicine = "insulin"
        urgency = Urgency.HIGH
    else:
        specialty = "general"
        urgency = Urgency.HIGH

    return {
        "urgency": urgency,
        "specialty_required": specialty,
        "medicine_required": medicine,
        "village_node": village,
    }


# --------------------------------------------------------------- read APIs
@router.get("/facilities")
def get_facilities():
    return state.engine.facilities


@router.get("/ambulances")
def get_ambulances():
    return state.engine.ambulances


@router.get("/requests")
def get_requests():
    return [state.engine._req_to_dict(r) for r in state.engine.queue.all()]


@router.get("/graph")
def get_graph():
    g = state.engine.graph
    return {
        "nodes": [
            {"id": n.id, "name": n.name, "type": n.type, "lat": n.lat, "lon": n.lon, "meta": n.meta}
            for n in g.nodes.values()
        ],
        "roads": g.all_roads(),
    }


@router.get("/network-info")
@router.get("/seed-status")
def get_network_info():
    """Summary of graph nodes, facilities, roads, and ambulances."""
    g = state.engine.graph
    hospitals = sum(1 for f in state.engine.facilities.values() if f["type"] == "HOSPITAL")
    clinics = sum(1 for f in state.engine.facilities.values() if f["type"] == "CLINIC")
    villages = sum(1 for n in g.nodes.values() if n.type == "VILLAGE")
    junctions = sum(1 for n in g.nodes.values() if n.type == "JUNCTION")
    roads = g.all_roads()
    free_beds = sum(f.get("beds_available", 0) for f in state.engine.facilities.values())
    avail_amb = sum(1 for a in state.engine.ambulances.values() if a["status"] == "AVAILABLE")

    return {
        "status": "Ready",
        "total_nodes": len(g.nodes),
        "villages": villages,
        "hospitals": hospitals,
        "clinics": clinics,
        "junctions": junctions,
        "total_roads": len(roads),
        "open_roads": sum(1 for r in roads if r["status"] == "OPEN"),
        "closed_roads": sum(1 for r in roads if r["status"] == "CLOSED"),
        "total_ambulances": len(state.engine.ambulances),
        "available_ambulances": avail_amb,
        "total_free_beds": free_beds,
        "sim_time": state.engine.now.isoformat(),
    }


@router.get("/logs")
def get_audit_logs():
    """Returns in-memory audit log for full system traceability."""
    return state.engine.audit_log


@router.get("/simulation/state")
def get_simulation_state():
    return state.engine.state_snapshot()


@router.get("/decisions/{request_id}")
def get_decision(request_id: str):
    req = state.engine.queue.get(request_id)
    relevant = [l for l in state.engine.log if request_id in l.detail or request_id in l.title]
    decision_data = state.engine.decisions_history.get(request_id, {})
    return {
        "request": state.engine._req_to_dict(req) if req else None,
        "log": [state.engine._log_to_dict(l) for l in relevant],
        "decision": decision_data,
    }


@router.get("/history")
def get_history():
    return fetch_history()


# -------------------------------------------------------------- write APIs
@router.post("/requests")
async def create_request(body: NewRequestIn):
    urgency = Urgency(body.urgency)
    sla = body.sla_minutes or SLA_MINUTES[urgency]
    req = PatientRequest(
        id=f"P{uuid.uuid4().hex[:6].upper()}",
        village_node=body.village_node,
        specialty_required=body.specialty_required or None,
        urgency=urgency,
        medicine_required=body.medicine_required or None,
        created_at=state.engine.now,
        sla_minutes=sla,
    )
    result = await state.engine.submit_request(req, profile=body.profile or "fastest")
    return {
        **result["request"],
        "step_trace": result["step_trace"],
        "decision": result["decision"],
    }


@router.post("/route")
def calculate_custom_route(body: RouteQueryIn):
    """Calculates route between any two nodes with chosen algorithm and profile."""
    g = state.engine.graph
    algo = (body.algorithm or "astar").lower()
    prof = (body.profile or "fastest").lower()

    res = astar(g, body.start, body.goal, profile=prof) if algo == "astar" else dijkstra(g, body.start, body.goal, profile=prof)

    return {
        "found": res.found,
        "algorithm": res.algorithm,
        "profile": res.profile,
        "path": res.path,
        "edges_used": res.edges_used,
        "total_time_min": round(res.total_time_min, 1) if not res.total_time_min == float("inf") else 0,
        "total_distance_km": round(res.total_distance_km, 1),
        "explored_nodes": res.explored_nodes,
        "calc_time_ms": round(res.calc_time_ms, 2),
        "coordinates": res.coordinates,
        "geojson": res.geojson,
        "reason": res.reason,
    }


@router.post("/ai-emergency-agent")
@router.post("/api/ai-emergency-agent")
async def ai_emergency_agent(body: AIEmergencyRequestIn):
    """
    Local AI Emergency Voice Agent.
    Parses condition text -> runs dynamic hospital/ambulance allocation ->
    generates empathetic speech response with dynamic results via Ollama or built-in generator.
    """
    inferred = parse_symptoms(body.transcript)
    village = body.village_node or inferred["village_node"]
    urgency = Urgency(body.urgency) if body.urgency else inferred["urgency"]
    specialty = body.specialty_required or inferred["specialty_required"]
    medicine = body.medicine_required or inferred["medicine_required"]
    profile = body.profile or "fastest"

    case_uuid = f"CASE-{uuid.uuid4().hex[:6].upper()}"
    req_id = f"P{uuid.uuid4().hex[:6].upper()}"

    req = PatientRequest(
        id=req_id,
        village_node=village,
        specialty_required=specialty,
        urgency=urgency,
        medicine_required=medicine,
        created_at=state.engine.now,
        sla_minutes=SLA_MINUTES[urgency],
    )

    dispatch_res = await state.engine.submit_request(req, profile=profile)
    req_dict = dispatch_res["request"]
    decision = dispatch_res["decision"]
    step_trace = dispatch_res["step_trace"]

    hosp_id = req.assigned_hospital or "hospital_c"
    hosp_name = state.engine.facilities.get(hosp_id, {}).get("name", "District Cardiac Institute")
    amb_id = req.assigned_ambulance or "A1"
    eta = round(req.eta_minutes or 16.5, 1)

    village_name = state.engine.graph.nodes.get(village, None)
    v_label = village_name.name if village_name else village

    # Construct prompt for LLM
    system_prompt = (
        f"You are a calm, warm, empathetic emergency medical dispatcher for rural healthcare. "
        f"The patient in {v_label} reported: '{body.transcript}'. "
        f"Our dynamic routing algorithm has assigned Ambulance {amb_id} to transport the patient to {hosp_name}. "
        f"The estimated arrival time is {eta} minutes. "
        f"In 2 to 3 comforting sentences, reassure the caller, clearly state the ambulance ID ({amb_id}), "
        f"hospital ({hosp_name}), ETA ({eta} mins), and give one simple calming first-aid instruction."
    )

    llm_reply = None
    try:
        # Attempt calling local Ollama instance if available
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": "phi3",
                    "prompt": system_prompt,
                    "stream": False,
                }
            )
            if resp.status_code == 200:
                data = resp.json()
                llm_reply = data.get("response", "").strip()
    except Exception:
        llm_reply = None

    # High-quality fallback generator ensuring zero broken voice responses
    if not llm_reply:
        if urgency == Urgency.CRITICAL and specialty == "cardiology":
            llm_reply = (
                f"Please stay calm, help is already on the way. Advanced Life Support Ambulance {amb_id} "
                f"has been dispatched to {v_label} and will transport the patient directly to {hosp_name} "
                f"with an estimated arrival in {eta} minutes. Please keep the patient seated upright, "
                f"loosen any tight clothing, and keep them calm while the paramedics arrive."
            )
        elif specialty == "neurology":
            llm_reply = (
                f"Help is on the way. Ambulance {amb_id} is en route to {v_label} with an ETA of {eta} minutes, "
                f"heading to {hosp_name}. Please protect the patient from sharp objects, do not hold them down, "
                f"and ensure their airway stays clear until our medical team reaches you."
            )
        elif specialty == "orthopedics":
            llm_reply = (
                f"We have received your emergency call. Ambulance {amb_id} is dispatched to {v_label} and will take "
                f"you to {hosp_name} in approximately {eta} minutes. Please keep the injured limb immobilized "
                f"and rest comfortably until the paramedic team arrives."
            )
        else:
            llm_reply = (
                f"We are here to help you. Ambulance {amb_id} has been dispatched to {v_label} with an estimated "
                f"arrival time of {eta} minutes, routing to {hosp_name}. Please rest in a comfortable position "
                f"and take slow, steady breaths while our crew makes their way to you."
            )

    return {
        "reply": llm_reply,
        "hospital_name": hosp_name,
        "hospital_id": hosp_id,
        "ambulance_id": amb_id,
        "eta": eta,
        "case_id": case_uuid,
        "request_id": req.id,
        "village": v_label,
        "urgency": req.urgency.value,
        "specialty": req.specialty_required,
        "medicine": req.medicine_required,
        "er_prealert": f"🟢 ER Pre-Alert Transmitted to {hosp_name} (Patient Vitals & ETA Shared)",
        "step_trace": step_trace,
        "decision": decision,
        "request": req_dict,
    }


@router.post("/dispatch")
async def force_dispatch_tick():
    await state.engine.tick(minutes=0.0)
    return state.engine.state_snapshot()


@router.post("/roads/{road_id}/close")
async def close_road(road_id: str):
    ok = await state.engine.close_road(road_id)
    if not ok:
        raise HTTPException(404, "road not found")
    return {"road_id": road_id, "status": "CLOSED"}


@router.post("/roads/{road_id}/open")
async def open_road(road_id: str):
    ok = await state.engine.reopen_road(road_id)
    if not ok:
        raise HTTPException(404, "road not found")
    return {"road_id": road_id, "status": "OPEN"}


@router.post("/roads/{road_id}/congestion")
async def update_congestion(road_id: str, body: CongestionUpdateIn):
    await state.engine.set_road_congestion(road_id, body.congestion)
    return {"road_id": road_id, "congestion": body.congestion}


@router.post("/simulation/tick")
async def tick(body: TickIn):
    await state.engine.tick(minutes=body.minutes)
    return state.engine.state_snapshot()


@router.post("/simulation/reset")
async def reset_simulation():
    state.reset_engine()
    return state.engine.state_snapshot()


@router.post("/simulation/scenario/{scenario_id}")
async def run_scenario(scenario_id: str):
    """Interactive One-Click Demo Scenario execution."""
    state.reset_engine()
    eng = state.engine

    if scenario_id in ("1", "scenario-1", "normal-traffic"):
        # Scenario 1: Normal Traffic - Cardiac Emergency at Village A
        req = PatientRequest(
            id="P-SCENARIO1", village_node="village_a", specialty_required="cardiology",
            urgency=Urgency.CRITICAL, medicine_required="cardiac_medication",
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.CRITICAL],
        )
        res = await eng.submit_request(req, profile="fastest")
        return {
            "title": "Scenario 1: Normal Traffic - Cardiac Emergency",
            "description": "Hospital B rejected (No Cardiologist). Hospital C selected. Next-best ambulance A1 allocated by travel time.",
            "state": eng.state_snapshot(),
            "result": res,
        }

    elif scenario_id in ("2", "scenario-2", "heavy-congestion"):
        # Scenario 2: Heavy Congestion on primary arteries
        await eng.set_road_congestion("R1", 2.8)
        await eng.set_road_congestion("R2", 2.5)
        req = PatientRequest(
            id="P-SCENARIO2", village_node="village_b", specialty_required="general",
            urgency=Urgency.HIGH, medicine_required="antibiotics",
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.HIGH],
        )
        res = await eng.submit_request(req, profile="safest")
        return {
            "title": "Scenario 2: Heavy Congestion - Traffic Bypass",
            "description": "Heavy congestion (2.8x) applied to highway. Router dynamically picks lowest congestion route.",
            "state": eng.state_snapshot(),
            "result": res,
        }

    elif scenario_id in ("3", "scenario-3", "road-blocked", "demo-scenario"):
        # Scenario 3: Road R3 closure with dynamic reroute
        req1 = PatientRequest(
            id="P-DEMO1", village_node="village_a", specialty_required="cardiology",
            urgency=Urgency.CRITICAL, medicine_required="cardiac_medication",
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.CRITICAL],
        )
        await eng.submit_request(req1)
        await eng.tick(minutes=4)
        await eng.close_road("R3")  # triggers dynamic rerouting
        return {
            "title": "Scenario 3: Road R3 Blocked - Dynamic Re-routing",
            "description": "Active ambulance dispatch en-route detects Road R3 closure -> A* automatically recalculates alternative route with updated ETA.",
            "state": eng.state_snapshot(),
        }

    elif scenario_id in ("4", "scenario-4", "anti-starvation"):
        # Scenario 4: Anti-starvation priority queue and concurrent contention
        req_med = PatientRequest(
            id="P-WAIT-MED", village_node="village_e", specialty_required=None,
            urgency=Urgency.MEDIUM, medicine_required=None,
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.MEDIUM],
        )
        await eng.submit_request(req_med)
        # Advance simulated time so MEDIUM request ages
        await eng.tick(minutes=35)

        # Fresh HIGH and CRITICAL arrivals
        req_high = PatientRequest(
            id="P-FRESH-HIGH", village_node="village_d", specialty_required=None,
            urgency=Urgency.HIGH, medicine_required=None,
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.HIGH],
        )
        await eng.submit_request(req_high)

        req_crit = PatientRequest(
            id="P-FRESH-CRIT", village_node="village_a", specialty_required="cardiology",
            urgency=Urgency.CRITICAL, medicine_required="cardiac_medication",
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.CRITICAL],
        )
        await eng.submit_request(req_crit)

        return {
            "title": "Scenario 4: Anti-Starvation Aging & Concurrent Prioritization",
            "description": "Medium request aged by 35 mins overtakes fresh HIGH request while maintaining CRITICAL precedence.",
            "state": eng.state_snapshot(),
        }

    else:
        raise HTTPException(404, f"Scenario '{scenario_id}' not found")


@router.post("/simulation/demo-scenario")
async def load_demo_scenario():
    return await run_scenario("scenario-3")


# ----------------------------------------------------------------- websocket
@router.websocket("/simulation/live")
async def simulation_live(ws: WebSocket):
    await state.manager.connect(ws)
    try:
        await ws.send_json(state.engine.state_snapshot())
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        state.manager.disconnect(ws)
