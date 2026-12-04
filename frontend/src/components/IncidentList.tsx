import { Crosshair, MapPin, Radio } from "lucide-react";
import { selectIncident, selectCall, setPickMode, useApp } from "../store";
import { api } from "../services/api";
import { pushToast } from "../store";
import { CATEGORY_META, PRIORITY_META, STATUS_META } from "../types";

function fmtTime(iso: string | null) {
  return iso ? new Date(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
}

export default function IncidentList() {
  const { incidents, selectedIncidentId, selectedCallId, calls, pickedPoint, reports } = useApp();

  async function createFromCall(callId: number) {
    try {
      const body: { call_id: number; latitude?: number; longitude?: number; location_text?: string } = { call_id: callId };
      if (pickedPoint) {
        body.latitude = pickedPoint[0];
        body.longitude = pickedPoint[1];
      }
      const inc = await api.incidents.create(body);
      pushToast("warn", `Происшествие #${inc.id} создано (${inc.category}/${inc.priority})`);
      selectIncident(inc.id);
    } catch (e) {
      pushToast("critical", `Не создано: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  const selectedCall = calls.find((c) => c.id === selectedCallId);

  return (
    <div className="bg-cc-panel border border-cc-border rounded flex flex-col min-h-0 flex-1">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-cc-border">
        <Radio size={14} className="text-amber-400" />
        <span className="text-[11px] font-bold tracking-wider text-slate-200">ОЧЕРЕДЬ ИНЦИДЕНТОВ</span>
        <span className="text-[10px] font-mono text-slate-500">
          {incidents.filter((i) => i.status !== "resolved").length} актив
        </span>
        <div className="flex-1" />
        {selectedCall && selectedCall.incident_id == null && (
          <button
            onClick={() => createFromCall(selectedCall.id)}
            className="flex items-center gap-1 px-2 py-1 rounded bg-amber-500/15 border border-amber-500/40 text-amber-300 text-[10px] font-semibold hover:bg-amber-500/25"
            title={pickedPoint ? "Создать с выбранной точкой" : "Без точки: используется сценарная (если есть)"}
          >
            <MapPin size={11} /> Создать инцидент
          </button>
        )}
        {selectedCall && selectedCall.incident_id == null && (
          <button
            onClick={() => setPickMode(true)}
            className="flex items-center gap-1 px-2 py-1 rounded bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 text-[10px] font-semibold hover:bg-cyan-500/25"
          >
            <Crosshair size={11} /> Точка на карте
          </button>
        )}
      </div>
      <div className="flex-1 overflow-y-auto min-h-0">
        {incidents.length === 0 && <div className="p-4 text-center text-[11px] text-slate-600">Пока нет происшествий.</div>}
        {incidents.map((inc) => {
          const selected = inc.id === selectedIncidentId;
          const active = inc.status !== "resolved";
          return (
            <button
              key={inc.id}
              onClick={() => selectIncident(inc.id)}
              className={`w-full text-left px-3 py-2 border-b border-cc-border/60 hover:bg-cc-panel2 ${selected ? "bg-amber-500/10 border-l-2 border-l-amber-400" : ""} ${!active ? "opacity-60" : ""}`}
            >
              <div className="flex items-center gap-2">
                <span style={{ color: CATEGORY_META[inc.category]?.color }}>{CATEGORY_META[inc.category]?.icon}</span>
                <span className="text-[11px] font-semibold text-slate-200">#{inc.id} {inc.summary ?? inc.description.slice(0, 40)}</span>
                <div className="flex-1" />
                <span className="text-[9px] font-mono text-slate-500">{fmtTime(inc.created_at)}</span>
              </div>
              <div className="flex items-center gap-1.5 mt-1">
                <span className="text-[9px] px-1.5 py-0.5 rounded font-bold" style={{ color: PRIORITY_META[inc.priority]?.color, background: `${PRIORITY_META[inc.priority]?.color}1e` }}>
                  {PRIORITY_META[inc.priority]?.label}
                </span>
                <span className="text-[9px] px-1.5 py-0.5 rounded" style={{ color: STATUS_META[inc.status]?.color, background: `${STATUS_META[inc.status]?.color}1e` }}>
                  {STATUS_META[inc.status]?.label ?? inc.status}
                </span>
                {inc.location_text && <span className="text-[9px] text-slate-500 truncate max-w-[40%]">📍 {inc.location_text}</span>}
                {inc.dispatches.filter((d) => d.status === "en_route" || d.status === "on_scene").length > 0 && (
                  <span className="text-[9px] text-cyan-400">
                    🚨 {inc.dispatches.filter((d) => d.status === "en_route" || d.status === "on_scene").length} в работе
                  </span>
                )}
              </div>
            </button>
          );
        })}
      </div>

      {reports.length > 0 && (
        <div className="border-t border-cc-border">
          <div className="flex items-center gap-2 px-3 py-1" style={{ background: "linear-gradient(90deg, rgba(127,29,29,0.55) 0%, transparent 80%)" }}>
            <span className="text-[10px] font-bold tracking-wider text-red-200">ОТЧЁТЫ</span>
            <span className="text-[9px] font-mono text-red-200/60">решено: {reports.length}</span>
            <span className="flex-1" />
            <span className="text-[9px] text-red-200/50">награда за смену</span>
          </div>
          <div className="max-h-28 overflow-y-auto">
            {reports.map((r) => (
              <div key={r.id} className="flex items-center gap-2 px-3 py-1 border-t border-cc-border/30 text-[10px]">
                <span>{CATEGORY_META[r.category as keyof typeof CATEGORY_META]?.icon ?? "•"}</span>
                <span className="text-slate-300 flex-1 truncate">
                  #{r.id} {r.location_text ?? r.category}
                  {r.services_missing.length > 0 && <span className="text-amber-400"> · недо: {r.services_missing.join(", ")}</span>}
                </span>
                <span className="text-[9px] font-mono text-emerald-400 shrink-0">РЕШЕНО</span>
                <span className="text-[9px] font-mono font-bold text-amber-400 shrink-0">+{r.rep_reward}⭐ ${r.payment.toLocaleString("ru-RU")}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
