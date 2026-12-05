// SKYNET QYZYLORDA — global store (module-level, useSyncExternalStore)
import { useSyncExternalStore } from "react";
import { api } from "./services/api";
import { emitWsEvent } from "./services/guidedEvents";
import type {
  AnalyticsSummary,
  CallOut,
  ClosureOut,
  GuidedState,
  IncidentOut,
  MapObjects,
  MissionResult,
  RouteOptionsResponse,
  ShiftReport,
  ShiftSummary,
  SimState,
  SyncPayload,
  UnitOut,
} from "./types";

export interface Toast {
  id: number;
  kind: "info" | "warn" | "critical" | "ok";
  text: string;
}

export interface NotificationItem {
  id: number;
  kind: Toast["kind"];
  text: string;
  ts: string;
}

export interface RecalcTrace {
  dispatch_id: number;
  incident_id: number;
  unit_id: number;
  unit_name: string;
  closure_id: string;
  old_route: [number, number][];
  new_route: [number, number][];
  message: string;
  new_eta_sec: number | null;
  old_eta_sec: number | null;
}

export interface UnitLiveMeta {
  remaining_m: number;
  eta_sec: number;
  eta_sim_sec: number;
  progress: number;
}

export interface AppState {
  connected: boolean;
  aiEngine: "groq" | "fallback";
  demoMode: boolean;
  sim: SimState;
  calls: CallOut[];
  incidents: IncidentOut[];
  units: UnitOut[];
  events: { id: number; incident_id: number | null; type: string; message: string; created_at: string }[];
  analytics: AnalyticsSummary | null;
  shift: ShiftSummary | null;
  reports: ShiftReport[];
  map: MapObjects | null;
  selectedCallId: number | null;
  selectedIncidentId: number | null;
  selectedUnitId: number | null;
  pickMode: boolean;
  pickedPoint: [number, number] | null;
  toasts: Toast[];
  notifications: NotificationItem[];
  lastMission: (MissionResult & { summary?: string }) | null;
  bootstrapped: boolean;
  closures: ClosureOut[];
  recalcTraces: RecalcTrace[];
  lastRecalcNotice: RecalcTrace | null;
  unitLiveMeta: Record<number, UnitLiveMeta>;
  routeOptions: RouteOptionsResponse | null;
  selectedRouteLabel: string | null;
  guided: GuidedState;
  // UI state
  leftOpen: boolean;
  bottomOpen: boolean;
  rightOpen: boolean;
  mobileTab: "calls" | "incidents" | "dispatch" | "units" | "events";
  helpOpen: boolean;
  tutorialOpen: boolean;
  analyticsOpen: boolean;
  shiftOpen: boolean;
  mapFocusTick: number;
}

let state: AppState = {
  connected: false,
  aiEngine: "fallback",
  demoMode: true,
  sim: { state: "stopped", speed: 2, sim_clock_sec: 0, running_units: 0 },
  calls: [],
  incidents: [],
  units: [],
  events: [],
  analytics: null,
  shift: null,
  reports: [],
  map: null,
  selectedCallId: null,
  selectedIncidentId: null,
  selectedUnitId: null,
  pickMode: false,
  pickedPoint: null,
  toasts: [],
  notifications: [],
  lastMission: null,
  bootstrapped: false,
  closures: [],
  recalcTraces: [],
  lastRecalcNotice: null,
  unitLiveMeta: {},
  routeOptions: null,
  selectedRouteLabel: null,
  guided: { active: false, status: "idle", step: 0, totalSteps: 9, caption: "", error: null },
  leftOpen: true,
  rightOpen: true,
  bottomOpen: true,
  mobileTab: "calls",
  helpOpen: false,
  tutorialOpen: false,
  analyticsOpen: false,
  shiftOpen: false,
  mapFocusTick: 0,
};

const listeners = new Set<() => void>();

function setState(patch: Partial<AppState>) {
  state = { ...state, ...patch };
  listeners.forEach((l) => l());
}

export function getState(): AppState {
  return state;
}

export function useApp(): AppState {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => state
  );
}

let toastSeq = 1;
export function pushToast(kind: Toast["kind"], text: string) {
  const id = toastSeq++;
  const t: Toast = { id, kind, text };
  const notif: NotificationItem = {
    id,
    kind,
    text,
    ts: new Date().toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
  };
  setState({
    toasts: [...state.toasts, t].slice(-5),
    notifications: [notif, ...state.notifications].slice(0, 30),
  });
  setTimeout(() => {
    setState({ toasts: state.toasts.filter((x) => x.id !== t.id) });
  }, 6000);
}

export function clearNotifications() {
  setState({ notifications: [] });
}

export function selectCall(id: number | null) {
  // Клик по входящему вызову открывает чат с заявителем в правой колонке
  if (id == null) {
    setState({ selectedCallId: id });
    return;
  }
  setState({ selectedCallId: id, rightOpen: true, mobileTab: "dispatch" });
}
export function setMobileTab(t: "calls" | "incidents" | "dispatch" | "units" | "events") {
  setState({ mobileTab: t });
}
export function selectIncident(id: number | null) {
  setState({ selectedIncidentId: id, selectedUnitId: null });
}
export function selectUnit(id: number | null) {
  setState({ selectedUnitId: id });
}
export function centerMapOnCity() {
  setState({ mapFocusTick: state.mapFocusTick + 1, selectedIncidentId: null, selectedUnitId: null });
}
export function dismissRecalcNotice() {
  setState({ lastRecalcNotice: null });
}
export function setAnalyticsOpen(v: boolean) {
  setState({ analyticsOpen: v });
}

export function setShiftOpen(v: boolean) {
  setState({ shiftOpen: v });
}

export function setPickMode(v: boolean) {
  setState({ pickMode: v, pickedPoint: v ? state.pickedPoint : null });
}
export function setPickedPoint(pt: [number, number] | null) {
  setState({ pickedPoint: pt, pickMode: pt ? false : state.pickMode });
}

export function setConnected(v: boolean) {
  setState({ connected: v });
}

export function clearMission() {
  setState({ lastMission: null });
}

export function setLeftOpen(v: boolean) {
  setState({ leftOpen: v });
}
export function setRightOpen(v: boolean) {
  setState({ rightOpen: v });
}
export function setBottomOpen(v: boolean) {
  setState({ bottomOpen: v });
}
export function setHelpOpen(v: boolean) {
  setState({ helpOpen: v });
}
export function setTutorialOpen(v: boolean) {
  if (v && window) {
    try {
      localStorage.setItem("skynet_tutorial_done", "1");
    } catch {
      /* ignore */
    }
  }
  setState({ tutorialOpen: v });
}

export function setRouteOptions(ro: RouteOptionsResponse | null, selectedLabel?: string | null) {
  setState({ routeOptions: ro, selectedRouteLabel: selectedLabel ?? (ro?.options.find((o) => o.recommended)?.label ?? null) });
}

export function setSelectedRouteLabel(label: string | null) {
  setState({ selectedRouteLabel: label });
}

export function setGuided(patch: Partial<GuidedState>) {
  setState({ guided: { ...state.guided, ...patch } });
}
export function hasSeenTutorial(): boolean {
  try {
    return localStorage.getItem("skynet_tutorial_done") === "1";
  } catch {
    return true;
  }
}

function upsertCall(c: CallOut) {
  const rest = state.calls.filter((x) => x.id !== c.id);
  setState({ calls: [c, ...rest] });
}
function upsertIncident(i: IncidentOut) {
  const rest = state.incidents.filter((x) => x.id !== i.id);
  setState({ incidents: [i, ...rest] });
}

function applySync(s: SyncPayload) {
  setState({
    sim: s.sim,
    incidents: s.incidents,
    calls: s.calls,
    units: s.units,
    events: s.events,
  });
  void refreshAnalytics();
  void refreshClosures();
}

export async function refreshClosures() {
  try {
    const c = await api.sim.closures();
    setState({ closures: c.closures });
  } catch {
    /* ignore */
  }
}

export async function refreshAnalytics() {
  try {
    const a = await api.analytics.summary();
    setState({ analytics: a });
  } catch {
    /* ignore */
  }
}

export async function refreshIncidents() {
  try {
    const list = await api.incidents.list();
    setState({ incidents: list });
  } catch {
    /* ignore */
  }
}

export async function refreshUnits() {
  try {
    const list = await api.units.list();
    setState({ units: list });
  } catch {
    /* ignore */
  }
}

export async function refreshEvents() {
  try {
    const evs = await api.incidents.events();
    setState({ events: evs });
  } catch {
    /* ignore */
  }
}

export async function refreshShift() {
  try {
    const [shift, reports] = await Promise.all([api.shift.summary(), api.incidents.reports()]);
    setState({ shift, reports });
  } catch {
    /* ignore */
  }
}

/** Full bootstrap: map objects + sync + analytics + sim state */
export async function bootstrap() {
  try {
    const [map, sync, health] = await Promise.all([api.map.objects(), api.sim.sync(), api.health()]);
    setState({ map, aiEngine: health.ai_engine as "groq" | "fallback", demoMode: health.demo_mode });
    applySync(sync);
    setState({ bootstrapped: true });
    void refreshShift();
  } catch (e) {
    pushToast("critical", `Backend недоступен: ${e instanceof Error ? e.message : String(e)}`);
    setState({ bootstrapped: true });
  }
}

/** Handle a WebSocket event */
export function handleWsEvent(ev: { type: string; data?: any }) {
  const d = ev.data || {};
  emitWsEvent(ev.type, d);
  switch (ev.type) {
    case "hello":
      void bootstrap();
      break;
    case "sync":
      applySync(d);
      break;
    case "new_call":
      upsertCall(d);
      pushToast("info", `Новое обращение: ${d.caller_name || "заявитель"}`);
      // новый вызов без выбранного — сразу показываем чат с заявителем
      if (state.selectedCallId == null) {
        setState({ selectedCallId: d.id, rightOpen: true, mobileTab: "dispatch" });
      }
      void refreshAnalytics();
      break;
    case "call_reply": {
      if (d.call) {
        const idx = state.calls.findIndex((x) => x.id === d.call.id);
        if (idx >= 0) {
          const calls = [...state.calls];
          calls[idx] = d.call;
          setState({ calls });
        } else {
          upsertCall(d.call);
        }
      }
      break;
    }
    case "call_ignored": {
      const c = state.calls.find((x) => x.id === d.call_id);
      if (c) upsertCall({ ...c, status: "ignored" });
      pushToast("warn", `Обращение #${d.call_id} проигнорировано (−$штраф)`);
      void refreshShift();
      void refreshEvents();
      break;
    }
    case "ai_analysis_completed":
      upsertCall({ ...(state.calls.find((c) => c.id === d.call_id) as CallOut), analysis: d.analysis });
      break;
    case "incident_created":
      upsertIncident(d);
      selectIncident(d.id);
      pushToast("warn", `Происшествие #${d.id} создано (${d.category}/${d.priority})`);
      void refreshAnalytics();
      void refreshEvents();
      break;
    case "incident_updated":
      upsertIncident(d);
      break;
    case "incident_resolved":
      upsertIncident(d);
      if (d.mission_result) {
        setState({ lastMission: { ...d.mission_result, summary: d.summary || d.description } });
      }
      void refreshUnits();
      void refreshAnalytics();
      void refreshEvents();
      void refreshShift();
      break;
    case "unit_dispatched":
      void refreshIncidents();
      void refreshUnits();
      void refreshEvents();
      break;
    case "unit_moving": {
      const units = [...state.units];
      const live = { ...state.unitLiveMeta };
      for (const m of d.moves || []) {
        const i = units.findIndex((u) => u.id === m.unit_id);
        if (i >= 0) units[i] = { ...units[i], latitude: m.lat, longitude: m.lng };
        live[m.unit_id] = {
          remaining_m: m.remaining_m ?? 0,
          eta_sec: m.eta_sec ?? 0,
          eta_sim_sec: m.eta_sim_sec ?? m.eta_sec ?? 0,
          progress: m.progress ?? 0,
        };
      }
      setState({ units, unitLiveMeta: live, sim: { ...state.sim, sim_clock_sec: d.clock ?? state.sim.sim_clock_sec } });
      break;
    }
    case "unit_arrived": {
      const live = { ...state.unitLiveMeta };
      delete live[d.unit_id];
      setState({ unitLiveMeta: live });
      pushToast("ok", `${d.unit_name} на месте (инцидент #${d.incident_id})`);
      void refreshIncidents();
      void refreshUnits();
      void refreshEvents();
      break;
    }
    case "dispatch_cancelled":
      void refreshIncidents();
      void refreshUnits();
      void refreshEvents();
      break;
    case "unit_recalled":
      void refreshUnits();
      void refreshEvents();
      break;
    case "dynamic_event":
      pushToast("warn", d.message || "Динамическое событие");
      void refreshIncidents();
      void refreshEvents();
      break;
    case "road_closure":
    case "road_closure_added": {
      const cl: ClosureOut = d.closure;
      if (cl) {
        setState({ closures: [...state.closures.filter((c) => c.id !== cl.id), cl] });
        if (ev.type === "road_closure") {
          pushToast("critical", `ПЕРЕКРЫТИЕ ДОРОГИ (${cl.id}, DEMO): ${cl.message}`);
        }
        // событие попадает в Журнал событий (нижняя панель)
        void refreshEvents();
      }
      break;
    }
    case "route_recalculated": {
      const trace: RecalcTrace = {
        dispatch_id: d.dispatch_id,
        incident_id: d.incident_id,
        unit_id: d.unit_id,
        unit_name: d.unit_name || `unit#${d.unit_id}`,
        closure_id: d.closure_id || "CLOSURE",
        old_route: d.old_route || [],
        new_route: d.new_route || [],
        message: d.message || "Маршрут пересчитан",
        new_eta_sec: d.new_eta_sec ?? null,
        old_eta_sec: d.old_eta_sec ?? null,
      };
      setState({
        recalcTraces: [...state.recalcTraces.filter((x) => x.dispatch_id !== trace.dispatch_id), trace],
        lastRecalcNotice: trace,
      });
      pushToast("warn", `ROUTE RECALCULATED — ${trace.message}`);
      void refreshIncidents();
      void refreshEvents();
      void refreshAnalytics();
      break;
    }
    case "route_updated":
    case "route_created":
      if (ev.type === "route_updated") {
        pushToast("info", `Маршрут обновлён: ${d.unit_name} (${(d.mode || "").toUpperCase()})`);
      }
      void refreshIncidents();
      void refreshEvents();
      break;
    case "simulation_paused":
    case "simulation_stopped":
    case "simulation_resumed":
    case "simulation_speed":
    case "simulation_reset":
      setState({
        sim: d,
        ...(ev.type === "simulation_reset"
          ? { recalcTraces: [], lastRecalcNotice: null, unitLiveMeta: {}, closures: [], routeOptions: null }
          : {}),
      });
      if (ev.type === "simulation_reset") void bootstrap();
      break;
    case "scenario_started":
      pushToast("info", d.message || "Сценарий запущен");
      void bootstrap();
      break;
    case "demo_reset":
      setState({
        recalcTraces: [],
        lastRecalcNotice: null,
        unitLiveMeta: {},
        closures: [],
        routeOptions: null,
        selectedCallId: null,
        selectedIncidentId: null,
        selectedUnitId: null,
        mobileTab: "calls",
      });
      pushToast("ok", `DEMO сброшено (вызв.: ${d.wiped_calls}, инцид.: ${d.wiped_incidents})`);
      void bootstrap();
      break;
    case "mission_completed":
      if (d && d.score != null) setState({ lastMission: { ...d, summary: state.incidents.find((i) => i.id === d.incident_id)?.summary } });
      break;
    default:
      break;
  }
}
