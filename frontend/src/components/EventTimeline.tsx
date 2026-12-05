import { ScrollText } from "lucide-react";
import { useApp } from "../store";

const TYPE_COLORS: Record<string, string> = {
  incident_created: "text-amber-400",
  ai_analysis: "text-purple-400",
  unit_dispatched: "text-cyan-400",
  unit_arrived: "text-emerald-400",
  dynamic_event: "text-red-400",
  route_recalculated: "text-amber-300 font-bold",
  route_selected: "text-cyan-300",
  road_closure: "text-red-400 font-bold",
  dispatch_cancelled: "text-slate-400",
  incident_resolved: "text-emerald-500",
  simulation_reset: "text-slate-400",
};

function fmt(iso: string) {
  return new Date(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export default function EventTimeline() {
  const { events, incidents } = useApp();

  return (
    <div className="bg-cc-panel border border-cc-border rounded flex flex-col min-h-0 flex-1">
      <div className="flex items-center gap-2 px-3 py-1.5 border-b border-cc-border">
        <ScrollText size={13} className="text-slate-400" />
        <span className="text-[11px] font-bold tracking-wider text-slate-200">ЖУРНАЛ СОБЫТИЙ</span>
        <span className="text-[9px] font-mono text-slate-500">{events.length}</span>
        <span className="flex-1" />
        <span className="text-[9px] text-slate-600">история действий · база данных</span>
      </div>
      <div className="flex-1 overflow-y-auto min-h-0 font-mono text-[10px]">
        {events.length === 0 && <div className="p-3 text-slate-600 font-sans text-[11px]">Событий пока нет.</div>}
        {events.map((e) => {
          const inc = incidents.find((i) => i.id === e.incident_id);
          return (
            <div key={e.id} className="px-3 py-1 border-b border-cc-border/30 flex items-start gap-2 hover:bg-cc-panel2/50">
              <span className="text-slate-600 shrink-0">{fmt(e.created_at)}</span>
              <span className={`${TYPE_COLORS[e.type] ?? "text-slate-400"} shrink-0 w-40 truncate`}>
                {e.incident_id ? `#inc-${e.incident_id}` : "system"}
              </span>
              <span className={`${TYPE_COLORS[e.type] ?? "text-slate-300"} shrink-0 w-36 truncate`}>{e.type}</span>
              <span className="text-slate-400 flex-1 truncate" title={e.message}>
                {e.message}
                {inc ? "" : ""}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
