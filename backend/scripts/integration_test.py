# -*- coding: utf-8 -*-
"""SKYNET QYZYLORDA — end-to-end integration test against a running backend.

Usage:  py -3.11 scripts/integration_test.py [base_url]

Exercises the full core loop:
  Incoming Call -> Caller Dialogue -> AI Analysis -> Incident ->
  Dispatch -> Map Movement (sim) -> Arrival -> Mission Result -> Analytics
Runs three scenario families: fire, traffic accident, flood.
Prints a PASS/FAIL summary. Never invents results: every check is a real HTTP call.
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
        with urllib.request.urlopen(r, timeout=30) as resp:
            code = resp.status
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        code = e.code
        raw = e.read().decode("utf-8", "replace")
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = raw
    ok = code == expect
    return code, parsed, ok


def wait_until(fn, timeout=120, interval=1.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        val = fn()
        if val:
            return val
        time.sleep(interval)
    return None


def simulate_fire():
    print("\n=== SCENARIO: FIRE ===")
    # 1. incoming call
    code, call, ok = req("POST", "/api/calls", {
        "text": "В жилом доме пожар. Возможно, внутри находятся люди. Нужна помощь.",
        "language": "ru",
        "scenario_id": "fire_residential",
    }, expect=201)
    check("create fire call", ok and call.get("id"), f"code={code} {str(call)[:120]}")
    if not ok:
        return
    call_id = call["id"]
    a = call.get("analysis") or {}
    check("AI pre-analysis category=fire", a.get("category") == "fire", str(a.get("category")))
    check("AI pre-analysis priority in (high,critical)", a.get("priority") in ("high", "critical"), str(a.get("priority")))
    check("AI engine flagged", a.get("engine") in ("groq", "fallback"), str(a.get("engine")))
    check("required services include fire", "fire" in (a.get("required_services") or []), str(a.get("required_services")))

    # 2. caller dialogue
    for q in ["Где именно произошло?", "Сколько человек может пострадать?", "Есть ли непосредственная опасность?"]:
        code, rep, ok = req("POST", f"/api/calls/{call_id}/reply", {"question": q})
        check(f"reply: {q[:36]}…", ok and (rep or {}).get("answer"), f"code={code} {str(rep)[:120]}")

    # 3. full AI analysis with context
    code, an, ok = req("POST", f"/api/calls/{call_id}/analyze", {"location_text": "ул. Абай, 12 (DEMO)"})
    check("AI analysis after dialogue", ok and an.get("category") == "fire", f"code={code} {str(an)[:120]}")
    if ok:
        check("analysis has summary", bool(an.get("summary")))
        check("analysis location_text kept", (an.get("location_text") or "").find("Абай") >= 0, str(an.get("location_text")))

    # 4. create incident (scenario point auto-filled)
    code, inc, ok = req("POST", "/api/incidents", {"call_id": call_id}, expect=201)
    check("create incident", ok and inc.get("id"), f"code={code} {str(inc)[:160]}")
    if not ok:
        return
    inc_id = inc["id"]
    check("incident has coordinates", inc.get("latitude") is not None, str(inc.get("latitude")))
    check("incident status awaiting_dispatch", inc.get("status") == "awaiting_dispatch", str(inc.get("status")))

    # 5. recommendation
    code, rec, ok = req("GET", f"/api/incidents/{inc_id}/recommend")
    check("recommend units", ok and (rec or {}).get("recommendations"), f"code={code}")
    recs = (rec or {}).get("recommendations") or []
    types = {r["service"] for r in recs}
    check("recommendation covers fire+ambulance", {"fire", "ambulance"} <= types, str(types))

    # 6. dispatch fire + ambulance (first recommended unit each)
    pick = {}
    for r in recs:
        if r["service"] in ("fire", "ambulance") and r["service"] not in pick:
            pick[r["service"]] = r["unit_id"]
    code, disp, ok = req("POST", f"/api/incidents/{inc_id}/dispatch", {"unit_ids": list(pick.values())})
    check("dispatch fire+ambulance", ok and len((disp or {}).get("dispatched", [])) == 2, f"code={code} {str(disp)[:200]}")
    if not ok:
        return
    dispatch_ids = [d["dispatch_id"] for d in disp["dispatched"]]
    unit_ids = [d["unit_id"] for d in disp["dispatched"]]

    # 7. double-dispatch protection
    code, err, ok = req("POST", f"/api/incidents/{inc_id}/dispatch", {"unit_ids": [unit_ids[0]]}, expect=409)
    check("double dispatch rejected (409)", code == 409, f"code={code} {str(err)[:120]}")

    # 8. start simulation, wait for arrival
    code, st, _ = req("POST", "/api/simulation/resume")
    check("simulation resumed", st.get("state") == "running", str(st))

    def arrived():
        _, cur, _ = req("GET", f"/api/incidents/{inc_id}")
        return cur if any(d["status"] in ("on_scene",) for d in cur.get("dispatches", [])) else None
    cur = wait_until(arrived, timeout=90)
    check("units arrived (on_scene)", bool(cur), "timeout 90s")
    if not cur:
        return
    check("incident status responding", cur.get("status") == "responding", str(cur.get("status")))

    # 9. resolve
    code, fin, ok = req("POST", f"/api/incidents/{inc_id}/resolve")
    check("resolve incident", ok and fin.get("status") == "resolved", f"code={code}")
    if ok:
        mr = fin.get("mission_result") or {}
        check("mission result present", bool(mr))
        check("mission score in 20..100", 20 <= (mr.get("score") or 0) <= 100, str(mr.get("score")))
        check("mission timeline non-empty", len(mr.get("timeline", [])) > 0)
        check("fire+ambulance in units_involved",
              any("ПСЧ" in u for u in mr.get("units_involved", [])) and any("СМП" in u for u in mr.get("units_involved", [])),
              str(mr.get("units_involved")))

    # units returned to available
    code, units, ok = req("GET", "/api/units")
    busy = [u for u in (units or []) if u["id"] in unit_ids and u["status"] != "available"]
    check("units back to available", not busy, str([u['id'] for u in busy]))

    return inc_id


def simulate_accident():
    print("\n=== SCENARIO: TRAFFIC ACCIDENT ===")
    code, call, ok = req("POST", "/api/calls", {
        "text": "На перекрёстке произошло ДТП. Есть пострадавшие, движение затруднено.",
        "language": "ru",
    }, expect=201)
    check("create accident call", ok and call.get("id"), f"code={code}")
    if not ok:
        return
    a = call.get("analysis") or {}
    check("category=accident", a.get("category") == "accident", str(a.get("category")))
    check("services include police+ambulance",
          {"ambulance", "police"} <= set(a.get("required_services") or []), str(a.get("required_services")))

    code, rep, ok = req("POST", f"/api/calls/{call['id']}/reply", {"question": "Есть ли пострадавшие? Сколько их?"})
    check("accident caller reply", ok and (rep or {}).get("answer"), f"code={code}")

    code, inc, ok = req("POST", "/api/incidents",
                        {"call_id": call["id"], "latitude": 44.8005, "longitude": 65.7780,
                         "location_text": "пересечение ул. Гагарина и Достык (DEMO)"}, expect=201)
    check("create accident incident (user-picked point)", ok and inc.get("id"), f"code={code} {str(inc)[:120]}")
    if not ok:
        return
    code, rec, ok = req("GET", f"/api/incidents/{inc['id']}/recommend")
    recs = (rec or {}).get("recommendations") or []
    pick = []
    for r in recs:
        if r["service"] in ("ambulance", "police") and r["unit_id"] not in pick:
            pick.append(r["unit_id"])
    if not pick:
        check("accident units available", False, "no available units for accident")
        return
    code, disp, ok = req("POST", f"/api/incidents/{inc['id']}/dispatch", {"unit_ids": pick})
    check("accident dispatch", ok, f"code={code} {str(disp)[:160]}")
    if not ok:
        return

    req("POST", "/api/simulation/speed", {"multiplier": 4})
    req("POST", "/api/simulation/resume")

    def arrived():
        _, cur, _ = req("GET", f"/api/incidents/{inc['id']}")
        return cur if any(d["status"] == "on_scene" for d in cur.get("dispatches", [])) else None
    cur = wait_until(arrived, timeout=90)
    check("accident units arrived", bool(cur), "timeout 90s")
    # dynamic road block event should have hit this category
    if cur:
        dyn = [e for e in cur.get("events", []) if e["type"] == "dynamic_event"]
        print(f"  info  dynamic events on incident: {len(dyn)} (road_block is scenario-timed, may not fire without scenario start)")
    code, fin, ok = req("POST", f"/api/incidents/{inc['id']}/resolve")
    check("accident resolved", ok and fin.get("status") == "resolved", f"code={code}")
    return inc


def simulate_flood():
    print("\n=== SCENARIO: FLOOD ===")
    code, call, ok = req("POST", "/api/calls", {
        "text": "После сильного дождя затопило участок дороги, проехать сложно.",
        "language": "ru",
        "scenario_id": "flood_road",
    }, expect=201)
    check("create flood call", ok and call.get("id"), f"code={code}")
    if not ok:
        return
    a = call.get("analysis") or {}
    check("category=flood", a.get("category") == "flood", str(a.get("category")))
    check("flood services include rescue", "rescue" in (a.get("required_services") or []), str(a.get("required_services")))

    code, inc, ok = req("POST", "/api/incidents", {"call_id": call["id"]}, expect=201)
    check("create flood incident", ok and inc.get("id"), f"code={code}")
    if not ok:
        return
    code, rec, ok = req("GET", f"/api/incidents/{inc['id']}/recommend")
    recs = (rec or {}).get("recommendations") or []
    if not recs:
        check("flood units available", False, "no available rescue unit")
        return
    pick = [recs[0]["unit_id"]]
    code, disp, ok = req("POST", f"/api/incidents/{inc['id']}/dispatch", {"unit_ids": pick})
    check("flood dispatch", ok, f"code={code}")
    if not ok:
        return
    req("POST", "/api/simulation/speed", {"multiplier": 4})
    req("POST", "/api/simulation/resume")

    def arrived():
        _, cur, _ = req("GET", f"/api/incidents/{inc['id']}")
        return cur if any(d["status"] == "on_scene" for d in cur.get("dispatches", [])) else None
    cur = wait_until(arrived, timeout=90)
    check("flood unit arrived", bool(cur), "timeout 90s")
    code, fin, ok = req("POST", f"/api/incidents/{inc['id']}/resolve")
    check("flood resolved", ok and fin.get("status") == "resolved", f"code={code}")


def simulate_multiple():
    print("\n=== SCENARIO: MULTIPLE INCIDENTS (scenario engine) ===")
    code, sc, ok = req("GET", "/api/scenarios")
    ids = [s["id"] for s in (sc or [])]
    check("4 scenarios listed", len(ids) == 4, str(ids))
    code, st, ok = req("POST", "/api/scenarios/multiple_incidents/start")
    check("start multiple scenario", ok and (st or {}).get("started"), f"code={code} {str(st)[:160]}")
    if not ok:
        return
    created = (st or {}).get("created_call_ids", [])
    check("first call created immediately", len(created) == 1, str(created))
    # wait for 3rd scheduled call (delay 35 sim sec, speed>=2 -> <25s real)
    def three_calls():
        _, calls, _ = req("GET", "/api/calls")
        return calls if len([c for c in calls if c.get("scenario_id") == "multiple_incidents"]) >= 3 else None
    calls = wait_until(three_calls, timeout=80)
    check("3 scenario calls appeared over time", bool(calls), "timeout")
    if not calls:
        return
    scen_calls = [c for c in calls if c.get("scenario_id") == "multiple_incidents"]
    for c in scen_calls:
        code, inc, ok = req("POST", "/api/incidents", {"call_id": c["id"]}, expect=201)
        check(f"incident from scenario call #{c['id']}", ok and inc.get("id"), f"code={code} {str(inc)[:120]}")
    # resource contention check: dispatch fire unit to first incident, it must be busy after
    _, calls, _ = req("GET", "/api/calls")
    scen_calls = [c for c in calls if c.get("scenario_id") == "multiple_incidents"]
    _, incs, _ = req("GET", "/api/incidents")
    active = [i for i in incs if i["status"] != "resolved" and i.get("latitude")]
    check("multiple active incidents", len(active) >= 2, str(len(active)))
    if len(active) >= 2:
        # free fire units?
        _, units, _ = req("GET", "/api/units")
        free_fire = [u["id"] for u in units if u["type"] == "fire" and u["status"] == "available"]
        code, d1, ok1 = req("POST", f"/api/incidents/{active[0]['id']}/dispatch", {"unit_ids": free_fire[:1]}) if free_fire else (200, None, False)
        if free_fire:
            check("dispatch to first incident", ok1, f"code={code}")
            code2, err2, _ = req("POST", f"/api/incidents/{active[1]['id']}/dispatch", {"unit_ids": free_fire[:1]}, expect=409)
            check("same unit rejected on 2nd incident (409)", code2 == 409, f"code={code2} {str(err2)[:100]}")
        # resolve everything at the end of this sub-test to clean the board
        for i in active:
            req("POST", f"/api/incidents/{i['id']}/resolve", expect=200)


def check_misc():
    print("\n=== MISC / MAP / ANALYTICS / WS-FALLBACK ===")
    code, h, _ = req("GET", "/api/health")
    check("health", code == 200 and h.get("status") == "ok")
    check("ai engine reported", h.get("ai_engine") in ("groq", "fallback"), str(h.get("ai_engine")))

    code, m, ok = req("GET", "/api/map/objects")
    gj = (m or {}).get("geojson") or {}
    layers = {f["properties"].get("layer") for f in gj.get("features", [])}
    check("map objects loaded", ok and len(gj.get("features", [])) > 10, f"features={len(gj.get('features', []))}")
    check("map has roads/water/districts/objects",
          {"roads", "water", "districts", "objects"} <= layers, str(layers))
    check("demo data flagged", all(f["properties"].get("demo") for f in gj.get("features", [])))

    code, a, ok = req("GET", "/api/analytics/summary")
    check("analytics summary", ok, f"code={code}")
    if ok:
        check("analytics totals consistent",
              a["total_incidents"] == a["active_incidents"] + a["resolved_incidents"], str(a))
        check("avg response computed from records",
              (a["avg_response_sec"] is None) or a["avg_response_sec"] > 0, str(a.get("avg_response_sec")))

    code, s, ok = req("GET", "/api/simulation/sync")
    check("sync endpoint (polling fallback)", ok and s.get("units") is not None, f"code={code}")

    # KK language call (fallback understands kazakh)
    code, call, ok = req("POST", "/api/calls", {
        "text": "Үйде от шықты, түтін көп. Ішінде адамдар болуы мүмкін. Көмек керек!",
        "language": "kk",
    }, expect=201)
    check("kazakh call created", ok and call.get("id"), f"code={code}")
    if ok:
        a = call.get("analysis") or {}
        check("kazakh: language=kk", a.get("language") == "kk", str(a.get("language")))
        check("kazakh: category=fire", a.get("category") == "fire", str(a.get("category")))
        check("kazakh: people_at_risk", bool(a.get("people_at_risk")))


def main():
    print(f"SKYNET QYZYLORDA integration test -> {BASE}")
    req("POST", "/api/simulation/speed", {"multiplier": 4})
    simulate_fire()
    simulate_accident()
    simulate_flood()
    simulate_multiple()
    check_misc()
    # pause simulation at the end
    req("POST", "/api/simulation/pause")
    print(f"\n{'='*50}\nRESULT: {PASS} passed, {FAIL} failed")
    if FAILURES:
        print("Failed checks:")
        for f in FAILURES:
            print("  -", f)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
