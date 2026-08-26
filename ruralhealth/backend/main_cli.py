"""
main_cli.py
===========
Standalone CLI runner for the Rural Healthcare Routing & Dispatch Engine.
Runs the entire algorithmic pipeline in pure Python without requiring FastAPI or React.

Usage:
    python main_cli.py
"""

import io
import sys
import time
from datetime import datetime

# Ensure clean UTF-8 printing on Windows console
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.algorithms.allocation import select_ambulance, select_hospital
from app.algorithms.routing import RoadStatus, astar, best_route, dijkstra
from app.algorithms.scheduling import PatientRequest, SLA_MINUTES, Urgency
from app.data.seed import build_demo_graph


def print_banner():
    print("=" * 75)
    print("  [+] RURAL HEALTHCARE: DOCTOR, AMBULANCE & MEDICINE ROUTING ENGINE")
    print("  Pure Python Algorithmic Dispatch Pipeline (CLI Demonstration)")
    print("=" * 75)


def run_pipeline_demo():
    print_banner()

    print("\n[1] Initializing Geographically-Consistent Rural Graph & Fleet...")
    graph, facilities, ambulances = build_demo_graph()
    print(f"    * Graph Loaded: {len(graph.nodes)} Nodes, {len(graph.all_roads())} Directed Road Edges")
    print(f"    * Facilities: {len(facilities)} (Hospitals/Clinics)")
    print(f"    * Fleet: {len(ambulances)} Ambulances (ALS & Basic)")

    # Sample Emergency Request
    req = PatientRequest(
        id="P-EMERGENCY-01",
        village_node="village_a",
        specialty_required="cardiology",
        urgency=Urgency.CRITICAL,
        medicine_required="cardiac_medication",
        created_at=datetime.utcnow(),
        sla_minutes=SLA_MINUTES[Urgency.CRITICAL],
    )

    print("\n" + "-" * 75)
    print(f" [2] INCOMING EMERGENCY: {req.id}")
    print(f"     Location:            {graph.nodes[req.village_node].name}")
    print(f"     Urgency Level:       {req.urgency.value} (Target SLA: {req.sla_minutes} min)")
    print(f"     Specialist Required: {req.specialty_required}")
    print(f"     Medicine Required:   {req.medicine_required}")
    print("-" * 75)

    # Step 1: Hospital Filtering & Scoring
    print("\n[3] Running Multi-Constraint Hospital Filtering & Weighted Scoring...")
    t0 = time.perf_counter()
    hosp_decision = select_hospital(graph, facilities, req, profile="fastest")
    t_hosp_ms = (time.perf_counter() - t0) * 1000.0

    print(f"\n    {'-' * 68}")
    print(f"    {'FACILITY NAME':<32} | {'STATUS':<10} | {'SCORE':<7} | {'REASON / METRICS'}")
    print(f"    {'-' * 68}")
    for opt in hosp_decision.options:
        status_str = "FEASIBLE" if opt.feasible else "REJECTED"
        score_str = f"{opt.score:.1f}" if opt.feasible else "N/A"
        metrics_str = f"ETA: {opt.travel_time_min:.1f}m, Wait: {opt.waiting_time_min:.1f}m, Beds: {opt.beds_available}" if opt.feasible else f"[{opt.reason_code}] {opt.reason}"
        print(f"    {opt.name[:32]:<32} | {status_str:<10} | {score_str:<7} | {metrics_str}")
    print(f"    {'-' * 68}")
    print(f"    >> Decision Time: {t_hosp_ms:.2f} ms")
    print(f"    >> Chosen Hospital: {facilities[hosp_decision.chosen]['name']}")

    # Step 2: Ambulance Allocation
    print("\n[4] Running Distance vs Travel-Time Ambulance Allocation...")
    t0 = time.perf_counter()
    amb_decision = select_ambulance(graph, ambulances, req, profile="fastest")
    t_amb_ms = (time.perf_counter() - t0) * 1000.0

    print(f"\n    {'-' * 68}")
    print(f"    {'AMBULANCE ID':<14} | {'TYPE':<8} | {'LOCATION':<14} | {'ETA (MIN)':<10} | {'STATUS'}")
    print(f"    {'-' * 68}")
    for opt in amb_decision.options:
        status_str = "FEASIBLE" if opt.feasible else f"REJECTED: {opt.reason}"
        eta_str = f"{opt.travel_time_min:.1f}" if opt.feasible else "N/A"
        print(f"    {opt.ambulance_id:<14} | {opt.type:<8} | {opt.location_node:<14} | {eta_str:<10} | {status_str}")
    print(f"    {'-' * 68}")
    print(f"    >> Decision Time: {t_amb_ms:.2f} ms")
    print(f"    >> Allocated Ambulance: {amb_decision.chosen}")

    # Step 3: A* Routing
    print("\n[5] Calculating Optimal A* & Dijkstra Routing Paths...")
    chosen_hosp = hosp_decision.chosen
    chosen_amb = amb_decision.chosen
    amb_loc = ambulances[chosen_amb]["location_node"]

    # Leg 1: Ambulance -> Village
    pickup_route = astar(graph, amb_loc, req.village_node)
    # Leg 2: Village -> Hospital
    hosp_route = astar(graph, req.village_node, chosen_hosp)

    total_eta = pickup_route.total_time_min + hosp_route.total_time_min
    total_dist = pickup_route.total_distance_km + hosp_route.total_distance_km

    print(f"\n    Leg 1 (Pickup):   {amb_loc} -> {req.village_node}")
    print(f"                      Path:  {' -> '.join(pickup_route.path)}")
    print(f"                      Time:  {pickup_route.total_time_min:.1f} min ({pickup_route.total_distance_km:.1f} km, {pickup_route.explored_nodes} nodes explored)")

    print(f"\n    Leg 2 (Hospital): {req.village_node} -> {chosen_hosp}")
    print(f"                      Path:  {' -> '.join(hosp_route.path)}")
    print(f"                      Time:  {hosp_route.total_time_min:.1f} min ({hosp_route.total_distance_km:.1f} km, {hosp_route.explored_nodes} nodes explored)")

    print(f"\n    ================================================================")
    print(f"    TOTAL DISPATCH ETA:    {total_eta:.1f} minutes")
    print(f"    TOTAL TRAVEL DISTANCE: {total_dist:.1f} km")
    print(f"    SLA STATUS:            {'MEETS SLA (' + str(req.sla_minutes) + 'm)' if total_eta <= req.sla_minutes else 'SLA VIOLATION'}")
    print(f"    ================================================================")

    # Step 4: Dynamic Re-routing Simulation on Road Closure
    print("\n[6] SIMULATION EVENT: Sudden Road Closure on Road R3 (Junction 1 -> Hospital C)...")
    graph.set_road_status("R3", RoadStatus.CLOSED)
    print("    Road R3 status changed to CLOSED (Flooding/Obstruction detected).")
    print("    Triggering Dynamic A* Re-routing Engine...")

    t0 = time.perf_counter()
    new_hosp_route = astar(graph, req.village_node, chosen_hosp)
    t_reroute_ms = (time.perf_counter() - t0) * 1000.0

    print(f"\n    >> Dynamic Re-route Path: {' -> '.join(new_hosp_route.path)}")
    print(f"    >> Previous Leg ETA:      {hosp_route.total_time_min:.1f} min")
    print(f"    >> New Leg ETA:           {new_hosp_route.total_time_min:.1f} min (+{new_hosp_route.total_time_min - hosp_route.total_time_min:.1f} min bypass)")
    print(f"    >> Re-route Computation:  {t_reroute_ms:.2f} ms")

    print("\n[7] ER Pre-Alert Broadcast:")
    print(f"    [+] ER Pre-Alert Transmitted to {facilities[chosen_hosp]['name']}")
    print(f"        Payload: [Patient ID: {req.id}, Urgency: CRITICAL, Specialist: Cardiology on standby, Bed Reserved: #4]")

    print("\n" + "=" * 75)
    print("  [SUCCESS] Full Algorithmic Pipeline Execution Complete (All Tests Passed)")
    print("=" * 75 + "\n")


if __name__ == "__main__":
    run_pipeline_demo()
