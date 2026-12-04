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
# OPTIMAL mode: cost = travel_time + OPTIMAL_KM_PENALTY_SEC * distance_km
OPTIMAL_KM_PENALTY_SEC = 60.0
ROUTE_MODES = ("fastest", "shortest", "optimal")


def _edge_cost(w: float, speed: float, mode: str) -> float:
    """Edge cost for a routing mode: time (s) or distance (m) based."""
    t = w / speed if speed > 0 else w / DEFAULT_SPEED
    if mode == "fastest":
        return t
    if mode == "shortest":
        return w
    return t + OPTIMAL_KM_PENALTY_SEC * (w / 1000.0)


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


# ---------------------------------------------------------------- geometry
def _is_vert(L) -> bool:
    return abs(L[-1][1] - L[0][1]) > abs(L[-1][0] - L[0][0]) * 2.0


def _is_hor(L) -> bool:
    return abs(L[-1][0] - L[0][0]) > abs(L[-1][1] - L[0][1]) * 2.0


def _param_lat(L, lat):
    """On a near-vertical line: (param, lng) at given lat, or None."""
    for k in range(len(L) - 1):
        (x1, y1), (x2, y2) = L[k], L[k + 1]
        lo, hi = min(y1, y2), max(y1, y2)
        if lo <= lat <= hi and hi - lo > 1e-9:
            t = (lat - y1) / (y2 - y1)
            return k + t, x1 + (x2 - x1) * t
    return None


def _param_lng(L, lng):
    """On a near-horizontal line: (param, lat) at given lng, or None."""
    for k in range(len(L) - 1):
        (x1, y1), (x2, y2) = L[k], L[k + 1]
        lo, hi = min(x1, x2), max(x1, x2)
        if lo <= lng <= hi and hi - lo > 1e-9:
            t = (lng - x1) / (x2 - x1)
            return k + t, y1 + (y2 - y1) * t
    return None


def _segseg(p1, p2, p3, p4):
    """Generic segment intersection point or None."""
    def ccw(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 1 if v > 0 else (-1 if v < 0 else 0)
    if ccw(p1, p3, p4) != ccw(p2, p3, p4) and ccw(p1, p2, p3) != ccw(p1, p2, p4):
        d1 = (p4[0] - p3[0]) * (p1[1] - p3[1]) - (p4[1] - p3[1]) * (p1[0] - p3[0])
        d2 = (p4[0] - p3[0]) * (p2[1] - p3[1]) - (p4[1] - p3[1]) * (p2[0] - p3[0])
        if abs(d1 - d2) > 1e-15:
            t = d1 / (d1 - d2)
            if -1e-9 <= t <= 1 + 1e-9:
                return (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)
    return None


# ---------------------------------------------------------------- graph
@lru_cache(maxsize=1)
def _build_graph():
    """Build the road graph. Returns (nodes, adjacency, edges).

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

    n = len(lines)
    vert = [i for i in range(n) if _is_vert(lines[i])]
    hor = [i for i in range(n) if _is_hor(lines[i])]
    other = [i for i in range(n) if i not in set(vert) and i not in set(hor)]

    # extras[i] = list of (param, (lng, lat))
    extras: list[list[tuple[float, tuple[float, float]]]] = [[] for _ in range(n)]
    seen: set[tuple] = set()

    def add_cross(i: int, pi: float, p, j: int, pj: float):
        k1 = (i, round(p[0], 4), round(p[1], 4))
        if k1 not in seen:
            seen.add(k1)
            extras[i].append((pi, p))
        k2 = (j, round(p[0], 4), round(p[1], 4))
        if k2 not in seen:
            seen.add(k2)
            extras[j].append((pj, p))

    # 1) vertical x horizontal
    for iv in vert:
        V = lines[iv]
        lng_v = sum(p[0] for p in V) / len(V)
        vmin = min(p[1] for p in V)
        vmax = max(p[1] for p in V)
        for jh in hor:
            H = lines[jh]
            for k in range(len(H) - 1):
                (x1, y1), (x2, y2) = H[k], H[k + 1]
                if x2 == x1 or not (min(x1, x2) <= lng_v <= max(x1, x2)):
                    continue
                t = (lng_v - x1) / (x2 - x1)
                lat_h = y1 + (y2 - y1) * t
                if not (vmin <= lat_h <= vmax):
                    continue
                rv = _param_lat(V, lat_h)
                if rv is None:
                    continue
                pv, lng_v2 = rv
                add_cross(iv, pv, ((lng_v + lng_v2) / 2.0, lat_h), jh, k + t)

    # 2) avenues (other) vs verticals / horizontals
    for io in other:
        A = lines[io]
        alng_lo = min(p[0] for p in A)
        alng_hi = max(p[0] for p in A)
        alat_lo = min(p[1] for p in A)
        alat_hi = max(p[1] for p in A)
        for iv in vert:
            V = lines[iv]
            lng_v = sum(p[0] for p in V) / len(V)
            if not (alng_lo <= lng_v <= alng_hi):
                continue
            for k in range(len(A) - 1):
                (x1, y1), (x2, y2) = A[k], A[k + 1]
                if x2 == x1 or not (min(x1, x2) <= lng_v <= max(x1, x2)):
                    continue
                t = (lng_v - x1) / (x2 - x1)
                lat_a = y1 + (y2 - y1) * t
                rv = _param_lat(V, lat_a)
                if rv is None:
                    continue
                pv, lng_v2 = rv
                add_cross(io, k + t, ((lng_v + lng_v2) / 2.0, lat_a), iv, pv)
        for jh in hor:
            H = lines[jh]
            lat_h = sum(p[1] for p in H) / len(H)
            if not (alat_lo <= lat_h <= alat_hi):
                continue
            for k in range(len(A) - 1):
                (x1, y1), (x2, y2) = A[k], A[k + 1]
                lo, hi = min(y1, y2), max(y1, y2)
                if hi == lo or not (lo <= lat_h <= hi):
                    continue
                t = (lat_h - y1) / (y2 - y1)
                lng_a = x1 + (x2 - x1) * t
                rh = _param_lng(H, lng_a)
                if rh is None:
                    continue
                ph, lat_h2 = rh
                add_cross(io, k + t, (lng_a, (lat_h + lat_h2) / 2.0), jh, ph)

    # 3) avenue x avenue (generic)
    for a in range(len(other)):
        for b in range(a + 1, len(other)):
            A, B = lines[other[a]], lines[other[b]]
            for ka in range(len(A) - 1):
                for kb in range(len(B) - 1):
                    p = _segseg(A[ka], A[ka + 1], B[kb], B[kb + 1])
                    if p:
                        def _t(pt, s1, s2):
                            dx, dy = s2[0] - s1[0], s2[1] - s1[1]
                            L2 = dx * dx + dy * dy
                            if L2 == 0:
                                return 0.0
                            return max(0.0, min(1.0, ((pt[0] - s1[0]) * dx + (pt[1] - s1[1]) * dy) / L2))
                        add_cross(other[a], ka + _t(p, A[ka], A[ka + 1]), p, other[b], kb + _t(p, B[kb], B[kb + 1]))

    # 4) build nodes/edges from the split lines
    nodes: set[tuple[float, float]] = set()
    edges: dict[tuple[tuple, tuple], tuple[float, float]] = {}
    for i, L in enumerate(lines):
        pts = [(0.0, L[0])] + list(extras[i]) + [(float(len(L) - 1), L[-1])]
        pts.sort(key=lambda x: x[0])
        dedup: list[tuple[float, float]] = []
        for _p, q in pts:
            if not dedup or abs(dedup[-1][0] - q[0]) > 5e-6 or abs(dedup[-1][1] - q[1]) > 5e-6:
                dedup.append(q)
        speed = _EDGE_SPEEDS.get(line_kind[i], DEFAULT_SPEED)
        for (x1, y1), (x2, y2) in zip(dedup, dedup[1:]):
            a, b = _key(x1, y1), _key(x2, y2)
            if a == b:
                continue
            nodes.add(a)
            nodes.add(b)
            w = _hav(y1, x1, y2, x2)
            ek = (a, b) if a <= b else (b, a)
            if ek not in edges or w < edges[ek][0]:
                edges[ek] = (w, speed)

    adjacency: dict[tuple, list[tuple[tuple, float, float]]] = {nn: [] for nn in nodes}
    for (a, b), (w, s) in edges.items():
        adjacency[a].append((b, w, s))
        adjacency[b].append((a, w, s))

    logger.info("road graph: %d nodes, %d edges (lines=%d)", len(nodes), len(edges), n)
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
    for i, (mode, keys, t, dm) in enumerate(chosen):
        pts = _simplify(_pts_from(s, e, keys))
        if len(pts) < 2:
            continue
        out.append(
            {
                "label": chr(ord("A") + i),
                "mode": mode,
                "points": [[round(lat, 6), round(lng, 6)] for lat, lng in pts],
                "distance_m": round(dm, 1),
                "time_sec": round(t, 1),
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
