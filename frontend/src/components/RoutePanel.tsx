// SMART ROUTING panel: compare Route A/B/C (fastest / shortest / optimal /
// alternatives) with distance and SIMULATION ETA, pick one manually.
// The picked route is drawn on the map and applied to the active dispatch.
import { useEffect, useRef, useState } from "react";
import { Loader2, Route as RouteIcon, Zap } from "lucide-react";
import { api } from "../services/api";
import { pushToast, setSelectedRouteLabel, setRouteOptions, useApp } from "../store";
import type { RouteOption } from "../types";

const MODE_LABEL: Record<string, string> = {
  fastest: "FASTEST",
  shortest: "SHORTEST",
  optimal: "OPTIMAL",
  alternative_1: "ALT · A2",
  alternative_2: "ALT · A3",
};

function fmtEta(sec: number | null | undefined) {
  if (sec == null) return "—";
  if (sec < 90) return `~${Math.round(sec)} с`;
  return `~${Math.round((sec / 60) * 10) / 10} мин`;
}

export default function RoutePanel() {
  const { incidents, selectedIncidentId, routeOptions, selectedRouteLabel } = useApp();
  const inc = incidents.find((i) => i.id === selectedIncidentId) ?? null;
  const [loading, setLoading] = useState(false);
  const [applying, setApplying] = useState(false);
  const autoLoadedFor = useRef<number | null>(null);

  const activeDispatches = inc ? inc.dispatches.filter((d) => d.status === "en_route") : [];
  const optionsUnit = routeOptions?.unit_id;

  async function load(unitId?: number) {
    if (!inc) return;
    setLoading(true);
    try {
      const ro = await api.incidents.routeOptions(inc.id, unitId);
      setRouteOptions(ro);
    } catch (e) {
      setRouteOptions(null);
      pushToast("warn", `Маршруты: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setLoading(false);
    }
  }

  // auto-load once when units are on the road (the dispatcher sees options immediately)
  useEffect(() => {
    if (!inc) {
      autoLoadedFor.current = null;
      return;
    }
    if (activeDispatches.length > 0 && autoLoadedFor.current !== inc.id) {
      autoLoadedFor.current = inc.id;
      const fire = activeDispatches[0];
      void load(fire.unit_id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inc?.id, activeDispatches.length]);

  if (!inc) return null;

  async function pick(opt: RouteOption) {
    if (!routeOptions) return;
    setSelectedRouteLabel(opt.label);
    const dsp = inc!.dispatches.find((d) => d.unit_id === routeOptions.unit_id && d.status === "en_route");
    if (!dsp) {
      pushToast("info", `Выбран маршрут ${opt.label} (${MODE_LABEL[opt.mode] ?? opt.mode}). Применится к ${routeOptions.unit_name} после/при назначении.`);
      return;
    }
    setApplying(true);
    try {
      await api.incidents.selectRoute(dsp.id, opt.points, opt.mode);
      pushToast("ok", `Маршрут ${opt.label} (${MODE_LABEL[opt.mode] ?? opt.mode}) назначен: ${routeOptions.unit_name}`);
    } catch (e) {
      pushToast("critical", `Выбор маршрута: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setApplying(false);
    }
  }

  const noActiveAndNoOptions = activeDispatches.length === 0 && !routeOptions;

  return (
    <div className="border-t border-cc-border/70 pt-1.5">
      <div className="flex items-center gap-2 mb-1.5">
        <RouteIcon size={13} className="text-cc-cyan" />
        <span className="text-[9px] font-bold tracking-wider text-slate-300">SMART ROUTING · Route A/B/C</span>
        {routeOptions && (
          <span className="text-[9px] text-slate-500 truncate">→ {routeOptions.unit_name}</span>
        )}
        <div className="flex-1" />
        <button
          onClick={() => void load(optionsUnit)}
          disabled={loading || inc.status === "resolved"}
          className="px-2 py-0.5 rounded bg-cc-cyan/10 border border-cc-cyan/40 text-cc-cyan text-[9px] font-semibold hover:bg-cc-cyan/20 disabled:opacity-40 flex items-center gap-1"
        >
          {loading ? <Loader2 size={10} className="animate-spin" /> : <Zap size={10} />}
          {loading ? "Расчёт…" : "Сравнить маршруты"}
        </button>
      </div>

      {noActiveAndNoOptions && (
        <div className="text-[9px] text-slate-500 px-1 pb-1">
          Маршруты рассчитываются по дорожной сети (Dijkstra, DEMO-граф Кызылорды). Нажмите «Сравнить маршруты» —
          или дождитесь выезда бригад: варианты появятся автоматически.
        </div>
      )}

      {routeOptions && (
        <div className="space-y-1">
          {routeOptions.options.map((opt) => {
            const selected = selectedRouteLabel === opt.label;
            return (
              <button
                key={opt.label}
                onClick={() => void pick(opt)}
                disabled={applying}
                className={`w-full flex items-center gap-2 px-2 py-1.5 rounded border text-left transition-colors ${
                  selected
                    ? "border-cc-cyan bg-cc-cyan/10"
                    : opt.recommended
                      ? "border-cc-border bg-cc-panel2 hover:border-cc-cyan/50"
                      : "border-cc-border/60 bg-cc-panel2/50 hover:border-cc-cyan/40"
                }`}
              >
                <span
                  className={`w-5 h-5 rounded flex items-center justify-center text-[10px] font-bold shrink-0 ${
                    selected ? "bg-cc-cyan text-cc-bg" : opt.recommended ? "bg-cc-cyan/20 text-cc-cyan" : "bg-cc-border text-slate-400"
                  }`}
                >
                  {opt.label}
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded text-[8px] font-bold tracking-wider shrink-0 ${
                    opt.mode === "fastest"
                      ? "bg-emerald-500/15 text-emerald-400"
                      : opt.mode === "shortest"
                        ? "bg-blue-500/15 text-blue-400"
                        : opt.mode === "optimal"
                          ? "bg-amber-500/15 text-amber-400"
                          : "bg-slate-500/15 text-slate-400"
                  }`}
                >
                  {MODE_LABEL[opt.mode] ?? opt.mode}
                </span>
                <span className="flex-1 text-right text-[10px] text-slate-300 font-mono tabular-nums">
                  {Math.round(opt.distance_m / 100) / 10} км
                  {opt.has_restrictions ? <span className="ml-1 text-[8px] text-amber-400">⚠огр.</span> : null}
                </span>
                <span className="w-[82px] text-right text-[10px] text-cc-cyan font-mono tabular-nums" title="SIMULATED ETA (ускоренная модель)">
                  {fmtEta(opt.eta_sim_sec ?? opt.time_sec)} <span className="text-[7px] text-slate-500">SIM</span>
                </span>
                {opt.recommended && (
                  <span className="text-[8px] px-1 rounded bg-emerald-500/15 text-emerald-400 font-bold shrink-0">РЕКО</span>
                )}
              </button>
            );
          })}
          <div className="flex items-center justify-between px-1 pt-0.5">
            <span className="text-[8px] text-slate-500 tracking-wider">SIMULATED ETA (демо-скорости)</span>
            <span className="text-[8px] text-slate-600">
              {routeOptions.routing?.engine ?? ""}
              {routeOptions.routing?.edges ? ` · ${routeOptions.routing.edges} seg` : ""}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
