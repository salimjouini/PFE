"""Simulated store graph. All edge lengths are assumptions, not measurements."""
from heapq import heappop, heappush
import re

START_NODE = "B1-N"
STORAGE_PRIORITY = {"AMBIENT": 0, "FRIDGE": 1, "FROZEN": 2}


def build_graph():
    graph = {}

    def edge(a, b, length):
        graph.setdefault(a, {})[b] = length
        graph.setdefault(b, {})[a] = length

    for i in range(1, 13):
        aisle = f"B{i}"
        nodes = [f"{aisle}-N"] + [f"{aisle}-{s}" for s in range(1, 6)] + [f"{aisle}-S"]
        for a, b in zip(nodes, nodes[1:]):
            edge(a, b, 2)
        if i > 1:
            for end in ("N", "S"):
                edge(f"B{i-1}-{end}", f"{aisle}-{end}", 4)
    return graph


GRAPH = build_graph()


def node_for(product):
    aisle = product["aisle"]
    section = product.get("section")
    node = f"{aisle}-{section}" if section is not None else ""
    if node in GRAPH:
        return node
    entrance = f"{aisle}-N"
    if entrance not in GRAPH:
        raise ValueError(f"Aisle outside simulated map: {aisle}")
    return entrance


def dijkstra(start):
    distances, previous = {start: 0}, {}
    heap = [(0, start)]
    while heap:
        distance, node = heappop(heap)
        if distance != distances[node]:
            continue
        for neighbour, length in GRAPH[node].items():
            candidate = distance + length
            if candidate < distances.get(neighbour, float("inf")):
                distances[neighbour] = candidate
                previous[neighbour] = node
                heappush(heap, (candidate, neighbour))
    return distances, previous


def route_to(start, end, distances, previous):
    path = [end]
    while path[-1] != start:
        path.append(previous[path[-1]])
    return {"distance_m": distances[end], "route_nodes": path[::-1]}


def select_next(items, current_node=START_NODE):
    pending = [item for item in items if item["pick_status"] == "PENDING"]
    if not pending:
        return None
    distances, previous = dijkstra(current_node)
    # A replacement belongs to the same unresolved line. Finish trying that
    # line before nearest-neighbour may choose a different one.
    active = next((p for p in pending if (p.get("active_substitute") or p.get("picked_units", 0) > 0)), None)
    item = active or min(pending, key=lambda p: (
        STORAGE_PRIORITY[p["storage_type"]], distances[node_for(p)], p["line_id"]))
    target = item.get("active_substitute") or item
    return {**item, "remaining_quantity": item["quantity"] - item.get("picked_units", 0),
            **route_to(current_node, node_for(target), distances, previous)}


def token_set(name):
    return set(re.findall(r"[a-z]+|\d+", name.lower())) - {"g", "kg", "ml", "l", "pack"}


def rank_substitutes(original, candidates, limit=3, current_node=None, excluded_ids=()):
    """Same category and cold-chain group; lexical similarity, then distance."""
    names = token_set(original["product_name"])
    current_node = current_node or node_for(original)
    distances, previous = dijkstra(current_node)
    matches = []
    for candidate in candidates:
        if (candidate["product_id"] in excluded_ids
                or candidate["product_id"] == original["product_id"]
                or candidate["category"] != original["category"]
                or candidate["storage_type"] != original["storage_type"]):
            continue
        stock = candidate.get("stock_quantity")
        if stock is not None and int(stock) < original["quantity"]:
            continue
        tokens = token_set(candidate["product_name"])
        similarity = len(names & tokens) / max(1, len(names | tokens))
        route = route_to(current_node, node_for(candidate), distances, previous)
        matches.append(((-similarity, route["distance_m"], candidate["product_id"]),
                        {**candidate, **route, "quantity": original["quantity"]}))
    return [product for _, product in sorted(matches, key=lambda pair: pair[0])[:limit]]


