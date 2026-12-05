// SKYNET QYZYLORDA — REST API client (relative URLs, proxied to :8000 in dev)
import type {
  AIAnalysis,
  AnalyticsSummary,
  CallOut,
  ClosureOut,
  IncidentOut,
  MapObjects,
  Recommendation,
  RouteOptionsResponse,
  RouteRecalc,
  ShiftReport,
  ShiftSummary,
  SimState,
  SyncPayload,
  UnitOut,
} from "../types";

async function http<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? typeof (data as any).detail === "string"
          ? (data as any).detail
          : JSON.stringify((data as any).detail)
        : res.statusText;
    throw new Error(`${res.status}: ${detail}`);
  }
  return data as T;
}

export const api = {
  health: () => http<any>("GET", "/api/health"),

  calls: {
    create: (body: { text: string; language?: string; caller_name?: string; scenario_id?: string }) =>
      http<CallOut>("POST", "/api/calls", body),
    list: () => http<CallOut[]>("GET", "/api/calls"),
    get: (id: number) => http<CallOut>("GET", `/api/calls/${id}`),
    reply: (id: number, question: string) =>
      http<{ answer: string; topic: string; known: boolean; exchange_count: number }>("POST", `/api/calls/${id}/reply`, {
        question,
      }),
    analyze: (id: number, body: { latitude?: number; longitude?: number; location_text?: string }) =>
      http<AIAnalysis>("POST", `/api/calls/${id}/analyze`, body),
    ignore: (id: number) => http<{ ok: boolean }>("POST", `/api/calls/${id}/ignore`),
  },

  incidents: {
    create: (body: { call_id: number; latitude?: number; longitude?: number; location_text?: string }) =>
      http<IncidentOut>("POST", "/api/incidents", body),
    list: () => http<IncidentOut[]>("GET", "/api/incidents"),
    get: (id: number) => http<IncidentOut>("GET", `/api/incidents/${id}`),
    recommend: (id: number) =>
      http<{ incident_id: number; recommendations: Recommendation[]; warnings: string[] }>(
        "GET",
        `/api/incidents/${id}/recommend`
      ),
    dispatch: (id: number, unit_ids: number[], mode: "fastest" | "shortest" | "optimal" = "optimal") =>
      http<{ dispatched: { dispatch_id: number; unit_id: number; eta_sec: number; distance_m: number; route_method: string; route_mode?: string }[] }>(
        "POST",
        `/api/incidents/${id}/dispatch`,
        { unit_ids, mode }
      ),
    cancelDispatch: (incidentId: number, dispatchId: number) =>
      http<{ ok: boolean; unit: string }>("POST", `/api/incidents/${incidentId}/dispatch/${dispatchId}/cancel`),
    resolve: (id: number) => http<IncidentOut>("POST", `/api/incidents/${id}/resolve`),
    events: (limit = 200) =>
      http<{ id: number; incident_id: number | null; type: string; message: string; created_at: string }[]>(
        "GET",
        `/api/incidents/events?limit=${limit}`
      ),
    reports: () => http<ShiftReport[]>("GET", "/api/incidents/reports"),
    dispatchAll: (id: number) =>
      http<{ dispatched: number[]; warnings: string[] }>("POST", `/api/incidents/${id}/dispatch-all`),
    routeOptions: (incidentId: number, unitId?: number) =>
      http<RouteOptionsResponse>("GET", `/api/incidents/${incidentId}/route-options${unitId ? `?unit_id=${unitId}` : ""}`),
    selectRoute: (dispatchId: number, points: [number, number][], mode: string) =>
      http<{ ok: boolean; dispatch_id: number; distance_m: number; eta_sec: number; mode: string }>(
        "POST",
        `/api/incidents/dispatches/${dispatchId}/select-route`,
        { points, mode }
      ),
  },

  routes: {
    list: () => http<any[]>("GET", "/api/routes"),
    calculate: (body: { start_lat: number; start_lng: number; end_lat: number; end_lng: number; mode?: string }) =>
      http<any>("POST", "/api/routes/calculate", body),
    compare: (body: { start_lat: number; start_lng: number; end_lat: number; end_lng: number }) =>
      http<{ options: any[]; closures_active: number }>("POST", "/api/routes/compare", body),
    recalculate: (dispatch_id: number, mode: "fastest" | "shortest" | "optimal" = "fastest") =>
      http<RouteRecalc>("POST", "/api/routes/recalculate", { dispatch_id, mode }),
  },

  units: {
    list: () => http<UnitOut[]>("GET", "/api/units"),
    recall: (id: number) => http<UnitOut>("POST", `/api/units/${id}/recall`),
  },

  map: {
    objects: () => http<MapObjects>("GET", "/api/map/objects"),
  },

  analytics: {
    summary: () => http<AnalyticsSummary>("GET", "/api/analytics/summary"),
  },

  shift: {
    summary: () => http<ShiftSummary>("GET", "/api/shift/summary"),
  },

  scenarios: {
    list: () =>
      http<{ id: string; name: string; description: string; call_count: number; has_dynamic_events: boolean }[]>(
        "GET",
        "/api/scenarios"
      ),
    start: (id: string) =>
      http<{ scenario_id: string; started: boolean; created_call_ids: number[]; scheduled_calls: number; message: string }>(
        "POST",
        `/api/scenarios/${id}/start`
      ),
  },

  sim: {
    state: () => http<SimState>("GET", "/api/simulation/state"),
    pause: () => http<SimState>("POST", "/api/simulation/pause"),
    resume: () => http<SimState>("POST", "/api/simulation/resume"),
    stop: () => http<SimState>("POST", "/api/simulation/stop"),
    speed: (multiplier: number) => http<SimState>("POST", "/api/simulation/speed", { multiplier }),
    reset: () => http<SimState>("POST", "/api/simulation/reset"),
    sync: () => http<SyncPayload>("GET", "/api/simulation/sync"),
    closures: () => http<{ closures: ClosureOut[]; count: number }>("GET", "/api/simulation/closures"),
    closeRoad: (body: { dispatch_id?: number; point?: [number, number]; message?: string }) =>
      http<{ closure: ClosureOut; recalculated: RouteRecalc[] }>("POST", "/api/simulation/close-road", body),
  },

  demo: {
    reset: () => http<{ ok: boolean; wiped_calls: number; wiped_incidents: number }>("POST", "/api/demo/reset"),
  },
};
