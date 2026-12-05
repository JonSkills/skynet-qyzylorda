"""Generate a denser synthetic city GeoJSON for SKYNET QYZYLORDA (DEMO).

Deterministic (seed=42): street grid + named avenues + meandering river +
bridges + districts + facilities. Roads that cross the river are clipped at
the water (they stop at the bank) unless they are one of the two bridged
avenues — this makes both the map and the road-graph router behave like a
real city (taxi-style routing that respects the river).

Output: app/data/city_objects.geojson  (overwrites)
Run:    python scripts/generate_city_v2.py
"""
import json
import math
import random
from pathlib import Path

SEED = 42
OUT = Path(__file__).resolve().parent.parent / "app" / "data" / "city_objects.geojson"

# City bbox (lng, lat)
LNG_MIN, LNG_MAX = 65.665, 65.900
LAT_MIN, LAT_MAX = 44.762, 44.848

rng = random.Random(SEED)


def jitter(v: float, amt: float = 0.00012) -> float:
    return v + rng.uniform(-amt, amt)


# ---------------------------------------------------------------- river
def river_lat_at(lng: float) -> float:
    """Smooth meandering river: west (65.658, 44.7995) -> east (65.900, 44.8265)."""
    t = (lng - 65.658) / (65.900 - 65.658)
    t = max(0.0, min(1.0, t))
    base = 44.7995 + (44.8265 - 44.7995) * t
    return base + 0.0032 * math.sin(t * 3.4) + 0.0012 * math.sin(t * 7.3 + 1.1)


def river_points(n: int = 26) -> list[list[float]]:
    pts = []
    for i in range(n + 1):
        lng = 65.658 + (65.900 - 65.658) * i / n
        pts.append([round(lng, 6), round(river_lat_at(lng), 6)])
    return pts


def side_of_river(lng: float, lat: float) -> int:
    """+1 north of the river, -1 south."""
    return 1 if lat > river_lat_at(lng) else -1


def seg_cross_river(a: list[float], b: list[float]) -> bool:
    """Do segments (a->b) cross the river? (river treated as piecewise linear)"""
    ra = river_points(40)
    for i in range(len(ra) - 1):
        c, d = ra[i], ra[i + 1]
        if _ccw(a, c, d) != _ccw(b, c, d) and _ccw(a, b, c) != _ccw(a, b, d):
            return True
    return False


def _ccw(p, q, r):
    v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return 1 if v > 0 else (-1 if v < 0 else 0)


def clip_line_at_river(pts: list[list[float]]) -> list[list[list[float]]]:
    """Split a polyline into pieces; drops pieces that cross the river.

    Roads keep their part on one bank; the last point of a piece that touches
    the river is projected onto the river line (road visually ends at water).
    """
    if not pts:
        return []
    # find crossing indices
    keep: list[list[list[float]]] = []
    cur: list[list[float]] = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        if not cur:
            cur = [a]
        if seg_cross_river(a, b):
            if len(cur) >= 2:
                keep.append(cur)
            # project b onto river (approx: move b to the river lat at its lng)
            proj = [b[0], river_lat_at(b[0])]
            keep[-1].append(proj) if keep else None
            cur = [proj]
        else:
            cur.append(b)
    if len(cur) >= 2:
        keep.append(cur)
    # drop tiny fragments
    keep = [k for k in keep if max(abs(x[0] - y[0]) for x, y in zip(k, k[1:])) + max(abs(x[1] - y[1]) for x, y in zip(k, k[1:])) > 0.0008 or len(k) > 2]
    return keep


# ---------------------------------------------------------------- grid
GRID_LNG_STEP = 0.0034   # ~270 m
GRID_LAT_STEP = 0.0021   # ~230 m

NAMED_VERT = {  # lng -> name  (vertical named streets)
    65.779: "ул. Гагарина (DEMO)",
    65.801: "ул. Абай (DEMO)",
    65.756: "ул. Сапарова (DEMO)",
}
NAMED_HOR = {  # lat -> name
    44.8002: "ул. Достык (DEMO)",
    44.8155: "ул. Ташкенская (DEMO)",
}


def grid_lines() -> list[tuple[str, list[list[float]], bool]]:
    """Return (kind, points, has_bridge)."""
    lines = []
    # vertical lines
    lng = LNG_MIN + 0.0017
    while lng < LNG_MAX:
        name = None
        for nl, nm in NAMED_VERT.items():
            if abs(lng - nl) < 0.0009:
                name = nm
        pts = []
        for i in range(42):
            lat = LAT_MIN + (LAT_MAX - LAT_MIN) * i / 41
            pts.append([round(jitter(lng, 0.00009), 6), round(jitter(lat, 0.00009), 6)])
        lines.append(("street", pts, False, name))
        lng += GRID_LNG_STEP + rng.uniform(-0.0002, 0.0002)
    # horizontal lines
    lat = LAT_MIN + 0.0010
    while lat < LAT_MAX:
        name = None
        for nl, nm in NAMED_HOR.items():
            if abs(lat - nl) < 0.0007:
                name = nm
        pts = []
        for i in range(70):
            ln = LNG_MIN + (LNG_MAX - LNG_MIN) * i / 69
            pts.append([round(jitter(ln, 0.00009), 6), round(jitter(lat, 0.00009), 6)])
        lines.append(("street", pts, False, name))
        lat += GRID_LAT_STEP + rng.uniform(-0.0002, 0.0002)
    return lines


def named_venues() -> list[tuple[str, list[list[float]], bool]]:
    """Two bridged avenues + a third main avenue (no bridge)."""
    # пр. Республики (E-W, has bridge at lng 65.720)
    rep = []
    for i in range(25):
        lng = 65.665 + (65.900 - 65.665) * i / 24
        lat = 44.8032 + 0.0022 * math.sin(i / 4.0) + 0.0015 * (i / 24)
        rep.append([round(lng, 6), round(lat, 6)])
    # пр. Назарбаева (diagonal SW->NE, has bridge at lng 65.810)
    naz = []
    for i in range(25):
        t = i / 24
        lng = 65.700 + (65.852 - 65.700) * t
        lat = 44.765 + (44.845 - 44.765) * t + 0.002 * math.sin(t * 5.0)
        naz.append([round(lng, 6), round(lat, 6)])
    # Бухарский тракт (S E-W, no bridge)
    buh = []
    for i in range(21):
        lng = 65.665 + (65.900 - 65.665) * i / 20
        lat = 44.7775 + 0.0018 * math.sin(i / 3.0) - 0.004 * (i / 20)
        buh.append([round(lng, 6), round(lat, 6)])
    return [
        ("main_avenue", rep, True, "пр. Республики (DEMO)"),
        ("main_avenue", naz, True, "пр. Назарбаева (DEMO)"),
        ("main_avenue", buh, False, "Бухарский тракт (DEMO)"),
    ]


# ---------------------------------------------------------------- build
def main() -> None:
    features = []
    river = river_points()
    features.append({
        "type": "Feature",
        "properties": {"layer": "water", "kind": "river", "name": "Сырдарья (демо-геометрия)", "demo": True},
        "geometry": {"type": "LineString", "coordinates": river},
    })

    bridges = []
    # bridges: computed at the real crossing of each bridged avenue with the river
    for avenue in named_venues():
        if not avenue[2]:
            continue
        pts = avenue[1]
        prev_side = side_of_river(pts[0][0], pts[0][1])
        for i in range(1, len(pts)):
            side = side_of_river(pts[i][0], pts[i][1])
            if side != prev_side:
                # interpolate crossing point
                a, b = pts[i - 1], pts[i]
                la, lb = river_lat_at(a[0]), river_lat_at(b[0])
                t = (la - a[1]) / ((la - a[1]) - (lb - b[1])) if (la - a[1]) != (lb - b[1]) else 0.5
                t = max(0.0, min(1.0, t))
                cr = [a[0] + (b[0] - a[0]) * t, river_lat_at(a[0] + (b[0] - a[0]) * t)]
                bridges.append(cr)
                break
    for idx, (blng, blat) in enumerate(bridges, 1):
        features.append({
            "type": "Feature",
            "properties": {"layer": "bridges", "kind": "bridge", "name": f"Мост через Сырдарью №{idx} (DEMO)", "demo": True},
            "geometry": {"type": "Point", "coordinates": [round(blng, 6), round(blat, 6)]},
        })

    road_feats = 0
    road_pts = 0
    for kind, pts, _has_bridge, name in named_venues() + grid_lines():
        # named avenues keep full length (bridged ones cross the river);
        # all other lines are clipped at the river.
        pieces = [pts] if name and (name.startswith("пр. Р") or name.startswith("пр. Н")) else clip_line_at_river(pts)
        for piece in pieces:
            if len(piece) < 2:
                continue
            features.append({
                "type": "Feature",
                "properties": {"layer": "roads", "kind": kind, "name": name or "улица (сетка, DEMO)", "demo": True},
                "geometry": {"type": "LineString", "coordinates": piece},
            })
            road_feats += 1
            road_pts += len(piece)

    # districts (4 blocks)
    districts = [
        ("Центральный (DEMO)", [(65.760, 44.786), (65.815, 44.786), (65.815, 44.812), (65.760, 44.812)]),
        ("Северный (DEMO)", [(65.720, 44.824), (65.850, 44.824), (65.850, 44.846), (65.720, 44.846)]),
        ("Южный (DEMO)", [(65.700, 44.764), (65.830, 44.764), (65.830, 44.784), (65.700, 44.784)]),
        ("Восточный (DEMO)", [(65.835, 44.780), (65.895, 44.780), (65.895, 44.835), (65.835, 44.835)]),
    ]
    for name, poly in districts:
        ring = [[round(x, 6), round(y, 6)] for x, y in poly] + [[round(poly[0][0], 6), round(poly[0][1], 6)]]
        features.append({
            "type": "Feature",
            "properties": {"layer": "districts", "kind": "district", "name": name, "demo": True},
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        })

    # facilities = unit bases
    facilities = [
        ("hospital", "Городская больница №1 (DEMO)", [65.783, 44.8085]),
        ("hospital", "Медцентр «Денсаулық» (DEMO)", [65.795, 44.7825]),
        ("fire_station", "ПСЧ-1 «Ошакит» (DEMO)", [65.745, 44.8055]),
        ("fire_station", "ПСЧ-2 «Басқошта» (DEMO)", [65.842, 44.8235]),
        ("police_station", "Управление полиции (DEMO)", [65.748, 44.8185]),
        ("police_station", "Полиция, южный пост (DEMO)", [65.825, 44.7875]),
        ("rescue_base", "СПС «Құтқару» (DEMO)", [65.781, 44.8335]),
        ("infrastructure", "Рынок «Достық базары» (DEMO)", [65.787, 44.8062]),
        ("infrastructure", "Школа №12 (DEMO)", [65.768, 44.8095]),
        ("infrastructure", "Парк «Горького» (DEMO)", [65.7885, 44.8105]),
        ("infrastructure", "АЗС (DEMO)", [65.795, 44.8148]),
        ("infrastructure", "Ж/д вокзал (DEMO)", [65.742, 44.802]),
    ]
    for kind, name, c in facilities:
        features.append({
            "type": "Feature",
            "properties": {"layer": "objects", "kind": kind, "name": name, "demo": True},
            "geometry": {"type": "Point", "coordinates": [round(c[0], 6), round(c[1], 6)]},
        })

    data = {
        "type": "FeatureCollection",
        "metadata": {
            "city": "Qyzylorda / Қызылорда, Kazakhstan",
            "demo_mode": True,
            "note": "DEMO digital twin. Roads/water geometry is SYNTHETIC, generated deterministically (seed=42). Facility positions are illustrative. Not for navigation.",
            "sources": {
                "city_center": "public geographic reference (Qyzylorda ~44.807N 65.781E)",
                "roads": "synthetic street grid (DEMO)",
                "water": "Syr Darya (Сырдарья) course — simplified demo polyline (DEMO)",
                "facilities": "synthetic DEMO objects (no real private coordinates)",
            },
            "attribution": "DEMO · SKYNET QYZYLORDA",
        },
        "features": features,
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"OK: {len(features)} features, roads={road_feats} ({road_pts} pts) -> {OUT}")

    # also regenerate unit bases to match facilities
    units_path = Path(__file__).resolve().parent.parent / "app" / "data" / "demo_units.json"
    units = json.loads(units_path.read_text(encoding="utf-8"))
    bases = {
        "ПСЧ-1 «Ошакит»": (44.8055, 65.745),
        "ПСЧ-2 «Басқошта»": (44.8235, 65.842),
        "СМП «А»": (44.8085, 65.783),
        "СМП «Б»": (44.7825, 65.795),
        "СМП «В»": (44.8062, 65.852),
        "Патруль П-1": (44.8185, 65.748),
        "Патруль П-2": (44.7875, 65.825),
        "СПС «Құтқару»": (44.8335, 65.781),
    }
    for u in units:
        if u["name"] in bases:
            u["lat"], u["lng"] = bases[u["name"]]
    units_path.write_text(json.dumps(units, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: unit bases updated -> {units_path}")


if __name__ == "__main__":
    main()
