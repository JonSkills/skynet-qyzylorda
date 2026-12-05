"""GIS Engine — city objects, distances, routing.

Routing:
  * OSRM (if OSRM_URL configured & reachable) -> real road network geometry.
  * Fallback: straight-line (haversine) with an optional demo detour when a
    segment is blocked. Route method is always reported to the UI.
Geocoding: intentionally absent (MVP). Coordinates come only from explicit
user picks on the map or from prepared scenario points (DEMO data).
"""
import json
import logging
import math
from functools import lru_cache
from pathlib import Path

import httpx

from ..config import settings

logger = logging.getLogger("skynet.gis")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Qyzylorda city centre — OSM place=city node (Nominatim)
CITY_CENTER = (44.8427, 65.5036)  # (lat, lng)
CITY_ZOOM = 13


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@lru_cache
def load_city_objects() -> dict:
    """Load city digital-twin GeoJSON (roads/water/districts/objects)."""
    path = DATA_DIR / "city_objects.geojson"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def city_objects_for_api() -> dict:
    data = load_city_objects()
    return {
        "center": list(CITY_CENTER),
        "zoom": CITY_ZOOM,
        "geojson": data,
        "sources": data.get("metadata", {}).get("sources", {}),
    }


def _lerp_route(a: tuple[float, float], b: tuple[float, float]) -> list[list[float]]:
    """Straight line, densified for smooth marker movement."""
    dist = haversine_m(a[0], a[1], b[0], b[1])
    steps = max(4, min(40, int(dist / 150)))
    pts = []
    for i in range(steps + 1):
        t = i / steps
        pts.append([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t])
    return pts


def _detour_route(a: tuple[float, float], b: tuple[float, float]) -> list[list[float]]:
    """Demo detour: route bent sideways (simulates a blocked street)."""
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    # perpendicular offset ~0.004 deg
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1e-9
    off = 0.0045
    px, py = -dy / length * off, dx / length * off
    via = (mid[0] + px, mid[1] + py)
    return _lerp_route(a, via) + _lerp_route(via, b)[1:]


async def fetch_osrm_route(
    a: tuple[float, float], b: tuple[float, float], alternatives: bool = False
) -> list[dict] | None:
    """Try OSRM; return list of {points, distance_m, duration_sec} or None on failure.

    Rejects degenerate results (route much shorter than the straight line —
    happens when the OSRM server cannot actually serve this region).
    """
    url = settings.osrm_url
    if not url:
        return None
    try:
        coord = f"{a[1]},{a[0]};{b[1]},{b[0]}"
        alt_flag = "true" if alternatives else "false"
        async with httpx.AsyncClient(timeout=settings.osrm_timeout_sec) as client:
            r = await client.get(
                f"{url.rstrip('/')}/route/v1/driving/{coord}?overview=full&geometries=geojson&alternatives={alt_flag}&steps=true"
            )
            r.raise_for_status()
            data = r.json()
            if data.get("code") != "Ok" or not data.get("routes"):
                return None
            straight_m = haversine_m(a[0], a[1], b[0], b[1])
            parsed: list[dict] = []
            for rt in data["routes"]:
                g = rt.get("geometry", {}).get("coordinates", [])
                if len(g) < 2:
                    continue
                route_m = rt.get("distance", 0.0)
                if straight_m > 0 and route_m < straight_m * 0.7:
                    logger.info("OSRM route rejected (degenerate: %.0fm vs straight %.0fm)", route_m, straight_m)
                    continue
                parsed.append(
                    {
                        "points": [[c[1], c[0]] for c in g],
                        "distance_m": float(route_m or _route_distance([[c[1], c[0]] for c in g])),
                        "duration_sec": float(rt.get("duration", 0.0)),
                    }
                )
            return parsed or None
    except Exception as exc:  # noqa: BLE001
        logger.info("OSRM unavailable (%s) — using road_graph / fallback", exc.__class__.__name__)
        return None


async def build_route(
    a: tuple[float, float],
    b: tuple[float, float],
    blocked: bool = False,
    mode: str = "optimal",
    blocked_edges: frozenset = frozenset(),
) -> dict:
    """Build a route. Returns {points, distance_m, duration_sec, method, mode}.

    Priority:
      1. OSRM (if configured AND no dynamic road closures are active) -> real road geometry.
      2. Local road_graph (Dijkstra over the Qyzylorda street network, supports modes & closures).
      3. Straight-line / detour fallback (explicitly marked as straight_demo, never called road route).
    """
    if not blocked_edges and not blocked:
        osrm_routes = await fetch_osrm_route(a, b, alternatives=False)
        if osrm_routes:
            r0 = osrm_routes[0]
            return {
                "points": r0["points"],
                "distance_m": r0["distance_m"],
                "duration_sec": r0["duration_sec"],
                "method": "osrm",
                "mode": mode,
            }
    try:
        from .road_graph import route_on_roads, _EDGE_SPEEDS, DEFAULT_SPEED

        road_pts = route_on_roads(a, b, mode=mode, blocked=blocked_edges)
    except Exception as exc:  # noqa: BLE001
        logger.warning("road graph routing failed: %s", exc)
        road_pts = None
    if road_pts is not None and len(road_pts) >= 2:
        dist_m = _route_distance(road_pts)
        method = "road_network_blocked" if (blocked_edges or blocked) else "road_network_demo"
        return {
            "points": road_pts,
            "distance_m": dist_m,
            "duration_sec": round(dist_m / (settings.base_unit_speed_kmh / 3.6), 1),
            "method": method,
            "mode": mode,
        }
    if blocked:
        points = _detour_route(a, b)
        method = "straight_demo_detour"
    else:
        points = _lerp_route(a, b)
        method = "straight_demo"
    dist_m = _route_distance(points)
    return {
        "points": points,
        "distance_m": dist_m,
        "duration_sec": round(dist_m / (settings.base_unit_speed_kmh / 3.6), 1),
        "method": method,
        "mode": mode,
    }


async def compare_routes(
    a: tuple[float, float],
    b: tuple[float, float],
    blocked_edges: frozenset = frozenset(),
    unit_speed_kmh: float | None = None,
    sim_speed: int = 1,
) -> list[dict]:
    """Compare route alternatives between two coordinates (OSRM if unblocked & configured, else road_graph)."""
    spd_mps = (unit_speed_kmh or settings.base_unit_speed_kmh) / 3.6
    if not blocked_edges:
        osrm_routes = await fetch_osrm_route(a, b, alternatives=True)
        if osrm_routes:
            out = []
            for idx, r in enumerate(osrm_routes[:3]):
                t_real = r["duration_sec"] or (r["distance_m"] / spd_mps)
                out.append(
                    {
                        "label": chr(ord("A") + idx),
                        "mode": "optimal" if idx == 0 else f"alternative_{idx}",
                        "points": r["points"],
                        "distance_m": round(r["distance_m"], 1),
                        "time_sec": round(t_real, 1),
                        "eta_real_sec": round(t_real, 1),
                        "eta_sim_sec": round(t_real / max(1, sim_speed), 1),
                        "cost": round(t_real, 1),
                        "has_restrictions": False,
                        "routing_provider": "osrm",
                        "recommended": idx == 0,
                    }
                )
            return out

    from .road_graph import route_options

    opts = route_options(a, b, blocked=blocked_edges)
    for o in opts:
        t_unit = o["distance_m"] / spd_mps if unit_speed_kmh else o["time_sec"]
        o["time_sec"] = round(t_unit, 1)
        o["eta_real_sec"] = round(t_unit, 1)
        o["eta_sim_sec"] = round(t_unit / max(1, sim_speed), 1)
    return opts


def _route_distance(points: list[list[float]]) -> float:
    return sum(haversine_m(p1[0], p1[1], p2[0], p2[1]) for p1, p2 in zip(points, points[1:]))


def position_along(points: list[list[float]], target_m: float) -> tuple[float, float, float]:
    """Return (lat, lng, progress 0..1) at target_m distance along route."""
    if not points or len(points) < 2:
        return points[0][0], points[0][1], 1.0 if points else 0.0
    total = _route_distance(points)
    if total <= 0:
        return points[-1][0], points[-1][1], 1.0
    remaining = min(target_m, total)
    walked = 0.0
    for p1, p2 in zip(points, points[1:]):
        seg = haversine_m(p1[0], p1[1], p2[0], p2[1])
        if walked + seg >= remaining:
            t = (remaining - walked) / seg if seg else 1.0
            return p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t, remaining / total
        walked += seg
    return points[-1][0], points[-1][1], 1.0


def in_bounds(lat: float, lng: float) -> bool:
    """Rough sanity check: inside Qyzylorda city bbox."""
    return 44.70 <= lat <= 44.95 and 65.35 <= lng <= 65.65


def routing_status() -> dict:
    """Routing engine status for the UI (top bar / landing)."""
    try:
        from . import road_graph

        nodes, _adj, edges = road_graph._build_graph()
        return {
            "engine": "OSRM" if settings.osrm_url else "ROAD GRAPH",
            "osrm_configured": bool(settings.osrm_url),
            "nodes": len(nodes),
            "edges": len(edges),
            "demo": True,
        }
    except Exception:  # noqa: BLE001
        return {"engine": "UNAVAILABLE", "osrm_configured": bool(settings.osrm_url), "demo": True}
