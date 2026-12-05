# -*- coding: utf-8 -*-
"""SKYNET QYZYLORDA — Routing Engine test (V2.0).

Part 1 (no server needed): road_graph checks — route modes, alternatives,
real closure avoidance.
Part 2 (live server): full API flow — scenario -> AI -> incident -> dispatch ->
sim movement -> DEMO road closure -> route recalculation -> manual route
selection -> arrival -> resolve.

Usage:  py scripts/routing_test.py [base_url]
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
PASS, FAIL = 0, 0
FAILURES: list[str] = []


def check(name: str, cond: bool, extra: str = ""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        FAILURES.append(name + (f" — {extra}" if extra else ""))
        print(f"  FAIL  {name}  {extra}")


def req(method: str, path: str, body: dict | None = None, expect: int = 200):
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = urllib.request.Request(url, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            code = resp.status
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        code = e.code
        raw = e.read().decode("utf-8", "replace")
    except urllib.error.URLError as e:
        return 0, str(e.reason), False
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = raw
    ok = code == expect
    return code, parsed, ok


def wait_until(fn, timeout=120, interval=0.5):
    t0 = time.time()
    while time.time() - t0 < timeout:
        val = fn()
        if val:
            return val
        time.sleep(interval)
    return None


# ---------------------------------------------------------------------------
print("== PART 1 · road_graph (direct module tests) ==")
sys.path.insert(0, ".")
from app.services import road_graph as rg  # noqa: E402

nodes, _adj, edges = rg._build_graph()
check("graph connected & sized (>=1000 nodes, >=2000 edges)", len(nodes) >= 1000 and len(edges) >= 2000, f"nodes={len(nodes)} edges={len(edges)}")

A = (44.8055, 65.7450)   # fire station base
B = (44.8060, 65.7865)   # scenario point ул. Абай 12
opts = rg.route_options(A, B)
check("route options: at least 2 options", len(opts) >= 2, str(len(opts)))
check("route options: each has geometry & distance", all(len(o["points"]) >= 2 and o["distance_m"] > 100 for o in opts))
check("route options: exactly one recommended", sum(1 for o in opts if o["recommended"]) == 1)
rec = next(o for o in opts if o["recommended"])
alt = [o for o in opts if o["points"] != rec["points"]]
check("route options: alternatives differ from recommended", len(alt) >= 1)
modes = {o["mode"] for o in opts}
check("route options: fastest & shortest present (optimal may merge with a duplicate geometry)", {"fastest", "shortest"} <= modes, str(modes))
# geometry follows the road grid: mostly axis-aligned segments (not a diagonal)
def axis_share(pts):
    n = axis = 0
    for p1, p2 in zip(pts, pts[1:]):
        dx, dy = abs(p2[1] - p1[1]), abs(p2[0] - p1[0])
        if max(dx, dy) < 1e-9:
            continue
        n += 1
        if min(dx, dy) / max(dx, dy) < 0.15:
            axis += 1
    return axis / n if n else 0.0
check("route geometry follows streets (>=50% axis-aligned, grid is jittered)", axis_share(rec["points"]) >= 0.5, f"{axis_share(rec['points']):.2f}")

# closure avoidance
def point_at_frac(pts, frac):
    total = sum(rg._hav(p1[0], p1[1], p2[0], p2[1]) for p1, p2 in zip(pts, pts[1:]))
    target, acc = total * frac, 0.0
    for p1, p2 in zip(pts, pts[1:]):
        seg = rg._hav(p1[0], p1[1], p2[0], p2[1])
        if acc + seg >= target and seg > 0:
            t = (target - acc) / seg
            return (p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t)
        acc += seg
    return (pts[-1][0], pts[-1][1])

cp = point_at_frac(rec["points"], 0.4)
near = rg.edges_near(cp[1], cp[0], 60)
check("closure: found road edges near point on route", len(near) >= 1, str(len(near)))
blocked = frozenset(rg._canon(a, b) for a, b, _w, _s in near)
opts2 = rg.route_options(A, B, blocked=blocked)
check("closure: re-route options exist", len(opts2) >= 1)
check("closure: old recommended route no longer available", all(o["points"] != rec["points"] for o in opts2))
check("closure: detour is longer (distance grew)", opts2[0]["distance_m"] > rec["distance_m"] * 1.05,
      f"{opts2[0]['distance_m']:.0f}m vs {rec['distance_m']:.0f}m")

# ---------------------------------------------------------------------------
print("\n== PART 2 · live API flow ==")
code, health, _ = req("GET", "/api/health")
if code != 200:
    print(f"  SKIP  backend not reachable at {BASE} (code={code}) — run part 2 later")
    print(f"\nRESULT: {PASS} passed, {FAIL} failed (part 1 only)")
    sys.exit(1 if FAIL else 0)

code, st, ok = req("POST", "/api/demo/reset")
check("demo reset", ok, f"code={code}")
code, sc, ok = req("POST", "/api/scenarios/fire_residential/start")
check("scenario started", ok and sc.get("created_call_ids"), f"code={code}")

def get_newest_call():
    code, calls, _ = req("GET", "/api/calls")
    return calls[0] if isinstance(calls, list) and calls else None

call = wait_until(get_newest_call, timeout=15)
check("call received", call is not None and call.get("status") == "new", str(call and call.get("id")))
code, ai, ok = req("POST", f"/api/calls/{call['id']}/analyze", {})
check("AI analysis completed", ok, f"code={code}")
check("AI: category=fire, priority=critical", ai and ai.get("category") == "fire" and ai.get("priority") == "critical",
      f"cat={ai and ai.get('category')} prio={ai and ai.get('priority')}")
code, inc, ok = req("POST", "/api/incidents", {"call_id": call["id"]}, expect=201)
check("incident created (scenario point used)", ok and inc.get("latitude") is not None, f"code={code}")
inc_id = inc["id"]

code, recs, ok = req("GET", f"/api/incidents/{inc_id}/recommend")
check("recommendations present", ok and len(recs.get("recommendations", [])) >= 1, f"code={code}")
fire_unit = next((r for r in recs["recommendations"] if r.get("service") == "fire"), None)
amb_unit = next((r for r in recs["recommendations"] if r.get("service") == "ambulance"), None)
check("recommendations: fire + ambulance available", bool(fire_unit and amb_unit))
check("recommendation: road-network method", all(r.get("route_method", "").startswith("road_network") for r in recs["recommendations"]),
      str([r.get("route_method") for r in recs["recommendations"]]))

code, dsp, ok = req("POST", f"/api/incidents/{inc_id}/dispatch",
                    {"unit_ids": [u["unit_id"] for u in (fire_unit, amb_unit) if u]})
check("dispatch accepted (2 units)", ok and fire_unit and amb_unit, f"code={code} {str(dsp)[:120]}")
code, err, _ = req("POST", f"/api/incidents/{inc_id}/dispatch", {"unit_ids": [fire_unit["unit_id"]]}, expect=409)
check("double dispatch rejected (409)", code == 409, f"code={code}")

# route options for the dispatched fire unit
code, ro, ok = req("GET", f"/api/incidents/{inc_id}/route-options?unit_id={fire_unit['unit_id']}")
check("route-options: 2+ options", ok and len(ro.get("options", [])) >= 2, f"code={code}")
check("route-options: routing status reported", ok and ro.get("routing", {}).get("edges", 0) > 0, str(ro and ro.get("routing")))
opt_b = next((o for o in ro.get("options", []) if not o.get("recommended")), None) if ro else None

# start sim at x8 (test acceleration), wait for movement
req("POST", "/api/simulation/speed", {"multiplier": 8})
req("POST", "/api/simulation/resume")

def moving():
    code, incs, _ = req("GET", f"/api/incidents/{inc_id}")
    ds = [d for d in incs.get("dispatches", []) if d.get("status") == "en_route"]
    return ds if ds else None

ds = wait_until(moving, timeout=20)
check("unit en_route with road route", bool(ds) and all(d.get("route_method", "").startswith("road_network") for d in ds),
      str(ds and [(d.get('route_method'), d.get('distance_m')) for d in ds]))
dispatch_id = ds[0]["id"]

# --- DEMO road closure -> recalculation ---
code, cr, ok = req("POST", "/api/simulation/close-road",
                   {"dispatch_id": dispatch_id, "message": "Тестовое перекрытие (DEMO)"})
check("close-road accepted", ok, f"code={code} {str(cr)[:120]}")
check("closure created with geometry", ok and cr and len(cr.get("closure", {}).get("geo", [])) >= 1)
check("recalculation affected >=1 unit", ok and cr and len(cr.get("recalculated", [])) >= 1,
      str(cr and cr.get("recalculated") and [r.get("unit_name") for r in cr["recalculated"]]))
if cr and cr.get("recalculated"):
    r0 = cr["recalculated"][0]
    check("recalc: ETA updated", r0.get("new_eta_sec") is not None)
    old_pts = r0.get("old_route", [])
    new_pts = r0.get("new_route", [])
    diverge = any(abs(p1[0] - p2[0]) > 5e-4 or abs(p1[1] - p2[1]) > 5e-4 for p1, p2 in zip(old_pts, new_pts)) if old_pts and new_pts else False
    check("recalc: new route geometry differs", diverge or len(old_pts) != len(new_pts))

code, cl, ok = req("GET", "/api/simulation/closures")
check("closures endpoint lists closure", ok and cl.get("count", 0) >= 1, f"code={code}")

code, incs, _ = req("GET", f"/api/incidents/{inc_id}")
ev_types = {e.get("type") for e in incs.get("events", [])}
check("incident events include route_recalculated", "route_recalculated" in ev_types, str(sorted(ev_types)))
ds_now = [d for d in incs.get("dispatches", []) if d.get("dispatch_id", d.get("id")) == dispatch_id or d.get("id") == dispatch_id]
check("dispatch method now road_network_blocked", bool(ds_now) and ds_now[0].get("route_method") == "road_network_blocked",
      str(ds_now and ds_now[0].get("route_method")))

# manual route selection (dispatcher picks alternative B)
if opt_b:
    code, sr, ok = req("POST", f"/api/incidents/dispatches/{dispatch_id}/select-route",
                       {"points": opt_b["points"], "mode": opt_b["mode"]})
    check("select-route accepted", ok, f"code={code} {str(sr)[:100]}")

# --- arrival & resolve (sim x8) ---
def arrived():
    code, incs, _ = req("GET", f"/api/incidents/{inc_id}")
    return incs if any(d.get("status") in ("on_scene", "completed") for d in incs.get("dispatches", [])) else None

arr = wait_until(arrived, timeout=240)
check("unit arrived on scene", arr is not None, "timeout 240s")
if arr:
    code, res, ok = req("POST", f"/api/incidents/{inc_id}/resolve")
    check("incident resolved with mission result", ok and (res.get("mission_result") or {}).get("score") is not None,
          f"code={code}")
    check("mission timeline shows route_recalculated",
          any(e.get("type") == "route_recalculated" for e in (res.get("mission_result") or {}).get("timeline", [])))

code, sr, ok = req("POST", "/api/routes/calculate", {
    "start_lat": 44.8055, "start_lng": 65.7450,
    "end_lat": 44.8060, "end_lng": 65.7865,
    "mode": "optimal"
})
check("POST /api/routes/calculate works", ok and len(sr.get("points", [])) >= 2, f"code={code}")

code, cmp, ok = req("POST", "/api/routes/compare", {
    "start_lat": 44.8055, "start_lng": 65.7450,
    "end_lat": 44.8060, "end_lng": 65.7865,
})
check("POST /api/routes/compare returns options", ok and len(cmp.get("options", [])) >= 2, f"code={code}")

code, an_txt, ok = req("POST", "/api/incidents/analyze", {
    "text": "В доме сильный пожар на 3 этаже, дым, внутри человек!"
})
check("POST /api/incidents/analyze works", ok and an_txt.get("category") == "fire", f"code={code}")

code, rlist, ok = req("GET", "/api/routes")
check("GET /api/routes returns persisted routes", ok and isinstance(rlist, list) and len(rlist) >= 1, f"code={code}")

req("POST", "/api/simulation/stop")
req("POST", "/api/demo/reset")
print(f"\nRESULT: {PASS} passed, {FAIL} failed")
if FAILURES:
    print("Failures:")
    for f in FAILURES:
        print("  -", f)
sys.exit(1 if FAIL else 0)
