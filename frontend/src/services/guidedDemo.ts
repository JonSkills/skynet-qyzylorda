// SKYNET QYZYLORDA — GUIDED DEMO orchestrator.
//
// One-button reproducible demo (60–90 s at x4):
//   fire scenario -> incoming call -> AI analysis -> incident ->
//   smart dispatch (fire + ambulance) -> road-network routes -> movement ->
//   DEMO road closure -> automatic route recalculation -> arrival -> result.
//
// The orchestrator drives the public REST API and reacts to WebSocket events.
// STOP cancels the run (token) and pauses the simulation; RESTART wipes demo
// state and starts over.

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

const TOTAL_STEPS = 10;
const SCENARIO_ID = "fire_residential";

let runToken = 0;
let unsub: (() => void) | null = null;
let progressTracker = new Map<number, number>(); // dispatch_id -> progress 0..1
let recalcSeen = false;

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
  setGuided({ status: "error", error: msg, caption: `Ошибка: ${msg}` });
  pushToast("critical", `Guided demo: ${msg}`);
}

function waitFor(pred: () => boolean, ms: number, token: number): Promise<boolean> {
  return new Promise((resolve) => {
    const t0 = Date.now();
    const iv = window.setInterval(() => {
      if (!alive(token)) {
        window.clearInterval(iv);
        resolve(false);
        return;
      }
      if (pred()) {
        window.clearInterval(iv);
        resolve(true);
        return;
      }
      if (Date.now() - t0 > ms) {
        window.clearInterval(iv);
        resolve(false);
      }
    }, 400);
  });
}

async function run(token: number) {
  const ctx: Ctx = { callId: null, incidentId: null, fireDispatchId: null, fireUnitName: "" };
  try {
    // 1 — reset + scenario start
    if (!step(1, "Загрузка демо-сценария «Пожар в жилом доме»…", token)) return;
    clearMission(); // укрываем модалку результата предыдущего запуска
    await api.demo.reset();
    if (!alive(token)) return;
    await api.scenarios.start(SCENARIO_ID);
    if (!alive(token)) return;

    // 2 — wait for the incoming call
    if (!step(2, "Ожидаем входящее обращение…", token)) return;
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

    // 3 — AI analysis
    if (!step(3, "AI анализирует обращение…", token)) return;
    await api.calls.analyze(call.id, {});
    const gotAnalysis = await waitFor(
      () => Boolean(getState().calls.find((c) => c.id === call.id)?.analysis),
      60000,
      token
    );
    if (!alive(token)) return;
    if (!gotAnalysis) throw new Error("AI-анализ не завершён");
    const analysis = getState().calls.find((c) => c.id === call.id)?.analysis;
    if (!step(4, `AI: ${analysis?.category ?? "—"} / ${analysis?.priority ?? "—"}, службы: ${(analysis?.required_services ?? []).join(", ")}. Создаём происшествие…`, token)) return;

    // 4 — create incident at the scenario point
    const inc = await api.incidents.create({ call_id: call.id });
    if (!alive(token)) return;
    ctx.incidentId = inc.id;
    selectIncident(inc.id);
    await waitFor(() => getState().incidents.some((i) => i.id === inc.id), 10000, token);
    if (!alive(token)) return;

    // 5 — recommend units (road-network ETAs)
    if (!step(5, "Подбор подразделений: расчёт дорожных маршрутов и ETA…", token)) return;
    const recs = await api.incidents.recommend(inc.id);
    if (!alive(token)) return;
    const fireRec = recs.recommendations.find((r) => r.service === "fire");
    const ambRec = recs.recommendations.find((r) => r.service === "ambulance");
    if (!fireRec) throw new Error("нет доступной пожарной бригады");
    ctx.fireUnitName = fireRec.unit_name;
    const names = [fireRec.unit_name, ambRec?.unit_name].filter(Boolean).join(" + ");
    if (!step(6, `Назначаем: ${names} (по минимальному ETA по дорогам)`, token)) return;

    // 6 — dispatch
    const dsp = await api.incidents.dispatch(inc.id, [fireRec.unit_id, ambRec?.unit_id].filter((x): x is number => Boolean(x)));
    if (!alive(token)) return;
    const fireDsp = dsp.dispatched.find((d) => d.unit_id === fireRec.unit_id);
    ctx.fireDispatchId = fireDsp?.dispatch_id ?? null;

    // 7 — start simulation x4, wait for road route
    if (!step(7, "Симуляция ×4 — подразделения движутся по дорожному маршруту…", token)) return;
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

    // 8 — DEMO closure when the fire unit is ~30% of the way (or the scenario event fires first)
    if (!step(8, "Ожидаем ~30% пути… затем демо-перекрытие дороги", token)) return;
    const reachedOrRecalc = await waitFor(
      () => (ctx.fireDispatchId != null && (progressTracker.get(ctx.fireDispatchId) ?? 0) >= 0.3) || recalcSeen,
      150000,
      token
    );
    if (!alive(token)) return;
    if (!reachedOrRecalc) throw new Error("подразделение не движется");
    if (!recalcSeen && ctx.fireDispatchId != null) {
      // Race guard: the scenario's own road_block event may have created the
      // closure within the last ~1 s (loop snapshots are 1 Hz) — re-check fresh.
      let fresh: SimState | null = null;
      try {
        fresh = await api.sim.state();
      } catch {
        /* ignore — fall back to the loop snapshot */
      }
      if (fresh?.closures?.length) {
        recalcSeen = true;
      } else if (!step(8, "ПЕРЕКРЫТИЕ ДОРОГИ (DEMO) — SKYNET перестраивает маршрут…", token)) {
        return;
      } else {
        await api.sim.closeRoad({
          dispatch_id: ctx.fireDispatchId,
          message: "Демо-перекрытие проспекта (DEMO)",
        });
      }
    }
    const gotRecalc = await waitFor(() => recalcSeen, 60000, token);
    if (!alive(token)) return;
    if (!gotRecalc) throw new Error("маршрут не пересчитан");
    const recalcEv = getState().events.find((e) => e.type === "route_recalculated");
    if (!step(9, `ROUTE RECALCULATED — маршрут перестроен через обход. ${recalcEv?.message ?? ""}`, token)) return;

    // 9 — wait for all units on scene
    if (!step(9, "Ожидаем прибытия подразделений…", token)) return;
    const arrived = await waitFor(
      () => {
        const i = getState().incidents.find((x) => x.id === inc.id);
        const dsp = i?.dispatches ?? [];
        return dsp.length > 0 && dsp.every((d) => d.status === "on_scene" || d.status === "completed" || d.status === "returned");
      },
      300000,
      token
    );
    if (!alive(token)) return;
    if (!arrived) throw new Error("подразделения не прибыли (таймаут)");

    // 10 — resolve & show the mission result
    if (!step(10, "Завершаем происшествие и формируем результат миссии…", token)) return;
    const resolved = await api.incidents.resolve(inc.id);
    if (!alive(token)) return;
    const score = resolved.mission_result?.score ?? "—";
    setGuided({
      status: "done",
      step: TOTAL_STEPS,
      caption: `Готово. Итог миссии: ${score}/100. AI-анализ → диспетчеризация → дорожные маршруты → перекрытие → перестроение → прибытие.`,
    });
  } catch (e) {
    fail(token, e instanceof Error ? e.message : String(e));
  }
}

export function startGuidedDemo() {
  runToken += 1;
  const token = runToken;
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

export function stopGuidedDemo() {
  runToken += 1;
  unsub?.();
  unsub = null;
  void api.sim.stop().catch(() => undefined);
  setGuided({ status: "stopped", caption: "Демонстрация остановлена", error: null });
}

export function restartGuidedDemo() {
  startGuidedDemo();
}

export function exitGuidedDemo() {
  stopGuidedDemo();
  setGuided({ active: false, status: "idle", step: 0, caption: "", error: null });
}
