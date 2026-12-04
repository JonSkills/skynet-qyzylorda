import { Siren } from "lucide-react";
import { api } from "../services/api";
import { pushToast, useApp } from "../store";
import { SERVICE_META, STATUS_META } from "../types";
import type { Service } from "../types";

/** ОТРЯДЫ — units table in the 911-Operator reference style. */
export default function UnitList() {
  const { units } = useApp();

  async function recall(id: number) {
    try {
      await api.units.recall(id);
      pushToast("info", "Бригада отозвана на базу");
    } catch (e) {
      pushToast("critical", `Отзыв: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  const free = units.filter((u) => u.status === "available").length;

  return (
    <div className="bg-cc-panel border border-cc-border rounded flex flex-col min-h-[110px] max-h-[32%]">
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
        <span>№</span>
        <span>ТИП</span>
        <span>БРИГАДА</span>
        <span>СТАТУС</span>
        <span className="text-right">ДЕЙСТВИЕ</span>
      </div>

      <div className="flex-1 overflow-y-auto min-h-0">
        {units.map((u, idx) => {
          const meta = SERVICE_META[u.type as Service];
          const st = STATUS_META[u.status];
          return (
            <div
              key={u.id}
              className="grid grid-cols-[24px_20px_1fr_74px_52px] gap-1 items-center px-2 py-1 border-b border-cc-border/30 text-[10px] hover:bg-cc-panel2/40"
            >
              <span className="text-slate-600 font-mono">{idx + 1}</span>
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
              </span>
              <span className="text-[9px] px-1 py-0.5 rounded text-center font-semibold truncate" style={{ color: st?.color, background: `${st?.color}1e` }}>
                {st?.label ?? u.status}
              </span>
              <span className="text-right">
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
    </div>
  );
}
