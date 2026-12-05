// SKYNET QYZYLORDA — GUIDED DEMO orchestrator.
//
// One-button reproducible demo (60–90 s at x4):
//   1. Incoming Call -> 2. AI Analysis -> 3. Dispatch Recommendation ->
//   4. Smart Routing -> 5. Unit Movement -> 6. Road Closure ->
//   7. Dynamic Recalculation -> 8. Arrival -> 9. Mission Completed.

import { api } from "./api";
import { onWsEvent } from "./guidedEvents";
import type { SimState } from "../types";
import {
  clearMission,
  getState,
  pushToast,
  selectCall,
  selectIncident,
  setGuided,
} from "../store";

const TOTAL_STEPS = 9;
const SCENARIO_ID = "fire_residential";

let runToken = 0;
let unsub: (() => void) | null = null;
let progressTracker = new Map<number, number>(); // dispatch_id -> progress 0..1
let recalcSeen = false;
let isPaused = false;

interface Ctx {
  callId: number | null;
  incidentId: number | null;
  fireDispatchId: number | null;
  fireUnitName: string;
}

function alive(token: number) {
  return token === runToken;
}

function step(n: number, caption: string, token: number) {
  if (!alive(token)) return false;
  setGuided({ step: n, caption });
  return true;
}

function fail(token: number, msg: string) {
  if (!alive(token)) return;
  isPaused = false;
  setGuided({ status: "error", error: msg, caption: `Ошибка: ${msg}` });
  pushToast("critical", `Guided demo: ${msg}`);
}

function waitFor(pred: () => boolean, ms: number, token: number): Promise<boolean> {
  return new Promise((resolve) => {
    let elapsed = 0;
    let lastTs = Date.now();
    const iv = window.setInterval(() => {
      const now = Date.now();
      const dt = now - lastTs;
      lastTs = now;
      if (!alive(token)) {
        window.clearInterval(iv);
        resolve(false);
        return;
      }
      if (isPaused) return; // pause timeout clock while demo is paused
      elapsed += dt;
      if (pred()) {
        window.clearInterval(iv);
        resolve(true);
        return;
      }
      if (elapsed > ms) {
        window.clearInterval(iv);
        resolve(false);
      }
    }, 350);
  });
}

async function waitWhilePaused(token: number): Promise<boolean> {
  if (!isPaused) return alive(token);
  return waitFor(() => !isPaused, 600000, token);
}

async function run(token: number) {
  const ctx: Ctx = { callId: null, incidentId: null, fireDispatchId: null, fireUnitName: "" };
  try {
    // STEP 1 — Incoming Call
    if (!step(1, "STEP 1 · Входящее обращение: запуск сценария «Пожар в жилом доме»…", token)) return;
    clearMission();
    await api.demo.reset();
    if (!alive(token)) return;
    await api.scenarios.start(SCENARIO_ID);
    if (!alive(token)) return;

    const gotCall = await waitFor(
      () => getState().calls.some((c) => c.scenario_id === SCENARIO_ID && c.status === "new"),
      30000,
      token
    );
    if (!alive(token)) return;
    if (!gotCall) throw new Error("обращение не поступило");
    const call = getState().calls.find((c) => c.scenario_id === SCENARIO_ID && c.status === "new")!;
    ctx.callId = call.id;
    selectCall(call.id);
    if (!(await waitWhilePaused(token))) return;

    // STEP 2 — AI Analysis
    if (!step(2, "STEP 2 · AI Analysis: определение категории, приоритета и требуемых служб…", token)) return;
    await api.calls.analyze(call.id, {});
    const gotAnalysis = await waitFor(
      () => Boolean(getState().calls.find((c) => c.id === call.id)?.analysis),
      60000,
      token
    );
    if (!alive(token)) return;
    if (!gotAnalysis) throw new Error("AI-анализ не завершён");
    const analysis = getState().calls.find((c) => c.id === call.id)?.analysis;
    if (
      !step(
        2,
        `STEP 2 · AI: ${analysis?.category ?? "—"} / ${analysis?.priority ?? "—"} · службы: ${(analysis?.required_services ?? []).join(", ")}`,
        token
      )
    )
      return;
    if (!(await waitWhilePaused(token))) return;

    // Create incident
    const inc = await api.incidents.create({ call_id: call.id });
    if (!alive(token)) return;
    ctx.incidentId = inc.id;
    selectIncident(inc.id);
    await waitFor(() => getState().incidents.some((i) => i.id === inc.id), 10000, token);
    if (!alive(token) || !(await waitWhilePaused(token))) return;

    // STEP 3 — Dispatch Recommendation
    if (!step(3, "STEP 3 · Dispatch Recommendation: подбор ближайших свободных подразделений по дорожному ETA…", token))
      return;
    const recs = await api.incidents.recommend(inc.id);
    if (!alive(token)) return;
    const fireRec = recs.recommendations.find((r) => r.service === "fire");
    const ambRec = recs.recommendations.find((r) => r.service === "ambulance");
    if (!fireRec) throw new Error("нет доступной пожарной бригады");
    ctx.fireUnitName = fireRec.unit_name;
    const names = [fireRec.unit_name, ambRec?.unit_name].filter(Boolean).join(" + ");
    if (!step(3, `STEP 3 · Рекомендация: ${names}`, token)) return;
    if (!(await waitWhilePaused(token))) return;

    // STEP 4 — Smart Routing & Dispatch
    if (!step(4, "STEP 4 · Smart Routing: построение оптимального маршрута по дорожной сети…", token)) return;
    const dsp = await api.incidents.dispatch(
      inc.id,
      [fireRec.unit_id, ambRec?.unit_id].filter((x): x is number => Boolean(x)),
      "optimal"
    );
    if (!alive(token)) return;
    const fireDsp = dsp.dispatched.find((d) => d.unit_id === fireRec.unit_id);
    ctx.fireDispatchId = fireDsp?.dispatch_id ?? null;

    // STEP 5 — Unit Movement
    if (!step(5, "STEP 5 · Unit Movement (×4): подразделения движутся по дорожной геометрии…", token)) return;
    await api.sim.speed(4);
    await api.sim.resume();
    if (!alive(token)) return;
    const enRoute = await waitFor(
      () => {
        const i = getState().incidents.find((x) => x.id === inc.id);
        return Boolean(i?.dispatches.find((d) => d.status === "en_route" && d.route_method.startsWith("road_network")));
      },
      30000,
      token
    );
    if (!alive(token)) return;
    if (!enRoute) throw new Error("маршрут не построен");

    // STEP 6 — Road Closure (~30% progress)
    const reachedOrRecalc = await waitFor(
      () => (ctx.fireDispatchId != null && (progressTracker.get(ctx.fireDispatchId) ?? 0) >= 0.3) || recalcSeen,
      150000,
      token
    );
    if (!alive(token)) return;
    if (!reachedOrRecalc) throw new Error("подразделение не движется");

    if (!step(6, "STEP 6 · Road Closure (DEMO): обнаружено перекрытие на маршруте!", token)) return;
    if (!recalcSeen && ctx.fireDispatchId != null) {
      let fresh: SimState | null = null;
      try {
        fresh = await api.sim.state();
      } catch {
        /* ignore */
      }
      if ((fresh?.closures ?? 0) > 0) {
        recalcSeen = true;
      } else {
        await api.sim.closeRoad({
          dispatch_id: ctx.fireDispatchId,
          message: "Демо-перекрытие проспекта (DEMO)",
        });
      }
    }

    // STEP 7 — Dynamic Recalculation
    const gotRecalc = await waitFor(() => recalcSeen, 60000, token);
    if (!alive(token)) return;
    if (!gotRecalc) throw new Error("маршрут не пересчитан");
    const recalcEv = getState().events.find((e) => e.type === "route_recalculated");
    if (
      !step(
        7,
        `STEP 7 · ROUTE RECALCULATED: построен объездной маршрут. ${recalcEv?.message ?? ""}`,
        token
      )
    )
      return;
    if (!(await waitWhilePaused(token))) return;

    // STEP 8 — Arrival
    if (!step(8, "STEP 8 · Arrival: подразделения следуют по обновлённому маршруту на место…", token)) return;
    const arrived = await waitFor(
      () => {
        const i = getState().incidents.find((x) => x.id === inc.id);
        const list = i?.dispatches ?? [];
        return list.length > 0 && list.every((d) => d.status === "on_scene" || d.status === "completed" || d.status === "returned");
      },
      300000,
      token
    );
    if (!alive(token)) return;
    if (!arrived) throw new Error("подразделения не прибыли (таймаут)");

    // STEP 9 — Mission Completed
    if (!step(9, "STEP 9 · Mission Completed: завершение инцидента и формирование отчёта…", token)) return;
    const resolved = await api.incidents.resolve(inc.id);
    if (!alive(token)) return;
    const score = resolved.mission_result?.score ?? "—";
    setGuided({
      status: "done",
      step: TOTAL_STEPS,
      caption: `STEP 9 · Итог миссии: ${score}/100. Перестроение маршрута зафиксировано, все службы прибыли.`,
    });
  } catch (e) {
    fail(token, e instanceof Error ? e.message : String(e));
  }
}

export function startGuidedDemo() {
  runToken += 1;
  const token = runToken;
  isPaused = false;
  recalcSeen = false;
  progressTracker = new Map();
  unsub?.();
  unsub = onWsEvent((type, d) => {
    if (type === "unit_moving") {
      for (const m of d.moves || []) {
        if (m.dispatch_id != null) progressTracker.set(m.dispatch_id, m.progress ?? 0);
      }
    }
    if (type === "route_recalculated") recalcSeen = true;
  });
  setGuided({ active: true, status: "running", step: 1, totalSteps: TOTAL_STEPS, caption: "Запуск…", error: null });
  void run(token);
}

export function pauseGuidedDemo() {
  isPaused = true;
  void api.sim.pause().catch(() => undefined);
  setGuided({ status: "paused", caption: `${getState().guided.caption} (Пауза)` });
}

export function resumeGuidedDemo() {
  isPaused = false;
  void api.sim.resume().catch(() => undefined);
  setGuided({ status: "running", caption: getState().guided.caption.replace(/ \(Пауза\)$/, "") });
}

export function stopGuidedDemo() {
  runToken += 1;
  isPaused = false;
  unsub?.();
  unsub = null;
  void api.sim.stop().catch(() => undefined);
  setGuided({ status: "stopped", caption: "Демонстрация остановлена", error: null });
}

export function resetGuidedDemo() {
  runToken += 1;
  isPaused = false;
  unsub?.();
  unsub = null;
  clearMission();
  void api.demo.reset().catch(() => undefined);
  setGuided({ active: true, status: "stopped", step: 0, totalSteps: TOTAL_STEPS, caption: "Демо сброшено — нажмите Запустить", error: null });
}

export function restartGuidedDemo() {
  startGuidedDemo();
}

export function exitGuidedDemo() {
  stopGuidedDemo();
  setGuided({ active: false, status: "idle", step: 0, caption: "", error: null });
}
