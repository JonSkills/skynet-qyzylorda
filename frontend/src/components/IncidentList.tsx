import { useState } from "react";
import { Crosshair, Filter, MapPin, Radio } from "lucide-react";
import { selectIncident, setPickMode, useApp } from "../store";
import { api } from "../services/api";
import { pushToast } from "../store";
import { CATEGORY_META, PRIORITY_META, STATUS_META } from "../types";

function fmtTime(iso: string | null) {
  return iso ? new Date(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
}

export default function IncidentList() {
  const { incidents, selectedIncidentId, selectedCallId, calls, pickedPoint } = useApp();
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "resolved">("all");
  const [prioFilter, setPrioFilter] = useState<string>("all");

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
  const filteredIncidents = incidents.filter((inc) => {
    if (statusFilter === "active" && inc.status === "resolved") return false;
    if (statusFilter === "resolved" && inc.status !== "resolved") return false;
    if (prioFilter !== "all" && inc.priority !== prioFilter) return false;
    return true;
  });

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
            <MapPin size={11} /> Создать
          </button>
        )}
        {selectedCall && selectedCall.incident_id == null && (
          <button
            onClick={() => setPickMode(true)}
            className="flex items-center gap-1 px-2 py-1 rounded bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 text-[10px] font-semibold hover:bg-cyan-500/25"
          >
            <Crosshair size={11} /> Точка
          </button>
        )}
      </div>
      <div className="flex items-center gap-1 px-2.5 py-1 border-b border-cc-border/60 bg-cc-panel2/60">
        <Filter size={10} className="text-slate-500 shrink-0" />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as "all" | "active" | "resolved")}
          className="flex-1 bg-cc-bg border border-cc-border rounded px-1.5 py-0.5 text-[9px] text-slate-300"
        >
          <option value="all">Статус: все</option>
          <option value="active">Активные</option>
          <option value="resolved">Закрытые</option>
        </select>
        <select
          value={prioFilter}
          onChange={(e) => setPrioFilter(e.target.value)}
          className="flex-1 bg-cc-bg border border-cc-border rounded px-1.5 py-0.5 text-[9px] text-slate-300"
        >
          <option value="all">Приоритет: все</option>
          <option value="critical">CRITICAL</option>
          <option value="high">HIGH</option>
          <option value="medium">MEDIUM</option>
          <option value="low">LOW</option>
        </select>
      </div>
      <div className="flex-1 overflow-y-auto min-h-0">
        {filteredIncidents.length === 0 && (
          <div className="p-4 text-center text-[11px] text-slate-600">
            {incidents.length === 0 ? "Пока нет происшествий." : "Нет происшествий по выбранному фильтру."}
          </div>
        )}
        {filteredIncidents.map((inc) => {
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
    </div>
  );
}
