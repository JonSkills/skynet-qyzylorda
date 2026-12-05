// SKYNET QYZYLORDA — shared types (mirror of backend API contracts)

export type Category = "fire" | "accident" | "medical" | "crime" | "flood" | "infrastructure" | "other";
export type Priority = "critical" | "high" | "medium" | "low";
export type Service = "fire" | "ambulance" | "police" | "rescue";

export interface AIAnalysis {
  category: Category;
  priority: Priority;
  language: "ru" | "kk" | "other";
  summary: string;
  location_text: string | null;
  latitude: number | null;
  longitude: number | null;
  people_at_risk: boolean;
  injured_count: number | null;
  required_services: Service[];
  missing_information: string[];
  confidence: number;
  reasoning_summary: string;
  engine: "groq" | "fallback";
}

export interface DialogueTurn {
  question: string;
  answer: string;
  topic?: string;
  known?: boolean;
}

export interface CallOut {
  id: number;
  text: string;
  language: string;
  scenario_id: string | null;
  status: string;
  incident_id: number | null;
  caller_name: string | null;
  caller_language: string | null;
  analysis: AIAnalysis | null;
  dialogue?: DialogueTurn[];
  created_at: string;
}

export interface UnitOut {
  id: number;
  name: string;
  type: Service;
  latitude: number;
  longitude: number;
  base_latitude: number;
  base_longitude: number;
  status: "available" | "en_route" | "on_scene" | string;
  current_incident_id: number | null;
  speed_kmh: number;
}

export interface DispatchOut {
  id: number;
  incident_id: number;
  unit_id: number;
  status: "en_route" | "on_scene" | "cancelled" | "returned" | string;
  estimated_sec: number | null;
  distance_m: number | null;
  traveled_m?: number;
  route_method: string;
  route_mode?: string;
  route_id?: number | null;
  route_points: [number, number][];
  created_at: string | null;
  completed_at: string | null;
}

export interface IncidentEventOut {
  id: number;
  type: string;
  message: string;
  data: unknown;
  created_at: string;
}

export interface MissionResult {
  incident_id: number;
  category: string;
  priority: string;
  final_status: string;
  sim_duration_sec: number;
  first_arrival_sec: number | null;
  services_required: string[];
  services_dispatched: string[];
  services_missing?: string[];
  units_involved: string[];
  score: number;
  payment?: number;
  rep_reward?: number;
  score_breakdown: { criterion: string; points: number; comment: string }[];
  mistakes: string[];
  recommendations: string[];
  timeline: { t_sec: number; type: string; message: string }[];
}

export interface IncidentOut {
  id: number;
  description: string;
  category: Category;
  priority: Priority;
  language: string;
  summary: string | null;
  location_text: string | null;
  latitude: number | null;
  longitude: number | null;
  status: string;
  services_required: Service[];
  ai_engine: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  dispatches: DispatchOut[];
  units: UnitOut[];
  events: IncidentEventOut[];
  call_text: string | null;
  mission_result: MissionResult | null;
}

export interface RecommendationAlt {
  unit_id: number;
  unit_name: string;
  distance_m: number;
  eta_sec: number;
  route_method: string;
}

export interface Recommendation {
  service: Service;
  unit_id: number;
  unit_name: string;
  distance_m: number;
  eta_sec: number;
  eta_sim_sec?: number;
  route_method: string;
  reason?: string;
  alternatives?: RecommendationAlt[];
}

export interface AnalyticsSummary {
  total_incidents: number;
  active_incidents: number;
  resolved_incidents: number;
  by_category: Record<string, number>;
  by_priority: Record<string, number>;
  units_available: number;
  units_busy: number;
  avg_response_sec: number | null;
  repeat_calls: number;
  open_calls: number;
  total_calls: number;
  route_recalculations?: number;
  completed_scenarios?: number;
}

export interface SimState {
  state: "stopped" | "running" | "paused" | string;
  speed: number;
  sim_clock_sec: number;
  running_units: number;
  closures?: number;
  routing?: RoutingStatus;
}

export interface RoutingStatus {
  engine: string;
  osrm_configured: boolean;
  nodes?: number;
  edges?: number;
  demo: boolean;
}

export interface ClosureOut {
  id: string;
  point: [number, number];
  geo: [number, number][][]; // list of segments [[lat,lng],[lat,lng]]
  message: string;
  source: string;
  demo: boolean;
  created_at_clock: number;
}

export interface RouteOption {
  label: string;
  mode: string;
  points: [number, number][];
  distance_m: number;
  time_sec: number;
  eta_real_sec?: number;
  eta_sim_sec?: number;
  cost?: number;
  has_restrictions?: boolean;
  routing_provider?: string;
  recommended: boolean;
}

export interface RouteOptionsResponse {
  incident_id: number;
  unit_id: number;
  unit_name: string;
  unit_type: string;
  from: [number, number];
  to: [number, number];
  options: RouteOption[];
  routing: RoutingStatus;
}

export interface RouteRecalc {
  dispatch_id: number;
  unit_id: number;
  unit_name: string;
  unit_type: string;
  incident_id: number;
  closure_id: string;
  old_route: [number, number][];
  new_route: [number, number][];
  old_remaining_m: number;
  new_distance_m: number;
  old_eta_sec: number | null;
  new_eta_sec: number | null;
  message: string;
}

export type GuidedStatus = "idle" | "running" | "paused" | "stopped" | "done" | "error";

export interface GuidedState {
  active: boolean;
  status: GuidedStatus;
  step: number;
  totalSteps: number;
  caption: string;
  error: string | null;
}

export interface MapObjectProps {
  layer: string;
  name: string;
  kind: string;
  demo: boolean;
}

export interface MapObjects {
  center: [number, number];
  zoom: number;
  geojson: {
    metadata: { sources: Record<string, string>; note: string };
    features: { type: string; properties: MapObjectProps; geometry: { type: string; coordinates: unknown } }[];
  };
  sources: Record<string, string>;
}

export interface SyncPayload {
  sim: SimState;
  incidents: IncidentOut[];
  calls: CallOut[];
  units: UnitOut[];
  events: { id: number; incident_id: number | null; type: string; message: string; created_at: string }[];
}

export interface ShiftSummary {
  money: { income: number; fines: number; mistakes: number; salary: number; maintenance: number; profit: number };
  reputation: number;
  efficiency_pct: number;
  stats: { resolved: number; active: number; in_queue: number; ignored: number; total_calls: number };
  rules: {
    payout: Record<string, number>;
    fine_ignored_call: number;
    fine_uncovered_service: number;
    cost_cancelled_dispatch: number;
    salary_per_dispatch: number;
    maintenance_per_dispatch: number;
  };
}

export interface ShiftReport {
  id: number;
  category: string;
  priority: string;
  location_text: string | null;
  resolved_at: string | null;
  payment: number;
  rep_reward: number;
  services_missing: string[];
  units: string[];
}

export interface WsEvent {
  type: string;
  ts: string;
  data: any;
}

export const CATEGORY_META: Record<Category, { label: string; color: string; icon: string }> = {
  fire: { label: "Пожар", color: "#ef4444", icon: "🔥" },
  accident: { label: "ДТП", color: "#f59e0b", icon: "🚗" },
  medical: { label: "Медвызов", color: "#22d3ee", icon: "🚑" },
  crime: { label: "Преступление", color: "#a855f7", icon: "🚨" },
  flood: { label: "Затопление", color: "#3b82f6", icon: "🌊" },
  infrastructure: { label: "Инфраструктура", color: "#94a3b8", icon: "🏗️" },
  other: { label: "Другое", color: "#64748b", icon: "❓" },
};

export const PRIORITY_META: Record<Priority, { label: string; color: string; rank: number }> = {
  critical: { label: "CRITICAL", color: "#ef4444", rank: 0 },
  high: { label: "HIGH", color: "#f97316", rank: 1 },
  medium: { label: "MEDIUM", color: "#f59e0b", rank: 2 },
  low: { label: "LOW", color: "#22c55e", rank: 3 },
};

export const SERVICE_META: Record<Service, { label: string; color: string; abbr: string }> = {
  fire: { label: "Пожарная", color: "#dc2626", abbr: "ПЖ" },
  ambulance: { label: "Скорая", color: "#059669", abbr: "СМП" },
  police: { label: "Полиция", color: "#2563eb", abbr: "ПЛ" },
  rescue: { label: "Спасатели", color: "#d97706", abbr: "СПС" },
};

export const STATUS_META: Record<string, { label: string; color: string }> = {
  new: { label: "Новое", color: "#3b82f6" },
  in_progress: { label: "На линии", color: "#22d3ee" },
  linked: { label: "Связан", color: "#22c55e" },
  closed: { label: "Закрыт", color: "#64748b" },
  ignored: { label: "Игнор", color: "#ef4444" },
  analyzing: { label: "Анализ", color: "#22d3ee" },
  awaiting_dispatch: { label: "Ожидает наряд", color: "#f59e0b" },
  dispatched: { label: "Бригады в пути", color: "#a855f7" },
  responding: { label: "На месте", color: "#22c55e" },
  resolved: { label: "Завершено", color: "#64748b" },
  available: { label: "Свободна", color: "#22c55e" },
  en_route: { label: "В пути", color: "#f59e0b" },
  on_scene: { label: "На месте", color: "#ef4444" },
  returned: { label: "На базе", color: "#22c55e" },
  cancelled: { label: "Отменено", color: "#64748b" },
};
