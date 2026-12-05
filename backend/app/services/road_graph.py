"""Road-network router (DEMO).

Builds a graph from the synthetic street network (city_objects.geojson) and
computes shortest paths with Dijkstra — units travel along streets like in a
taxi app, not across the city in a straight line.

The street grid lines cross each other, but their vertices do NOT coincide
(the lines are independently jittered), so the graph builder computes the
intersections analytically and splits the lines there. That is what makes the
network one connected graph.

The river is a natural barrier: the generator clips non-bridged roads at the
water, so the graph simply contains no edges across the river except where a
bridged avenue crosses it.

If no road path exists, the caller falls back to a straight-line demo route
(the method is always reported to the UI).
"""
from __future__ import annotations

import heapq
import json
import logging
import math
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger("skynet.road_graph")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ROAD_KINDS = ("street", "main_avenue")
# node identity: 1e-5 deg ~= 0.8 m
Q = 1e-5
# turn below which a vertex is dropped during simplification (deg/deg)
_MIN_TURN = 0.02
# demo speed model (m/s) by road class: avenues are faster than side streets
_EDGE_SPEEDS = {"main_avenue": 13.9, "street": 8.33, "bridge": 8.33}
DEFAULT_SPEED = 8.33
# OPTIMAL mode: cost = travel_time + OPTIMAL_KM_PENALTY_SEC * distance_km + restriction_penalty
OPTIMAL_KM_PENALTY_SEC = 60.0
CLOSURE_PENALTY_SEC = 1e9
RESTRICTION_PENALTY_SEC = 45.0
ROUTE_MODES = ("fastest", "shortest", "optimal")


def _edge_cost(w: float, speed: float, mode: str, restricted: bool = False) -> float:
    """Edge cost for a routing mode: time (s), distance (m), and penalties."""
    t = w / speed if speed > 0 else w / DEFAULT_SPEED
    penalty = RESTRICTION_PENALTY_SEC if restricted else 0.0
    if mode == "fastest":
        return t + penalty
    if mode == "shortest":
        return w + penalty
    return t + OPTIMAL_KM_PENALTY_SEC * (w / 1000.0) + penalty


def _canon(a: tuple, b: tuple) -> tuple:
    return (a, b) if a <= b else (b, a)


def _hav(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _key(lng: float, lat: float) -> tuple[float, float]:
    return (round(lng / Q) * Q, round(lat / Q) * Q)


# ---------------------------------------------------------------- graph
@lru_cache(maxsize=1)
def _build_graph():
    """Build the road graph. Returns (nodes, adjacency, edges).

    The street data is real OSM geometry: ways already share vertices at
    intersections, so the graph is built directly from line vertices.
    Vertices within MERGE_M metres are merged to bridge the small gaps where
    two ways do not share a node (dual carriageways, one-way pairs, ...).

    adjacency: key -> [(key, weight_m, speed_mps)]
    edges: canon(a,b) -> (weight_m, speed_mps)
    """
    path = DATA_DIR / "city_objects.geojson"
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    lines: list[list[tuple[float, float]]] = []
    line_kind: list[str] = []
    for feat in data.get("features", []):
        if feat.get("properties", {}).get("kind") not in ROAD_KINDS:
            continue
        geom = feat.get("geometry", {})
        if geom.get("type") == "LineString" and len(geom.get("coordinates", [])) >= 2:
            lines.append([tuple(c) for c in geom["coordinates"]])
            line_kind.append(feat["properties"]["kind"])

    # 1) collect keyed vertices
    raw: dict[tuple[float, float], tuple[float, float]] = {}
    for L in lines:
        for pt in L:
            raw.setdefault(_key(pt[0], pt[1]), pt)

    # 2) merge nearby nodes (spatial hash + union-find)
    MERGE_M = 3.0
    HASH_CELL = 1e-4  # ~8 m
    grid: dict[tuple[int, int], list] = {}
    for k, pt in raw.items():
        grid.setdefault((int(pt[0] / HASH_CELL), int(pt[1] / HASH_CELL)), []).append(k)
    parent = {k: k for k in raw}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for k, pt in raw.items():
        lng, lat = pt
        cx, cy = int(lng / HASH_CELL), int(lat / HASH_CELL)
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for k2 in grid.get((gx, gy), ()):
                    if k2 <= k:
                        continue
                    p2 = raw[k2]
                    d = math.hypot(
                        (lng - p2[0]) * 111320.0 * math.cos(math.radians(lat)),
                        (lat - p2[1]) * 111320.0,
                    )
                    if d <= MERGE_M:
                        union(k, k2)

    # 3) build nodes/edges from the line vertices
    nodes: set[tuple[float, float]] = set()
    edges: dict[tuple[tuple, tuple], tuple[float, float]] = {}
    for L, kind in zip(lines, line_kind):
        speed = _EDGE_SPEEDS.get(kind, DEFAULT_SPEED)
        prev_k, prev_p = None, None
        for pt in L:
            k = find(_key(pt[0], pt[1]))
            nodes.add(k)
            if prev_k is not None and k != prev_k:
                w = _hav(prev_p[1], prev_p[0], pt[1], pt[0])
                if w > 1.0:  # skip degenerate slivers
                    ek = (prev_k, k) if prev_k <= k else (k, prev_k)
                    if ek not in edges or w < edges[ek][0]:
                        edges[ek] = (w, speed)
            prev_k, prev_p = k, pt

    adjacency: dict[tuple, list[tuple[tuple, float, float]]] = {nn: [] for nn in nodes}
    for (a, b), (w, s) in edges.items():
        adjacency[a].append((b, w, s))
        adjacency[b].append((a, w, s))

    logger.info("road graph: %d nodes, %d edges (lines=%d)", len(nodes), len(edges), len(lines))
    return nodes, adjacency, edges

def _graph():
    """Back-compat accessor: (nodes, adjacency)."""
    nodes, adjacency, _edges = _build_graph()
    return nodes, adjacency


def _edges():
    _nodes, adjacency = _graph()
    out, seen = [], set()
    for a, lst in adjacency.items():
        for b, w, s in lst:
            ek = _canon(a, b)
            if ek in seen:
                continue
            seen.add(ek)
            out.append((a, b, w, s))
    return out


# ---------------------------------------------------------------- routing
def _snap(lng: float, lat: float) -> dict:
    """Project a point onto the nearest road (node or virtual node)."""
    nodes, _adj = _graph()
    best_key, best_d = None, None
    for k in nodes:
        d = _hav(lat, lng, k[1], k[0])
        if best_d is None or d < best_d:
            best_key, best_d = k, d
    if best_d is not None and best_d <= 30.0:
        return {"kind": "node", "key": best_key}

    best = None  # (d, a, b, t)
    for a, b, _w, _s in _edges():
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((lng - ax) * dx + (lat - ay) * dy) / L2))
        vlng = ax + dx * t
        vlat = ay + dy * t
        d = _hav(lat, lng, vlat, vlng)
        if best is None or d < best[0]:
            best = (d, a, b, t)
    if best is None:
        return {"kind": "node", "key": best_key}
    _d, a, b, t = best
    vlng = a[0] + (b[0] - a[0]) * t
    vlat = a[1] + (b[1] - a[1]) * t
    return {
        "kind": "virtual",
        "point": (vlat, vlng),
        "links": [
            (a, _hav(vlat, vlng, a[1], a[0])),
            (b, _hav(vlat, vlng, b[1], b[0])),
        ],
    }


def _dijkstra_from(start: dict, mode: str = "optimal", blocked: frozenset = frozenset()):
    _nodes, adjacency = _graph()
    dist: dict = {}
    tdist: dict = {}
    prev: dict = {}
    pq: list = []
    if start["kind"] == "node":
        dist[start["key"]] = 0.0
        tdist[start["key"]] = 0.0
        pq.append((0.0, start["key"]))
    else:
        for k, w in start["links"]:
            c = _edge_cost(w, DEFAULT_SPEED, mode)
            dist[k] = c
            tdist[k] = w / DEFAULT_SPEED
            prev[k] = None
            pq.append((c, k))
    heapq.heapify(pq)
    done: set = set()
    while pq:
        d, u = heapq.heappop(pq)
        if u in done:
            continue
        done.add(u)
        for v, w, s in adjacency.get(u, ()):
            if _canon(u, v) in blocked:
                continue
            c = _edge_cost(w, s, mode)
            nd = d + c
            if nd + 1e-9 < dist.get(v, math.inf):
                dist[v] = nd
                tdist[v] = tdist[u] + (w / s if s > 0 else w / DEFAULT_SPEED)
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    return dist, prev, tdist


def _path_to(dist: dict, prev: dict, target: dict, tdist: dict, mode: str = "optimal"):
    if target["kind"] == "node":
        if target["key"] not in dist:
            return None
        d, keys = dist[target["key"]], [target["key"]]
        t = tdist.get(target["key"], 0.0)
    else:
        best = None
        for k, w in target["links"]:
            c = _edge_cost(w, DEFAULT_SPEED, mode)
            if k in dist and (best is None or dist[k] + c < best[0]):
                best = (dist[k] + c, k, w)
        if best is None:
            return None
        d, cur, w_link = best
        keys = [cur]
        t = tdist.get(cur, 0.0) + w_link / DEFAULT_SPEED
    while keys[-1] in prev and prev[keys[-1]] is not None:
        keys.append(prev[keys[-1]])
    keys.reverse()
    return d, keys, t


def _pts_from(s: dict, e: dict, keys: list) -> list:
    pts: list = []
    if s["kind"] == "virtual":
        pts.append(s["point"])
    for k in keys:
        pts.append((k[1], k[0]))
    if e["kind"] == "virtual":
        pts.append(e["point"])
    return pts


def _simplify(pts: list) -> list:
    """Drop vertices with a negligible TURN angle (vectors p0->p1 and p1->p2)."""
    if len(pts) <= 2:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        (la1, ln1), (la2, ln2), (la3, ln3) = pts[i - 1], pts[i], pts[i + 1]
        u = (ln2 - ln1, la2 - la1)  # p1 - p0 (lng, lat)
        v = (ln3 - ln2, la3 - la2)  # p2 - p1
        cr = abs(u[0] * v[1] - u[1] * v[0])
        d = (math.hypot(*u) * math.hypot(*v))
        if d > 1e-9 and cr / d < _MIN_TURN:
            continue
        out.append(pts[i])
    out.append(pts[-1])
    return out


def route_on_roads(
    start: tuple[float, float],
    end: tuple[float, float],
    mode: str = "optimal",
    blocked: frozenset = frozenset(),
) -> list[list[float]] | None:
    """start/end: (lat, lng). Returns [[lat, lng], ...] along roads, or None.

    mode: fastest (min time) | shortest (min distance) | optimal (balanced).
    blocked: canonical edge keys (node, node) that must not be used (closures).
    """
    s = _snap(start[1], start[0])
    e = _snap(end[1], end[0])
    dist, prev, tdist = _dijkstra_from(s, mode=mode, blocked=blocked)
    res = _path_to(dist, prev, e, tdist, mode=mode)
    if res is None:
        return None
    _d, keys, _t = res
    pts = _pts_from(s, e, keys)
    pts = _simplify(pts)
    if len(pts) < 2:
        return None
    return [[round(lat, 6), round(lng, 6)] for lat, lng in pts]


def _path_dist_m(keys: list) -> float:
    return sum(_hav(k1[1], k1[0], k2[1], k2[0]) for k1, k2 in zip(keys, keys[1:]))


def route_options(
    start: tuple[float, float],
    end: tuple[float, float],
    blocked: frozenset = frozenset(),
    max_alt: int = 2,
) -> list[dict]:
    """Route options for the dispatcher: fastest / shortest / optimal plus
    alternatives around the recommended one. Each option:
    {label, mode, points, distance_m, time_sec, recommended}."""
    s = _snap(start[1], start[0])
    e = _snap(end[1], end[0])
    chosen: list[tuple] = []  # (mode, keys, time_sec, dist_m)
    seen: set = set()
    for mode in ROUTE_MODES:
        dist, prev, tdist = _dijkstra_from(s, mode=mode, blocked=blocked)
        res = _path_to(dist, prev, e, tdist, mode=mode)
        if res is None:
            continue
        _d, keys, t = res
        sig = tuple(keys)
        if not keys or sig in seen:
            continue
        seen.add(sig)
        chosen.append((mode, keys, t, _path_dist_m(keys)))
    if not chosen:
        return []
    rec_idx = next((i for i, (m, *_r) in enumerate(chosen) if m == "optimal"), 0)
    _rec_mode, rec_keys, _rec_t, _rec_d = chosen[rec_idx]
    # alternatives: re-route with the recommended path's edges removed
    extra = set(blocked)
    extra.update(_canon(a, b) for a, b in zip(rec_keys, rec_keys[1:]))
    for alt in range(max_alt):
        dist, prev, tdist = _dijkstra_from(s, mode="fastest", blocked=frozenset(extra))
        res = _path_to(dist, prev, e, tdist, mode="fastest")
        if res is None:
            break
        _d, keys, t = res
        sig = tuple(keys)
        if not keys or sig in seen:
            break
        seen.add(sig)
        extra.update(_canon(a, b) for a, b in zip(keys, keys[1:]))
        chosen.append((f"alternative_{alt + 1}", keys, t, _path_dist_m(keys)))
    out: list[dict] = []
    rec_label_mode = chosen[rec_idx][0]
    has_closures = len(blocked) > 0
    for i, (mode, keys, t, dm) in enumerate(chosen):
        pts = _simplify(_pts_from(s, e, keys))
        if len(pts) < 2:
            continue
        cost_val = t if mode == "fastest" else (dm if mode == "shortest" else t + OPTIMAL_KM_PENALTY_SEC * (dm / 1000.0))
        out.append(
            {
                "label": chr(ord("A") + i),
                "mode": mode,
                "points": [[round(lat, 6), round(lng, 6)] for lat, lng in pts],
                "distance_m": round(dm, 1),
                "time_sec": round(t, 1),
                "eta_real_sec": round(t, 1),
                "cost": round(cost_val, 1),
                "has_restrictions": has_closures,
                "routing_provider": "road_network_blocked" if has_closures else "road_network_demo",
                "recommended": mode == rec_label_mode,
            }
        )
    return out


def point_to_segment_m(lng: float, lat: float, a: tuple, b: tuple) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((lng - ax) * dx + (lat - ay) * dy) / L2))
    vlng = ax + dx * t
    vlat = ay + dy * t
    return _hav(lat, lng, vlat, vlng)


def edges_near(lng: float, lat: float, radius_m: float) -> list[tuple]:
    """Road edges within radius_m of the point: [(a, b, weight_m, speed_mps)]."""
    _nodes, _adj, edges = _build_graph()
    out = []
    for (a, b), (w, s) in edges.items():
        if point_to_segment_m(lng, lat, a, b) <= radius_m:
            out.append((a, b, w, s))
    return out
