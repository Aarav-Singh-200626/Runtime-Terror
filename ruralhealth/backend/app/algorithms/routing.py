"""
routing.py
==========
Core weighted-graph routing engine for the rural healthcare network.

Design notes:
- Adjacency list: dict[node_id] -> list[Edge] (O(V + E) memory, O(1) neighbour lookup).
- Dijkstra: binary heap (heapq) -> O((V + E) log V).
- A*: admissible haversine heuristic -> finds optimal shortest path while visiting far fewer nodes.
- Dynamic Road Updates: Edge status is toggled OPEN/CLOSED in-place (O(1)).
- Multi-Criteria Route Profiles:
    - 'fastest': optimizes travel time considering base speed limits and congestion.
    - 'safest': adds extra penalties for road risk / flood / hazards and heavy congestion.
    - 'shortest': prioritizes pure geographic distance (km).
- Speed Limits & Dynamic Congestion:
    effective_cost = travel_time + congestion_penalty + road_risk_penalty
- GeoJSON & Polyline export helpers for Leaflet map overlays.
"""

from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class RoadStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class RouteProfile(str, Enum):
    FASTEST = "fastest"
    SAFEST = "safest"
    SHORTEST = "shortest"


@dataclass
class Edge:
    """A directed road segment. Undirected roads are represented as two Edge objects."""
    to: str
    road_id: str
    distance_km: float
    base_time_min: float
    speed_limit_kmph: float = 60.0
    status: RoadStatus = RoadStatus.OPEN
    congestion: float = 1.0          # multiplier, 1.0 = free flow, >1.0 = traffic delay
    risk: float = 0.0                # 0..1, risk penalty (bad weather, flood, terrain)

    def __post_init__(self):
        # If base_time_min not provided or 0, compute from distance and speed limit
        if self.base_time_min <= 0 and self.speed_limit_kmph > 0:
            self.base_time_min = (self.distance_km / self.speed_limit_kmph) * 60.0

    def effective_cost(self, profile: str = "fastest") -> float:
        """
        Calculates dynamic edge cost based on the selected route profile:
        - 'fastest': travel time + congestion delay + standard road risk
        - 'safest': travel time + heavy congestion penalty + 3x risk penalty
        - 'shortest': pure distance in km (scaled to minute equivalents)
        """
        if self.status == RoadStatus.CLOSED:
            return math.inf

        base_time = self.base_time_min
        congestion_mult = max(1.0, self.congestion)

        if profile == "shortest":
            # Pure distance optimized
            return self.distance_km

        if profile == "safest":
            # Avoid congested and risky roads heavily
            congestion_penalty = base_time * ((congestion_mult ** 1.8) - 1.0)
            risk_penalty = self.risk * 30.0  # up to +30 min penalty for high-risk roads
            return base_time + congestion_penalty + risk_penalty

        # Default: 'fastest'
        congestion_penalty = base_time * (congestion_mult - 1.0)
        risk_penalty = self.risk * 10.0      # up to +10 min for risky roads
        return base_time + congestion_penalty + risk_penalty


@dataclass
class Node:
    id: str
    name: str
    type: str  # VILLAGE | HOSPITAL | CLINIC | PHARMACY | JUNCTION
    lat: float
    lon: float
    meta: dict = field(default_factory=dict)


class Graph:
    """Adjacency-list weighted graph with O(1) dynamic edge status updates."""

    def __init__(self):
        self.nodes: Dict[str, Node] = {}
        self.adj: Dict[str, List[Edge]] = {}
        # road_id -> list of (from_node, Edge) to toggle status by road id in O(deg)
        self.roads_index: Dict[str, List[Tuple[str, Edge]]] = {}

    def add_node(self, node: Node):
        self.nodes[node.id] = node
        self.adj.setdefault(node.id, [])

    def add_edge(self, road_id: str, a: str, b: str, distance_km: float,
                 base_time_min: float = 0.0, speed_limit_kmph: float = 60.0,
                 bidirectional: bool = True, congestion: float = 1.0, risk: float = 0.0):
        if base_time_min <= 0 and speed_limit_kmph > 0:
            base_time_min = (distance_km / speed_limit_kmph) * 60.0

        e1 = Edge(to=b, road_id=road_id, distance_km=distance_km,
                  base_time_min=base_time_min, speed_limit_kmph=speed_limit_kmph,
                  congestion=congestion, risk=risk)
        self.adj.setdefault(a, []).append(e1)
        self.roads_index.setdefault(road_id, []).append((a, e1))

        if bidirectional:
            e2 = Edge(to=a, road_id=road_id, distance_km=distance_km,
                      base_time_min=base_time_min, speed_limit_kmph=speed_limit_kmph,
                      congestion=congestion, risk=risk)
            self.adj.setdefault(b, []).append(e2)
            self.roads_index.setdefault(road_id, []).append((b, e2))

    def set_road_status(self, road_id: str, status: RoadStatus) -> bool:
        """O(deg) toggle - flips both directions of a road in place. No graph rebuild."""
        entries = self.roads_index.get(road_id)
        if not entries:
            return False
        for _, edge in entries:
            edge.status = status
        return True

    def set_congestion(self, road_id: str, congestion: float):
        entries = self.roads_index.get(road_id, [])
        for _, edge in entries:
            edge.congestion = congestion

    def set_risk(self, road_id: str, risk: float):
        entries = self.roads_index.get(road_id, [])
        for _, edge in entries:
            edge.risk = risk

    def neighbours(self, node_id: str) -> List[Edge]:
        return [e for e in self.adj.get(node_id, []) if e.status == RoadStatus.OPEN]

    def all_roads(self) -> List[dict]:
        seen = set()
        out = []
        for road_id, entries in self.roads_index.items():
            if road_id in seen:
                continue
            seen.add(road_id)
            frm, edge = entries[0]
            out.append({
                "road_id": road_id,
                "from": frm,
                "to": edge.to,
                "distance_km": edge.distance_km,
                "base_time_min": edge.base_time_min,
                "speed_limit_kmph": edge.speed_limit_kmph,
                "status": edge.status.value,
                "congestion": edge.congestion,
                "risk": edge.risk,
            })
        return out


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers using Haversine formula."""
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


# Admissible heuristic free-flow speed ceiling
AVG_SPEED_KMPH = 100.0


@dataclass
class RouteResult:
    path: List[str]
    total_time_min: float
    total_distance_km: float
    edges_used: List[str]
    explored_nodes: int
    algorithm: str
    found: bool
    calc_time_ms: float = 0.0
    profile: str = "fastest"
    coordinates: List[List[float]] = field(default_factory=list)
    geojson: Optional[Dict[str, Any]] = None
    reason: Optional[str] = None


def to_coordinates(graph: Graph, path: List[str]) -> List[List[float]]:
    """Returns [[lat, lon], ...] for Leaflet map rendering."""
    coords = []
    for nid in path:
        if nid in graph.nodes:
            n = graph.nodes[nid]
            coords.append([n.lat, n.lon])
    return coords


def to_geojson(graph: Graph, path: List[str], properties: Optional[dict] = None) -> Dict[str, Any]:
    """Returns a GeoJSON Feature with a LineString geometry."""
    coords = []
    for nid in path:
        if nid in graph.nodes:
            n = graph.nodes[nid]
            # GeoJSON specification uses [lon, lat]
            coords.append([n.lon, n.lat])
    return {
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": coords,
        },
        "properties": properties or {},
    }


def dijkstra(graph: Graph, start: str, goal: str, profile: str = "fastest") -> RouteResult:
    """Classic Dijkstra with a binary heap. O((V+E) log V)."""
    t0 = time.perf_counter()
    if start not in graph.nodes or goal not in graph.nodes:
        calc_ms = (time.perf_counter() - t0) * 1000.0
        return RouteResult([], math.inf, 0, [], 0, "dijkstra", False,
                           calc_time_ms=calc_ms, profile=profile, reason="unknown node")

    dist = {start: 0.0}
    dist_km = {start: 0.0}
    time_min = {start: 0.0}
    prev: Dict[str, Tuple[str, Edge]] = {}
    visited = set()
    heap = [(0.0, start)]
    explored = 0

    while heap:
        d, u = heapq.heappop(heap)
        if u in visited:
            continue
        visited.add(u)
        explored += 1
        if u == goal:
            break
        for edge in graph.neighbours(u):
            v = edge.to
            if v in visited:
                continue
            cost = edge.effective_cost(profile=profile)
            if math.isinf(cost):
                continue
            nd = d + cost
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                dist_km[v] = dist_km[u] + edge.distance_km
                time_min[v] = time_min[u] + edge.effective_cost("fastest")
                prev[v] = (u, edge)
                heapq.heappush(heap, (nd, v))

    calc_ms = (time.perf_counter() - t0) * 1000.0

    if goal not in dist:
        return RouteResult([], math.inf, 0, [], explored, "dijkstra", False,
                           calc_time_ms=calc_ms, profile=profile, reason="no feasible open-road path")

    path = [goal]
    edges_used = []
    cur = goal
    while cur != start:
        p, edge = prev[cur]
        edges_used.append(edge.road_id)
        path.append(p)
        cur = p
    path.reverse()
    edges_used.reverse()

    coords = to_coordinates(graph, path)
    geojson_feat = to_geojson(graph, path, {
        "start": start, "goal": goal, "distance_km": dist_km[goal],
        "time_min": time_min[goal], "algorithm": "dijkstra", "profile": profile
    })

    return RouteResult(
        path=path,
        total_time_min=time_min[goal],
        total_distance_km=dist_km[goal],
        edges_used=edges_used,
        explored_nodes=explored,
        algorithm="dijkstra",
        found=True,
        calc_time_ms=calc_ms,
        profile=profile,
        coordinates=coords,
        geojson=geojson_feat,
    )


def astar(graph: Graph, start: str, goal: str, profile: str = "fastest") -> RouteResult:
    """
    A* search using an admissible haversine-distance heuristic converted to minutes.
    Guarantees shortest path while exploring substantially fewer nodes.
    """
    t0 = time.perf_counter()
    if start not in graph.nodes or goal not in graph.nodes:
        calc_ms = (time.perf_counter() - t0) * 1000.0
        return RouteResult([], math.inf, 0, [], 0, "astar", False,
                           calc_time_ms=calc_ms, profile=profile, reason="unknown node")

    goal_node = graph.nodes[goal]

    def h(node_id: str) -> float:
        n = graph.nodes[node_id]
        km = haversine_km(n.lat, n.lon, goal_node.lat, goal_node.lon)
        if profile == "shortest":
            return km
        return (km / AVG_SPEED_KMPH) * 60.0

    g_score = {start: 0.0}
    dist_km = {start: 0.0}
    time_min = {start: 0.0}
    prev: Dict[str, Tuple[str, Edge]] = {}
    visited = set()
    heap = [(h(start), start)]
    explored = 0

    while heap:
        f, u = heapq.heappop(heap)
        if u in visited:
            continue
        visited.add(u)
        explored += 1
        if u == goal:
            break
        for edge in graph.neighbours(u):
            v = edge.to
            if v in visited:
                continue
            cost = edge.effective_cost(profile=profile)
            if math.isinf(cost):
                continue
            tentative_g = g_score[u] + cost
            if tentative_g < g_score.get(v, math.inf):
                g_score[v] = tentative_g
                dist_km[v] = dist_km[u] + edge.distance_km
                time_min[v] = time_min[u] + edge.effective_cost("fastest")
                prev[v] = (u, edge)
                heapq.heappush(heap, (tentative_g + h(v), v))

    calc_ms = (time.perf_counter() - t0) * 1000.0

    if goal not in g_score:
        return RouteResult([], math.inf, 0, [], explored, "astar", False,
                           calc_time_ms=calc_ms, profile=profile, reason="no feasible open-road path")

    path = [goal]
    edges_used = []
    cur = goal
    while cur != start:
        p, edge = prev[cur]
        edges_used.append(edge.road_id)
        path.append(p)
        cur = p
    path.reverse()
    edges_used.reverse()

    coords = to_coordinates(graph, path)
    geojson_feat = to_geojson(graph, path, {
        "start": start, "goal": goal, "distance_km": dist_km[goal],
        "time_min": time_min[goal], "algorithm": "astar", "profile": profile
    })

    return RouteResult(
        path=path,
        total_time_min=time_min[goal],
        total_distance_km=dist_km[goal],
        edges_used=edges_used,
        explored_nodes=explored,
        algorithm="astar",
        found=True,
        calc_time_ms=calc_ms,
        profile=profile,
        coordinates=coords,
        geojson=geojson_feat,
    )


def best_route(graph: Graph, start: str, goal: str, use_astar: bool = True,
               profile: str = "fastest") -> RouteResult:
    """Computes best route using A* or Dijkstra based on profile."""
    return astar(graph, start, goal, profile=profile) if use_astar else dijkstra(graph, start, goal, profile=profile)
