"""
seed.py
=======
Generates a geographically-coherent demo network (villages/hospitals/clinics/
pharmacies/junctions + roads) plus ambulances. The layout is loosely based on
a rural district (base coordinates around central India) so the map looks
plausible, and specifically engineers the "Village A / Hospital B / Hospital C"
scenario from the brief so the demo is reproducible.

`generate_network(scale)` is parameterised so it can be pointed at a much
larger synthetic graph (see scripts/benchmark.py) to demonstrate that the
Dijkstra/A* implementation in routing.py does not depend on this small
hardcoded topology - it is a generic adjacency-list graph.
"""

import random
from app.algorithms.routing import Graph, Node

BASE_LAT, BASE_LON = 21.15, 79.10  # rural Maharashtra/MP-ish region


def _pt(dx, dy):
    """dx, dy in km roughly converted to lat/lon offsets."""
    return BASE_LAT + dy / 111.0, BASE_LON + dx / (111.0 * 0.93)


def build_demo_graph():
    g = Graph()
    facilities = {}

    def add_node(id_, name, type_, dx, dy):
        lat, lon = _pt(dx, dy)
        g.add_node(Node(id_, name, type_, lat, lon))

    # --- core demo scenario nodes -----------------------------------------
    add_node("village_a", "Village A - Rampur", "VILLAGE", 0, 0)
    add_node("junction_1", "Junction 1", "JUNCTION", 8, 3)
    add_node("hospital_b", "Hospital B - Rampur Community Hospital", "HOSPITAL", 10, 1)
    add_node("hospital_c", "Hospital C - District Cardiac Institute", "HOSPITAL", 22, 6)

    facilities["hospital_b"] = {
        "id": "hospital_b", "name": "Rampur Community Hospital", "type": "HOSPITAL",
        "operational": True, "beds_available": 6, "beds_total": 10,
        "specialists": {"general": 3, "orthopedics": 1},   # NOTE: no cardiology
        "medicines": {"paracetamol": 200, "antibiotics": 80, "insulin": 40, "cardiac_medication": 0},
        "current_queue_len": 1,
    }
    facilities["hospital_c"] = {
        "id": "hospital_c", "name": "District Cardiac Institute", "type": "HOSPITAL",
        "operational": True, "beds_available": 8, "beds_total": 20,
        "specialists": {"general": 4, "cardiology": 2, "neurology": 1},
        "medicines": {"paracetamol": 150, "antibiotics": 60, "insulin": 30, "cardiac_medication": 25},
        "current_queue_len": 0,
    }

    g.add_edge("R1", "village_a", "hospital_b", distance_km=10.0, base_time_min=14, congestion=1.1)
    g.add_edge("R2", "village_a", "junction_1", distance_km=8.2, base_time_min=12, congestion=1.0)
    g.add_edge("R3", "junction_1", "hospital_c", distance_km=15.0, base_time_min=18, congestion=1.0)
    g.add_edge("R4", "village_a", "hospital_c", distance_km=25.0, base_time_min=32, congestion=1.3, risk=0.2)

    # --- surrounding villages / clinics / pharmacies / junctions ----------
    extra_villages = [
        ("village_b", "Village B - Sonapur", -6, 5),
        ("village_c", "Village C - Kharipada", 14, -6),
        ("village_d", "Village D - Nandgaon", -3, -8),
        ("village_e", "Village E - Talwara", 18, 12),
        ("village_f", "Village F - Bhilpur", -12, -2),
        ("village_g", "Village G - Manikpur", 4, 14),
        ("village_h", "Village H - Chandori", 28, -4),
    ]
    for vid, name, dx, dy in extra_villages:
        add_node(vid, name, "VILLAGE", dx, dy)

    add_node("clinic_1", "Sonapur Primary Health Centre", "CLINIC", -4, 3)
    facilities["clinic_1"] = {
        "id": "clinic_1", "name": "Sonapur Primary Health Centre", "type": "CLINIC",
        "operational": True, "beds_available": 3, "beds_total": 4,
        "specialists": {"general": 1},
        "medicines": {"paracetamol": 90, "antibiotics": 20, "insulin": 5, "cardiac_medication": 0},
        "current_queue_len": 0,
    }
    add_node("clinic_2", "Nandgaon Rural Clinic", "CLINIC", -1, -5)
    facilities["clinic_2"] = {
        "id": "clinic_2", "name": "Nandgaon Rural Clinic", "type": "CLINIC",
        "operational": True, "beds_available": 2, "beds_total": 4,
        "specialists": {"general": 1, "orthopedics": 1},
        "medicines": {"paracetamol": 60, "antibiotics": 15, "insulin": 10, "cardiac_medication": 0},
        "current_queue_len": 1,
    }
    add_node("hospital_d", "Talwara General Hospital", "HOSPITAL", 20, 10)
    facilities["hospital_d"] = {
        "id": "hospital_d", "name": "Talwara General Hospital", "type": "HOSPITAL",
        "operational": True, "beds_available": 5, "beds_total": 12,
        "specialists": {"general": 2, "neurology": 1, "orthopedics": 1},
        "medicines": {"paracetamol": 120, "antibiotics": 50, "insulin": 25, "cardiac_medication": 5},
        "current_queue_len": 2,
    }
    add_node("hospital_e", "Chandori Multi-Specialty Hospital", "HOSPITAL", 30, -2)
    facilities["hospital_e"] = {
        "id": "hospital_e", "name": "Chandori Multi-Specialty Hospital", "type": "HOSPITAL",
        "operational": True, "beds_available": 10, "beds_total": 25,
        "specialists": {"general": 5, "cardiology": 1, "orthopedics": 2, "neurology": 1},
        "medicines": {"paracetamol": 200, "antibiotics": 90, "insulin": 45, "cardiac_medication": 15},
        "current_queue_len": 0,
    }
    add_node("pharmacy_1", "District Medicine Warehouse", "PHARMACY", 16, 4)
    add_node("junction_2", "Junction 2", "JUNCTION", -5, -3)
    add_node("junction_3", "Junction 3", "JUNCTION", 15, -3)
    add_node("junction_4", "Junction 4", "JUNCTION", 24, 4)
    add_node("junction_5", "Junction 5", "JUNCTION", -8, 1)

    more_edges = [
        ("R5", "village_b", "junction_5", 5.0, 8, 1.0, 0.0),
        ("R6", "junction_5", "village_a", 6.5, 9, 1.0, 0.0),
        ("R7", "village_b", "clinic_1", 3.0, 5, 1.0, 0.0),
        ("R8", "clinic_1", "junction_1", 12.0, 16, 1.2, 0.1),
        ("R9", "village_c", "junction_3", 6.0, 8, 1.0, 0.0),
        ("R10", "junction_3", "hospital_c", 11.0, 14, 1.0, 0.0),
        ("R11", "junction_3", "hospital_b", 9.0, 13, 1.1, 0.0),
        ("R12", "village_d", "junction_2", 5.5, 7, 1.0, 0.0),
        ("R13", "junction_2", "clinic_2", 3.0, 5, 1.0, 0.0),
        ("R14", "junction_2", "village_a", 9.0, 12, 1.0, 0.05),
        ("R15", "clinic_2", "hospital_b", 14.0, 18, 1.2, 0.15),
        ("R16", "village_e", "junction_4", 6.0, 9, 1.0, 0.0),
        ("R17", "junction_4", "hospital_d", 5.0, 7, 1.0, 0.0),
        ("R18", "junction_4", "hospital_c", 8.0, 11, 1.0, 0.0),
        ("R19", "junction_1", "junction_4", 10.0, 13, 1.0, 0.0),
        ("R20", "village_f", "junction_5", 5.0, 7, 1.0, 0.0),
        ("R21", "village_g", "junction_1", 15.0, 19, 1.1, 0.05),
        ("R22", "village_h", "hospital_e", 7.0, 9, 1.0, 0.0),
        ("R23", "hospital_e", "junction_3", 16.0, 20, 1.0, 0.0),
        ("R24", "pharmacy_1", "hospital_c", 9.0, 12, 1.0, 0.0),
        ("R25", "pharmacy_1", "hospital_d", 8.0, 11, 1.0, 0.0),
        ("R26", "pharmacy_1", "junction_1", 8.0, 10, 1.0, 0.0),
        ("R27", "hospital_b", "clinic_1", 13.0, 17, 1.1, 0.05),
    ]
    for road_id, a, b, dist, t, cong, risk in more_edges:
        g.add_edge(road_id, a, b, distance_km=dist, base_time_min=t, congestion=cong, risk=risk)

    ambulances = {
        "A1": {"id": "A1", "location_node": "village_c", "status": "AVAILABLE",
               "type": "ALS", "destination": None, "assigned_request": None},
        "A2": {"id": "A2", "location_node": "village_a", "status": "DISPATCHED",
               "type": "ALS", "destination": "hospital_b", "assigned_request": "SEEDED"},
        "A3": {"id": "A3", "location_node": "hospital_c", "status": "AVAILABLE",
               "type": "BASIC", "destination": None, "assigned_request": None},
        "A4": {"id": "A4", "location_node": "hospital_d", "status": "AVAILABLE",
               "type": "ALS", "destination": None, "assigned_request": None},
        "A5": {"id": "A5", "location_node": "village_f", "status": "AVAILABLE",
               "type": "BASIC", "destination": None, "assigned_request": None},
        "A6": {"id": "A6", "location_node": "hospital_e", "status": "AVAILABLE",
               "type": "ALS", "destination": None, "assigned_request": None},
    }
    # A2 is deliberately pre-occupied so the demo scenario's "A2 currently
    # occupied" narrative from the brief is reproduced out of the box.
    ambulances["A2"]["status"] = "DISPATCHED"

    return g, facilities, ambulances


def generate_large_graph(num_junctions=2000, edges_per_node=4, seed=42):
    """Synthetic large-scale graph generator used purely to benchmark
    Dijkstra/A* complexity claims (see scripts/benchmark.py). Not used by the
    live demo UI, which uses build_demo_graph() for a legible map."""
    rnd = random.Random(seed)
    g = Graph()
    for i in range(num_junctions):
        lat = BASE_LAT + rnd.uniform(-2, 2)
        lon = BASE_LON + rnd.uniform(-2, 2)
        g.add_node(Node(f"n{i}", f"Node {i}", "JUNCTION", lat, lon))

    # NOTE: distance_km is derived from real node coordinates (haversine),
    # with a small "road curviness" multiplier >= 1. This keeps the graph
    # geometrically consistent, which is required for the A* heuristic
    # (straight-line distance / max-speed) to remain admissible - exactly as
    # it would be for a real road network. A purely random distance_km
    # (independent of coordinates) would let A* under-explore and return
    # suboptimal paths, which is a correctness bug we deliberately avoid here.
    from app.algorithms.routing import haversine_km
    edge_id = 0
    for i in range(num_junctions):
        ni = g.nodes[f"n{i}"]
        for _ in range(edges_per_node):
            j = rnd.randint(0, num_junctions - 1)
            if j == i:
                continue
            nj = g.nodes[f"n{j}"]
            straight_km = max(0.3, haversine_km(ni.lat, ni.lon, nj.lat, nj.lon))
            curviness = rnd.uniform(1.0, 1.3)
            dist = straight_km * curviness
            g.add_edge(f"e{edge_id}", f"n{i}", f"n{j}", distance_km=dist,
                       base_time_min=dist / rnd.uniform(30, 70) * 60,
                       congestion=rnd.uniform(1.0, 1.4))
            edge_id += 1
    return g
