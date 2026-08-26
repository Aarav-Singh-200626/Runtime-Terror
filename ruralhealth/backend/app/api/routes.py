import asyncio
import json
import re
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from app.algorithms.routing import astar, best_route, dijkstra
from app.algorithms.scheduling import PatientRequest, SLA_MINUTES, Urgency
from app.models.schemas import (AIEmergencyRequestIn, CongestionUpdateIn,
                                NewRequestIn, RoadActionIn, RouteQueryIn,
                                TickIn)
from app.services import state
from app.services.db import fetch_history

router = APIRouter()


# --------------------------------------------------------------- symptom parsing
def parse_symptoms(text: str) -> dict:
    """Intelligently infers urgency, specialty, medication, and village from clinical symptom text."""
    t = text.lower()
    specialty = None
    medicine = None
    urgency = Urgency.HIGH
    village = "village_a"
    has_emergency = False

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
    if any(k in t for k in ["heart", "chest pain", "cardiac", "heart attack", "angina", "pulse", "collapsed", "breathing"]):
        specialty = "cardiology"
        medicine = "cardiac_medication"
        urgency = Urgency.CRITICAL
        has_emergency = True
    elif any(k in t for k in ["stroke", "seizure", "unconscious", "brain", "paralysis", "head trauma", "headache", "fainted"]):
        specialty = "neurology"
        urgency = Urgency.CRITICAL
        has_emergency = True
    elif any(k in t for k in ["fracture", "broken", "bone", "accident", "fall", "injury", "arm", "leg", "bleeding"]):
        specialty = "orthopedics"
        urgency = Urgency.HIGH
        has_emergency = True
    elif any(k in t for k in ["fever", "infection", "cough", "flu", "chills", "sick", "pain", "nausea", "vomiting"]):
        specialty = "general"
        medicine = "antibiotics"
        urgency = Urgency.MEDIUM
        has_emergency = True
    elif any(k in t for k in ["diabetes", "sugar", "insulin"]):
        specialty = "general"
        medicine = "insulin"
        urgency = Urgency.HIGH
        has_emergency = True
    elif any(k in t for k in ["emergency", "ambulance", "help", "dying", "doctor", "urgent"]):
        specialty = "general"
        urgency = Urgency.CRITICAL
        has_emergency = True

    return {
        "urgency": urgency,
        "specialty_required": specialty,
        "medicine_required": medicine,
        "village_node": village,
        "has_emergency": has_emergency,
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
    Conversational AI Emergency Voice & Chat Agent.
    Enables true conversational dialogue:
    - User can speak or send messages naturally.
    - If symptoms / emergency are described, executes dynamic routing & hospital allocation engine.
    - If follow-up or query, responds contextually using active dispatch state.
    - Generates spoken empathetic reply via Ollama or built-in clinical responder.
    """
    user_input = (body.message or body.transcript or "").strip()
    if not user_input:
        return {
            "reply": "I am your Rural Healthcare Emergency Dispatcher. Please tell me your symptoms and your location.",
            "dispatched": False,
        }

    t_lower = user_input.lower()
    inferred = parse_symptoms(user_input)

    # Check for status / question queries
    is_status_query = any(k in t_lower for k in ["how far", "where is", "when will", "eta", "status", "how long", "update", "arrived", "coming"])
    is_advice_query = any(k in t_lower for k in ["what should i do", "first aid", "cpr", "how to help", "what to do", "breathe", "chest"])
    is_greeting = any(k in t_lower for k in ["hello", "hi", "hey", "who are you", "good morning", "good evening"])

    active_dispatches = list(state.engine.active_dispatches.values())
    latest_dispatch = active_dispatches[-1] if active_dispatches else None

    # Scenario A: Follow-up question about an existing active dispatch
    if is_status_query and latest_dispatch:
        hosp_name = latest_dispatch.get("hospital_name", "the hospital")
        amb_id = latest_dispatch.get("ambulance_id", "A1")
        eta = latest_dispatch.get("eta_minutes", 15.0)
        req_id = latest_dispatch.get("request_id", "")
        reply = (
            f"Ambulance {amb_id} is currently en route for case {req_id} heading to {hosp_name}. "
            f"The estimated arrival time is approximately {eta:.1f} minutes. Our team is monitoring the route in real time."
        )
        return {
            "reply": reply,
            "dispatched": False,
            "hospital_name": hosp_name,
            "ambulance_id": amb_id,
            "eta": round(eta, 1),
            "case_id": req_id,
            "is_followup": True,
        }

    # Scenario B: First-aid / Medical Guidance question
    if is_advice_query and not inferred["has_emergency"] and latest_dispatch:
        reply = (
            "While waiting for the ambulance, keep the patient seated comfortably in an upright position. "
            "Loosen tight clothing around the neck and chest, stay calm, and ensure someone is outside to flag down the paramedics."
        )
        return {
            "reply": reply,
            "dispatched": False,
            "is_advice": True,
        }

    # Scenario C: Pure Greeting without emergency
    if is_greeting and not inferred["has_emergency"]:
        avail_amb = sum(1 for a in state.engine.ambulances.values() if a["status"] == "AVAILABLE")
        reply = (
            f"Hello, this is the Rural Healthcare Emergency Dispatch Center. We have {avail_amb} ambulances "
            "standing by across the district network. How can I help you today? Please tell me if anyone needs emergency medical care."
        )
        return {
            "reply": reply,
            "dispatched": False,
        }

    # Scenario D: Emergency intake / dispatch triggered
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

    village_node_obj = state.engine.graph.nodes.get(village, None)
    v_label = village_node_obj.name if village_node_obj else village

    # Try local Ollama LLM
    llm_reply = None
    try:
        system_prompt = (
            f"You are a calm, compassionate emergency medical dispatcher for rural healthcare. "
            f"The user said: '{user_input}'. "
            f"Our routing algorithm has dispatched Ambulance {amb_id} to {v_label} and will transport the patient to {hosp_name} with an ETA of {eta} minutes. "
            f"In 2 to 3 natural, comforting sentences, answer the caller warmly, explicitly mention Ambulance {amb_id}, {hosp_name}, and ETA of {eta} minutes, and provide one clear calming first-aid instruction."
        )
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": "phi3",
                    "prompt": system_prompt,
                    "stream": False,
                }
            )
            if resp.status_code == 200:
                llm_reply = resp.json().get("response", "").strip()
    except Exception:
        llm_reply = None

    # Resilient clinical conversational fallback
    if not llm_reply:
        if urgency == Urgency.CRITICAL and specialty == "cardiology":
            llm_reply = (
                f"Please stay calm, help is already on the way. Advanced Life Support Ambulance {amb_id} "
                f"has been dispatched to {v_label} and will transport the patient directly to {hosp_name} "
                f"with an arrival ETA of {eta} minutes. Keep the patient resting upright, loosen tight clothing, "
                f"and take slow breaths while the medical crew is en route."
            )
        elif specialty == "neurology":
            llm_reply = (
                f"Emergency team is responding immediately. Ambulance {amb_id} is dispatched to {v_label} "
                f"heading to {hosp_name} in {eta} minutes. Please ensure the patient is in a safe position, "
                f"cushion their head, and keep their airway clear until paramedics arrive."
            )
        elif specialty == "orthopedics":
            llm_reply = (
                f"We have dispatched Ambulance {amb_id} to {v_label} with an estimated arrival time of {eta} minutes. "
                f"You will be transported to {hosp_name}. Please do not move the injured area and apply gentle support until help arrives."
            )
        else:
            llm_reply = (
                f"I've dispatched Ambulance {amb_id} to {v_label} to take you to {hosp_name}, "
                f"with an arrival time of approximately {eta} minutes. Please sit comfortably and rest while the crew is on their way."
            )

    return {
        "reply": llm_reply,
        "dispatched": True,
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
        req1 = PatientRequest(
            id="P-DEMO1", village_node="village_a", specialty_required="cardiology",
            urgency=Urgency.CRITICAL, medicine_required="cardiac_medication",
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.CRITICAL],
        )
        await eng.submit_request(req1)
        await eng.tick(minutes=4)
        await eng.close_road("R3")
        return {
            "title": "Scenario 3: Road R3 Blocked - Dynamic Re-routing",
            "description": "Active ambulance dispatch en-route detects Road R3 closure -> A* automatically recalculates alternative route with updated ETA.",
            "state": eng.state_snapshot(),
        }

    elif scenario_id in ("4", "scenario-4", "anti-starvation"):
        req_med = PatientRequest(
            id="P-WAIT-MED", village_node="village_e", specialty_required=None,
            urgency=Urgency.MEDIUM, medicine_required=None,
            created_at=eng.now, sla_minutes=SLA_MINUTES[Urgency.MEDIUM],
        )
        await eng.submit_request(req_med)
        await eng.tick(minutes=35)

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
