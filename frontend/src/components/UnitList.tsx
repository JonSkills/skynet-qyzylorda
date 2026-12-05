import { Siren } from "lucide-react";
import { api } from "../services/api";
import { pushToast, selectUnit, useApp } from "../store";
import { SERVICE_META, STATUS_META } from "../types";
import type { Service } from "../types";

/** ОТРЯДЫ — units table + expandable unit telemetry details. */
export default function UnitList() {
  const { units, incidents, selectedUnitId, unitLiveMeta } = useApp();

  async function recall(id: number) {
    try {
      await api.units.recall(id);
      pushToast("info", "Бригада отозвана на базу");
    } catch (e) {
      pushToast("critical", `Отзыв: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  const free = units.filter((u) => u.status === "available").length;
  const selUnit = units.find((u) => u.id === selectedUnitId) ?? null;
  const selInc = selUnit?.current_incident_id != null ? incidents.find((i) => i.id === selUnit.current_incident_id) : null;
  const selDisp = selInc?.dispatches.find((d) => d.unit_id === selUnit?.id && d.status !== "cancelled");
  const selLive = selUnit ? unitLiveMeta[selUnit.id] : undefined;

  return (
    <div className="bg-cc-panel border border-cc-border rounded flex flex-col min-h-[120px] max-h-[36%]">
      <div
        className="flex items-center gap-2 px-3 py-1.5 border-b border-cc-border"
        style={{ background: "linear-gradient(90deg, #7f1d1d 0%, #450a0a 55%, transparent 100%)" }}
      >
        <Siren size={13} className="text-red-200" />
        <span className="text-[11px] font-bold tracking-wider text-red-50">ОТРЯДЫ</span>
        <span className="text-[9px] font-mono text-red-200/70">
          {free}/{units.length} своб.
        </span>
      </div>

      <div className="grid grid-cols-[24px_20px_1fr_74px_52px] gap-1 px-2 py-1 text-[8px] font-bold tracking-wider text-slate-500 border-b border-cc-border/50">
        <span>ID</span>
        <span>ТИП</span>
        <span>БРИГАДА</span>
        <span>СТАТУС</span>
        <span className="text-right">ДЕЙСТВИЕ</span>
      </div>

      <div className="flex-1 overflow-y-auto min-h-0">
        {units.map((u) => {
          const meta = SERVICE_META[u.type as Service];
          const st = STATUS_META[u.status];
          const live = unitLiveMeta[u.id];
          const selected = u.id === selectedUnitId;
          return (
            <div
              key={u.id}
              onClick={() => selectUnit(selected ? null : u.id)}
              className={`grid grid-cols-[24px_20px_1fr_74px_52px] gap-1 items-center px-2 py-1 border-b border-cc-border/30 text-[10px] cursor-pointer hover:bg-cc-panel2/60 ${
                selected ? "bg-cyan-500/10 border-l-2 border-l-cyan-400" : ""
              }`}
            >
              <span className="text-slate-500 font-mono">#{u.id}</span>
              <span
                className="w-4 h-4 rounded flex items-center justify-center text-[8px] font-black text-white shrink-0"
                style={{ background: meta?.color ?? "#475569" }}
                title={meta?.label}
              >
                {meta?.abbr.slice(0, 1)}
              </span>
              <span className="text-slate-300 truncate" title={u.name}>
                {u.name}
                {u.current_incident_id != null && (
                  <span className="text-[8px] font-mono text-cyan-400/80 ml-1">инц.#{u.current_incident_id}</span>
                )}
                {live && u.status === "en_route" && (
                  <span className="text-[8px] font-mono text-amber-300 ml-1">~{Math.round(live.eta_sim_sec)}с</span>
                )}
              </span>
              <span className="text-[9px] px-1 py-0.5 rounded text-center font-semibold truncate" style={{ color: st?.color, background: `${st?.color}1e` }}>
                {st?.label ?? u.status}
              </span>
              <span className="text-right" onClick={(e) => e.stopPropagation()}>
                {u.status === "en_route" ? (
                  <button onClick={() => recall(u.id)} className="text-[9px] text-red-400/90 hover:text-red-300">
                    отозвать
                  </button>
                ) : (
                  <span className="text-[8px] text-slate-700">—</span>
                )}
              </span>
            </div>
          );
        })}
      </div>

      {selUnit && (
        <div className="px-2.5 py-1.5 border-t border-cc-border bg-cc-panel2 text-[9px] space-y-0.5">
          <div className="flex items-center justify-between text-slate-200 font-semibold">
            <span>#{selUnit.id} · {selUnit.name}</span>
            <span className="font-mono text-cyan-300">{selUnit.speed_kmh} км/ч</span>
          </div>
          <div className="text-slate-400 font-mono">
            Тек: {selUnit.latitude.toFixed(4)}, {selUnit.longitude.toFixed(4)} · База: {selUnit.base_latitude.toFixed(4)}, {selUnit.base_longitude.toFixed(4)}
          </div>
          <div className="text-slate-400 flex flex-wrap gap-x-2">
            <span>Задача: {selInc ? `#${selInc.id} (${selInc.category})` : "нет"}</span>
            {selDisp && (
              <>
                <span>Маршрут: {(selDisp.route_mode ?? "optimal").toUpperCase()} ({selDisp.route_method})</span>
                <span>
                  Осталось:{" "}
                  {selLive
                    ? `${(selLive.remaining_m / 1000).toFixed(2)} км · SIM ETA ~${Math.round(selLive.eta_sim_sec)}с`
                    : `${((selDisp.distance_m ?? 0) / 1000).toFixed(2)} км`}
                </span>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
