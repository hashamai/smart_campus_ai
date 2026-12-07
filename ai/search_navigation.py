"""Campus edges transcribed from the user-supplied diagram; crossings are not nodes."""

from collections import deque
import heapq
import math

COORDINATES = {
    "Main Gate": (0, 4), "Bus Stop": (0, 1), "Parking": (2, 4),
    "Medical Center": (1, 1), "Hostel": (2, 0), "Cafeteria": (4, 1),
    "Admin Block": (3, 5), "Student Services": (6, 5), "Exam Hall": (8, 5),
    "Library": (6, 2), "Science Block": (7, 1), "AI Lab": (9, 2),
    "Seminar Room": (10, 4),
}
EDGES = [
    ("Main Gate", "Admin Block", 4), ("Main Gate", "Parking", 2),
    ("Main Gate", "Bus Stop", 1), ("Main Gate", "Hostel", 5),
    ("Bus Stop", "Parking", 2), ("Bus Stop", "Medical Center", 2),
    ("Medical Center", "Hostel", 3), ("Hostel", "Cafeteria", 2),
    ("Parking", "Science Block", 3), ("Cafeteria", "Library", 2),
    ("Cafeteria", "Science Block", 3), ("Admin Block", "Student Services", 1),
    ("Admin Block", "Exam Hall", 2), ("Student Services", "Library", 2),
    ("Library", "AI Lab", 3), ("Science Block", "Exam Hall", 3),
    ("Science Block", "Seminar Room", 2), ("Science Block", "AI Lab", 1),
    ("Exam Hall", "Seminar Room", 1),
]


def build_graph():
    # Build an undirected adjacency dictionary from the diagram's edge list.
    # The numbers are abstract route costs, not metres or coordinate distances.
    graph = {location: {} for location in COORDINATES}
    for start, end, cost in EDGES:
        graph[start][end] = cost
        graph[end][start] = cost
    return graph


GRAPH = build_graph()


def bfs(graph, start, destination, statistics=None):
    # Visit nodes in layers to find a route with the fewest edges.
    # Return an empty path when either endpoint is invalid or unreachable.
    if start not in graph or destination not in graph:
        return []
    queue = deque([(start, [start])])
    visited = {start}
    while queue:
        node, path = queue.popleft()
        if statistics is not None:
            statistics["expanded_order"].append(node)
        if node == destination:
            return path
        for neighbor in graph[node]:
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, path + [neighbor]))
    return []


def heuristic_scale(graph, coordinates):
    # Find the smallest cost / geometric-length ratio over all edges.
    # Scaling Euclidean distance by this ratio makes it consistent and admissible.
    ratios = []
    for node, neighbors in graph.items():
        if node not in coordinates:
            return 0.0
        for neighbor, cost in neighbors.items():
            if neighbor not in coordinates:
                return 0.0
            length = math.dist(coordinates[node], coordinates[neighbor])
            if length:
                ratios.append(cost / length)
    return min(ratios, default=0.0)


def cost_search(graph, start, destination, coordinates=None, statistics=None):
    # Use a priority queue ordered by cost plus the optional scaled heuristic.
    # With no coordinates the same algorithm is Uniform Cost Search.
    if start not in graph or destination not in graph:
        return [], None
    coordinates = coordinates or {}
    scale = heuristic_scale(graph, coordinates)
    frontier = [(0.0, 0, start, [start])]
    best = {start: 0}
    while frontier:
        _, cost, node, path = heapq.heappop(frontier)
        if cost != best[node]:
            continue
        if statistics is not None:
            statistics["expanded_order"].append(node)
        if node == destination:
            return path, cost
        for neighbor, edge_cost in graph[node].items():
            new_cost = cost + edge_cost
            if new_cost < best.get(neighbor, math.inf):
                best[neighbor] = new_cost
                estimate = scale * math.dist(coordinates[neighbor], coordinates[destination]) if scale else 0
                heapq.heappush(frontier, (new_cost + estimate, new_cost, neighbor, path + [neighbor]))
    return [], None


def ucs(graph, start, destination):
    # Find a minimum-cost path without using a heuristic.
    # Return both its nodes and its total weight.
    return cost_search(graph, start, destination)


def a_star(graph, start, destination, coordinates=COORDINATES):
    # Find a minimum-cost path using a safe coordinate-based lower bound.
    # Missing coordinates reduce the heuristic to zero.
    return cost_search(graph, start, destination, coordinates)


def navigate(start, destination, route_mode="Weighted", use_heuristic=True, graph=None):
    # Select BFS, A* or UCS according to the request and available map data.
    # Return errors as a result dictionary for the final response layer.
    graph = GRAPH if graph is None else graph
    if start not in graph or destination not in graph:
        return {"success": False, "reason": "Unknown starting location or destination."}
    if route_mode not in ("Weighted", "Unweighted"):
        return {"success": False, "reason": "Unknown route mode."}
    statistics = {"expanded_order": []}
    if route_mode == "Unweighted":
        algorithm = "BFS"
        path = bfs(graph, start, destination, statistics)
        cost = len(path) - 1 if path else None
        unit = "steps"
    else:
        use_astar = use_heuristic and heuristic_scale(graph, COORDINATES) > 0
        algorithm = "A*" if use_astar else "UCS"
        path, cost = cost_search(graph, start, destination, COORDINATES if use_astar else None, statistics)
        unit = "cost units"
    return {"success": bool(path), "algorithm": algorithm, "path": path,
            "cost": cost, "unit": unit,
            "weighted_cost": sum(graph[a][b] for a, b in zip(path, path[1:])) if path else None,
            "hops": len(path) - 1 if path else None,
            "nodes_expanded": len(statistics["expanded_order"]),
            "expanded_order": statistics["expanded_order"],
            "reason": "Route found." if path else "No route is available."}


def compare_algorithms(start, destination):
    # Run all three algorithms only when the user requests a comparison.
    # Ordinary navigation still executes just its selected search algorithm.
    return [navigate(start, destination, "Unweighted"),
            navigate(start, destination, "Weighted", False),
            navigate(start, destination, "Weighted", True)]
