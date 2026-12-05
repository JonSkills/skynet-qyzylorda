import { useEffect, useState } from "react";
import { Ban, CheckCircle2, Navigation, Send, XCircle } from "lucide-react";
import { api } from "../services/api";
import { pushToast, selectIncident, useApp } from "../store";
import { CATEGORY_META, PRIORITY_META, SERVICE_META, STATUS_META } from "../types";
import type { Recommendation, Service } from "../types";
import RoutePanel from "./RoutePanel";

function routeBadge(method: string) {
  if (method === "osrm") return { label: "OSRM", cls: "bg-emerald-500/15 text-emerald-400", tip: "Маршрут по дорожной сети OSRM" };
  if (method === "road_network_blocked") return { label: "DETOUR · ROAD", cls: "bg-amber-500/15 text-amber-300", tip: "Объезд по дорожной сети (учтены перекрытия)" };
  if (method.startsWith("road_network")) return { label: "ROAD GRAPH", cls: "bg-cyan-500/15 text-cyan-300", tip: "Маршрут по дорожной сети Кызылорды (DEMO-граф)" };
  return { label: "FALLBACK", cls: "bg-slate-600/30 text-slate-400", tip: "Резервный прямой маршрут (дорожный граф недоступен)" };
}

export default function DispatchPanel() {
  const { incidents, units, selectedIncidentId, pickMode } = useApp();
  const inc = incidents.find((i) => i.id === selectedIncidentId) ?? null;

  const [recs, setRecs] = useState<Recommendation[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [checked, setChecked] = useState<Record<number, boolean>>({});
  const [routeMode, setRouteMode] = useState<"optimal" | "fastest" | "shortest">("optimal");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setRecs([]);
    setWarnings([]);
    setChecked({});
  }, [selectedIncidentId]);

  async function loadRecommendations() {
    if (!inc) return;
    setBusy(true);
    try {
      const r = await api.incidents.recommend(inc.id);
      setRecs(r.recommendations);
      setWarnings(r.warnings);
      setChecked(Object.fromEntries(r.recommendations.map((x) => [x.unit_id, true])));
    } catch (e) {
      pushToast("critical", `Рекомендации: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function dispatchSelected() {
    if (!inc) return;
    const ids = Object.entries(checked)
      .filter(([, v]) => v)
      .map(([k]) => Number(k));
    if (ids.length === 0) {
      pushToast("warn", "Выберите хотя бы одно подразделение");
      return;
    }
    setBusy(true);
    try {
      const res = await api.incidents.dispatch(inc.id, ids, routeMode);
      pushToast("ok", `Направлено: ${res.dispatched.length} подраздел(ение/ения) (${routeMode.toUpperCase()})`);
      setChecked({});
      setRecs([]);
    } catch (e) {
      pushToast("critical", `Назначение: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function cancelDispatch(dispatchId: number) {
    if (!inc) return;
    try {
      await api.incidents.cancelDispatch(inc.id, dispatchId);
      pushToast("info", "Назначение отменено, бригада возвращена на базу");
    } catch (e) {
      pushToast("critical", `Отмена: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  async function dispatchAll() {
    if (!inc) return;
    setBusy(true);
    try {
      const res = await api.incidents.dispatchAll(inc.id);
      pushToast("warn", `Направлено: ${res.dispatched.length} · недоставлено: ${res.warnings.length}`);
      setChecked({});
    } catch (e) {
      pushToast("critical", `Наряд: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function closeRoadAhead(dispatchId: number) {
    try {
      const r = await api.sim.closeRoad({ dispatch_id: dispatchId, message: "Перекрытие участка дороги (ручное, DEMO)" });
      pushToast("warn", `Перекрытие ${r.closure.id} создано · перестроено маршрутов: ${r.recalculated.length}`);
    } catch (e) {
      pushToast("critical", `Перекрытие: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  async function resolve() {
    if (!inc) return;
    try {
      const fin = await api.incidents.resolve(inc.id);
      pushToast("ok", `Инцидент #${fin.id} завершён · оценка ${fin.mission_result?.score ?? "—"}/100`);
      selectIncident(null);
    } catch (e) {
      pushToast("critical", `Завершение: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  if (!inc) {
    return (
      <div className="bg-cc-panel border border-cc-border rounded px-3 py-4 text-[11px] text-slate-600 flex items-center gap-2">
        <Send size={14} /> Выберите происшествие — здесь назначаются подразделения
      </div>
    );
  }

  const activeDispatches = inc.dispatches.filter((d) => d.status === "en_route" || d.status === "on_scene");
  const availableUnits = units.filter((u) => u.status === "available");
  const unitName = (id: number) => units.find((u) => u.id === id)?.name ?? `unit#${id}`;

  return (
    <div data-tut="dispatch-panel" className="bg-cc-panel border border-cc-border rounded flex flex-col min-h-[180px] max-h-[52%]">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-cc-border">
        <Send size={14} className="text-amber-400" />
        <span className="text-[11px] font-bold tracking-wider text-slate-200">DISPATCH · #{inc.id}</span>
        <span className="text-[10px]" style={{ color: CATEGORY_META[inc.category]?.color }}>
          {CATEGORY_META[inc.category]?.icon} {CATEGORY_META[inc.category]?.label}
        </span>
        <span className="text-[10px] font-bold" style={{ color: PRIORITY_META[inc.priority]?.color }}>
          {PRIORITY_META[inc.priority]?.label}
        </span>
        <span className="text-[9px] px-1.5 rounded" style={{ color: STATUS_META[inc.status]?.color, background: `${STATUS_META[inc.status]?.color}1e` }}>
          {STATUS_META[inc.status]?.label}
        </span>
      </div>

      <div className="px-3 py-2 overflow-y-auto min-h-0 flex-1 space-y-2">
        {/* required services */}
        <div className="flex flex-wrap gap-1 items-center">
          <span className="text-[9px] uppercase text-slate-500">AI: службы</span>
          {(inc.services_required ?? []).map((s) => (
            <span key={s} className="text-[9px] px-1.5 py-0.5 rounded font-semibold" style={{ color: SERVICE_META[s as Service]?.color, border: `1px solid ${SERVICE_META[s as Service]?.color}55` }}>
              {SERVICE_META[s as Service]?.label}
            </span>
          ))}
          <div className="flex-1" />
          {inc.status !== "resolved" && (
            <button data-tut="recommend" onClick={loadRecommendations} disabled={busy} className="px-2 py-1 rounded bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 text-[10px] font-semibold hover:bg-cyan-500/25 disabled:opacity-50">
              {busy && recs.length === 0 ? "Расчёт…" : "Рекомендовать бригады"}
            </button>
          )}
        </div>

        {warnings.map((w, i) => (
          <div key={i} className="text-[10px] text-red-300 bg-red-500/10 border border-red-500/40 rounded px-2 py-1">
            ⚠ {w}
          </div>
        ))}

        {/* recommendations */}
        {recs.length > 0 && (
          <div className="space-y-1">
            <div className="flex items-center justify-between text-[9px] text-slate-500">
              <span>Рекомендовано по дорожному ETA:</span>
              <select
                value={routeMode}
                onChange={(e) => setRouteMode(e.target.value as "optimal" | "fastest" | "shortest")}
                className="bg-cc-bg border border-cc-border rounded px-1.5 py-0.5 text-[9px] text-cyan-300 font-semibold"
              >
                <option value="optimal">Режим: OPTIMAL</option>
                <option value="fastest">Режим: FASTEST</option>
                <option value="shortest">Режим: SHORTEST</option>
              </select>
            </div>
            {recs.map((r) => {
              const badge = routeBadge(r.route_method);
              return (
                <div key={r.unit_id} className="space-y-0.5">
                  <label className={`flex items-center gap-2 px-2 py-1.5 rounded border cursor-pointer ${checked[r.unit_id] ? "border-cyan-500/50 bg-cyan-500/10" : "border-cc-border bg-cc-panel2"}`}>
                    <input type="checkbox" checked={!!checked[r.unit_id]} onChange={() => setChecked((c) => ({ ...c, [r.unit_id]: !c[r.unit_id] }))} className="accent-cyan-500" />
                    <span className="w-2 h-2 rounded-full" style={{ background: SERVICE_META[r.service]?.color }} />
                    <div className="flex-1 min-w-0">
                      <div className="text-[11px] text-slate-200 truncate">{r.unit_name}</div>
                      {r.reason && <div className="text-[8px] text-slate-500 truncate">{r.reason}</div>}
                    </div>
                    <span className="text-[9px] text-slate-400 font-mono shrink-0" title="SIMULATED ETA">
                      {Math.round(r.distance_m / 100) / 10} км · ~{Math.round(r.eta_sec / 60 * 10) / 10}м (SIM)
                    </span>
                    <span className={`text-[8px] px-1 rounded shrink-0 ${badge.cls}`} title={badge.tip}>
                      {badge.label}
                    </span>
                  </label>
                  {r.alternatives && r.alternatives.length > 0 && (
                    <div className="pl-4 flex flex-wrap gap-1">
                      {r.alternatives.map((alt) => (
                        <button
                          key={alt.unit_id}
                          type="button"
                          onClick={() => setChecked((c) => ({ ...c, [r.unit_id]: false, [alt.unit_id]: true }))}
                          className={`text-[8px] px-1.5 py-0.5 rounded border ${
                            checked[alt.unit_id]
                              ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-200"
                              : "border-cc-border/60 bg-cc-panel2/50 text-slate-400 hover:text-slate-200"
                          }`}
                          title="Выбрать альтернативное подразделение"
                        >
                          Альт: {alt.unit_name} ({(alt.distance_m / 1000).toFixed(1)} км · ~{Math.round(alt.eta_sec / 60 * 10) / 10}м)
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {/* smart routing: Route A/B/C */}
        {inc.status !== "resolved" && <RoutePanel />}

        {/* manual pick */}
        {inc.status !== "resolved" && (
          <div>
            <div className="text-[9px] uppercase text-slate-500 mb-1">Ручной выбор (свободно: {availableUnits.length})</div>
            <div className="space-y-0.5 max-h-28 overflow-y-auto pr-1">
              {availableUnits.map((u) => (
                <label key={u.id} className={`flex items-center gap-2 px-2 py-1 rounded border cursor-pointer ${checked[u.id] ? "border-cyan-500/50 bg-cyan-500/10" : "border-cc-border/60"}`}>
                  <input type="checkbox" checked={!!checked[u.id]} onChange={() => setChecked((c) => ({ ...c, [u.id]: !c[u.id] }))} className="accent-cyan-500" />
                  <span className="w-2 h-2 rounded-full" style={{ background: SERVICE_META[u.type as Service]?.color }} />
                  <span className="text-[10px] text-slate-300 flex-1">{u.name}</span>
                  <span className="text-[9px] text-slate-600">{SERVICE_META[u.type as Service]?.label}</span>
                </label>
              ))}
              {availableUnits.length === 0 && <div className="text-[10px] text-red-400 px-1">Нет свободных подразделений — дождитесь завершения заданий</div>}
            </div>
          </div>
        )}

        {inc.status !== "resolved" && (recs.length > 0 || Object.values(checked).some(Boolean) || availableUnits.length > 0) ? (
          <div className="flex gap-1.5">
            <button data-tut="dispatch" onClick={dispatchSelected} disabled={busy} className="flex-1 py-1.5 rounded bg-amber-600 text-white text-[11px] font-bold hover:bg-amber-500 disabled:opacity-50 flex items-center justify-center gap-1.5">
              <Navigation size={12} /> НАПРАВИТЬ ВЫБРАННЫХ
            </button>
            <button
              onClick={dispatchAll}
              disabled={busy}
              className="px-3 py-1.5 rounded bg-red-700 text-white text-[11px] font-bold hover:bg-red-600 disabled:opacity-50"
              title="Направить ВСЕХ свободных бригад (подходящие типы + резерв)"
            >
              ВСЕХ
            </button>
          </div>
        ) : null}

        {/* active dispatches */}
        {activeDispatches.length > 0 && (
          <div>
            <div className="text-[9px] uppercase text-slate-500 mb-1">Активные назначения</div>
            {activeDispatches.map((d) => (
              <div key={d.id} className="flex items-center gap-1.5 px-2 py-1 rounded bg-cc-panel2 border border-cc-border mb-1">
                <Navigation size={11} className={d.status === "on_scene" ? "text-red-400" : "text-amber-400 skn-blink"} />
                <span className="text-[10px] text-slate-200 flex-1 truncate">{unitName(d.unit_id)}</span>
                <span className="text-[9px] shrink-0" style={{ color: STATUS_META[d.status]?.color }}>
                  {d.status === "en_route"
                    ? `в пути · SIM ETA ${Math.round(((d.estimated_sec ?? 0) / 60) * 10) / 10} мин`
                    : "на месте"}
                </span>
                {d.status === "en_route" && (
                  <>
                    <button
                      onClick={() => void closeRoadAhead(d.id)}
                      title="Перекрыть дорогу впереди бригады (демо перестроения маршрута)"
                      className="text-[8px] px-1 py-0.5 rounded bg-red-500/15 border border-red-500/40 text-red-300 hover:bg-red-500/30 flex items-center gap-0.5 shrink-0"
                    >
                      <Ban size={9} /> перекрыть
                    </button>
                    <button onClick={() => cancelDispatch(d.id)} className="text-[9px] text-red-400 hover:text-red-300 flex items-center gap-0.5 shrink-0">
                      <XCircle size={10} /> отмена
                    </button>
                  </>
                )}
              </div>
            ))}
          </div>
        )}

        {inc.status === "resolved" ? (
          <div className="text-[10px] text-emerald-400 flex items-center gap-1.5 px-1">
            <CheckCircle2 size={12} /> Завершено. Итоговая карточка — ниже (модальное окно при завершении).
          </div>
        ) : (
          <button data-tut="resolve" onClick={resolve} className="w-full py-1.5 rounded bg-emerald-600/80 text-white text-[11px] font-bold hover:bg-emerald-500 flex items-center justify-center gap-1.5">
            <CheckCircle2 size={12} /> ЗАВЕРШИТЬ ПРОИСШЕСТВИЕ
          </button>
        )}
      </div>
    </div>
  );
}
