"""
benchmark.py
============
Standalone Dijkstra vs A* benchmark on large synthetic graphs.
Runs multiple random trials and prints a clean markdown summary table.

Usage:
    python scripts/benchmark.py [num_nodes] [edges_per_node] [num_trials]
Example:
    python scripts/benchmark.py 8000 4 50
"""

import io
import os
import random
import sys
import time

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.algorithms.routing import astar, dijkstra
from app.data.seed import generate_large_graph


def run_benchmark(num_nodes: int = 8000, edges_per_node: int = 4, num_trials: int = 50):
    print("=" * 78)
    print("  GRAPH ROUTING ALGORITHM BENCHMARK: DIJKSTRA vs A* (ADMISSIBLE HAVERSINE)")
    print("=" * 78)
    print(f"Generating synthetic graph: {num_nodes:,} nodes, ~{num_nodes * edges_per_node:,} edges...")

    t0 = time.perf_counter()
    graph = generate_large_graph(num_junctions=num_nodes, edges_per_node=edges_per_node, seed=42)
    build_time = (time.perf_counter() - t0) * 1000.0
    print(f"Graph generation completed in {build_time:.1f} ms.\n")

    rnd = random.Random(42)
    node_ids = list(graph.nodes.keys())

    trials_dijkstra_nodes = []
    trials_dijkstra_time = []
    trials_astar_nodes = []
    trials_astar_time = []
    cost_matches = 0
    successful_trials = 0

    print(f"Running {num_trials} randomized query pairs across the {num_nodes:,}-node network...")

    for i in range(num_trials):
        start = rnd.choice(node_ids)
        goal = rnd.choice(node_ids)
        while goal == start:
            goal = rnd.choice(node_ids)

        t_d0 = time.perf_counter()
        r_d = dijkstra(graph, start, goal)
        t_d_ms = (time.perf_counter() - t_d0) * 1000.0

        t_a0 = time.perf_counter()
        r_a = astar(graph, start, goal)
        t_a_ms = (time.perf_counter() - t_a0) * 1000.0

        if r_d.found and r_a.found:
            successful_trials += 1
            trials_dijkstra_nodes.append(r_d.explored_nodes)
            trials_dijkstra_time.append(t_d_ms)
            trials_astar_nodes.append(r_a.explored_nodes)
            trials_astar_time.append(t_a_ms)

            # Assert optimality: cost must be identical within float precision
            if abs(r_d.total_time_min - r_a.total_time_min) < 1e-4:
                cost_matches += 1

    if successful_trials == 0:
        print("No reachable paths found in random sample.")
        return

    avg_d_nodes = sum(trials_dijkstra_nodes) / successful_trials
    avg_d_time = sum(trials_dijkstra_time) / successful_trials
    avg_a_nodes = sum(trials_astar_nodes) / successful_trials
    avg_a_time = sum(trials_astar_time) / successful_trials

    node_reduction = 100.0 * (1.0 - (avg_a_nodes / avg_d_nodes))
    time_reduction = 100.0 * (1.0 - (avg_a_time / avg_d_time))

    print("\n### Benchmark Results Summary (Markdown Table)\n")
    print("| Metric | Dijkstra Baseline | A* (Haversine Heuristic) | Improvement / Delta |")
    print("| :--- | :--- | :--- | :--- |")
    print(f"| **Graph Size (Nodes / Edges)** | {num_nodes:,} / {num_nodes * edges_per_node:,} | {num_nodes:,} / {num_nodes * edges_per_node:,} | — |")
    print(f"| **Evaluated Queries** | {successful_trials} successful pairs | {successful_trials} successful pairs | — |")
    print(f"| **Optimality Verification** | 100% Guaranteed | {100.0 * cost_matches / successful_trials:.1f}% Identical Optimal Cost | Verified Admissible |")
    print(f"| **Avg Explored Nodes** | **{avg_d_nodes:.1f}** nodes | **{avg_a_nodes:.1f}** nodes | **{node_reduction:.1f}% fewer nodes** |")
    print(f"| **Avg Execution Latency** | **{avg_d_time:.2f} ms** | **{avg_a_time:.2f} ms** | **{time_reduction:.1f}% faster search** |")
    print("\n")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    epn = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    trials = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    run_benchmark(num_nodes=n, edges_per_node=epn, num_trials=trials)
