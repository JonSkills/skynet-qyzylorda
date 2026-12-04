import { BrainCircuit, MapPin, UserX } from "lucide-react";
import { useApp } from "../store";
import { CATEGORY_META, PRIORITY_META, SERVICE_META } from "../types";

export default function AIAnalysis() {
  const { calls, selectedCallId, incidents, selectedIncidentId } = useApp();
  const call = calls.find((c) => c.id === selectedCallId);
  const incident = incidents.find((i) => i.id === selectedIncidentId);
  const a = call?.analysis ?? null;

  // fall back to the selected incident's stored analysis fields
  const incInfo = incident
    ? {
        category: incident.category,
        priority: incident.priority,
        engine: incident.ai_engine ?? "fallback",
        services: incident.services_required,
      }
    : null;

  if (!a && !incInfo) {
    return (
      <div className="bg-cc-panel border border-cc-border rounded px-3 py-4 text-[11px] text-slate-600 flex items-center gap-2">
        <BrainCircuit size={14} /> Выберите обращение — здесь появится AI-анализ (категория, приоритет, службы, риски)
      </div>
    );
  }

  const cat = a?.category ?? incInfo!.category;
  const prio = a?.priority ?? incInfo!.priority;
  const services = a?.required_services ?? incInfo!.services;
  const engine = a?.engine ?? incInfo!.engine;

  return (
    <div data-tut="ai" className="bg-cc-panel border border-cc-border rounded px-3 py-2 max-h-[40%] overflow-y-auto">
      <div className="flex items-center gap-2 mb-1.5">
        <BrainCircuit size={14} className="text-purple-400" />
        <span className="text-[11px] font-bold tracking-wider text-slate-200">AI ANALYSIS</span>
        <span
          className={`text-[9px] px-1.5 py-0.5 rounded font-bold ${
            engine === "groq" ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/40" : "bg-amber-500/15 text-amber-400 border border-amber-500/40"
          }`}
          title={engine === "groq" ? "Groq LLM (полный анализ)" : "Алгоритмический fallback-классификатор (RU/KK)"}
        >
          {engine === "groq" ? "GROQ LLM" : "FALLBACK (rule-based)"}
        </span>
        {a && (
          <div className="flex-1" />
        )}
        {a && (
          <span className="text-[9px] text-slate-500 font-mono">conf {Math.round(a.confidence * 100)}%</span>
        )}
      </div>

      {a?.summary && <div className="text-[11px] text-slate-300 mb-1.5">{a.summary}</div>}

      <div className="grid grid-cols-2 gap-1.5 mb-1.5">
        <div className="bg-cc-panel2 border border-cc-border rounded px-2 py-1">
          <div className="text-[8px] uppercase text-slate-500">Категория</div>
          <div className="text-[11px] font-bold" style={{ color: CATEGORY_META[cat]?.color }}>
            {CATEGORY_META[cat]?.icon} {CATEGORY_META[cat]?.label}
          </div>
        </div>
        <div className="bg-cc-panel2 border border-cc-border rounded px-2 py-1">
          <div className="text-[8px] uppercase text-slate-500">Приоритет</div>
          <div className="text-[11px] font-bold" style={{ color: PRIORITY_META[prio]?.color }}>
            {PRIORITY_META[prio]?.label}
          </div>
        </div>
      </div>

      {a && (
        <>
          <div className="flex flex-wrap gap-1 mb-1.5">
            <span className={`text-[9px] px-1.5 py-0.5 rounded border ${a.people_at_risk ? "border-red-500/50 text-red-400 bg-red-500/10" : "border-cc-border text-slate-500"}`}>
              <UserX size={9} className="inline mr-0.5" />
              {a.people_at_risk ? "Люди в опасности" : "Люди не упомянуты"}
            </span>
            <span className="text-[9px] px-1.5 py-0.5 rounded border border-cc-border text-slate-400">Язык: {a.language}</span>
            {a.injured_count != null && (
              <span className="text-[9px] px-1.5 py-0.5 rounded border border-cc-border text-slate-400">Пострадавших: {a.injured_count}</span>
            )}
            {a.location_text && (
              <span className="text-[9px] px-1.5 py-0.5 rounded border border-cc-border text-slate-400">
                <MapPin size={9} className="inline mr-0.5" />
                {a.location_text}
              </span>
            )}
          </div>

          <div className="mb-1.5">
            <div className="text-[8px] uppercase text-slate-500 mb-0.5">Требуемые службы (рекомендация)</div>
            <div className="flex flex-wrap gap-1">
              {services.map((s) => (
                <span key={s} className="text-[9px] px-1.5 py-0.5 rounded font-semibold" style={{ color: SERVICE_META[s]?.color, background: `${SERVICE_META[s]?.color}1e`, border: `1px solid ${SERVICE_META[s]?.color}55` }}>
                  {SERVICE_META[s]?.label}
                </span>
              ))}
              {services.length === 0 && <span className="text-[9px] text-slate-500">—</span>}
            </div>
          </div>

          {a.missing_information.length > 0 && (
            <div className="mb-1.5">
              <div className="text-[8px] uppercase text-slate-500 mb-0.5">Недостающая информация</div>
              <ul className="text-[10px] text-amber-300/90 list-disc list-inside">
                {a.missing_information.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="text-[10px] text-slate-400 leading-snug">
            <span className="text-slate-500">Обоснование: </span>
            {a.reasoning_summary}
          </div>
        </>
      )}

      {!a && incident && (
        <div className="text-[10px] text-slate-500">
          Анализ зафиксирован при создании инцидента #{incident.id} (движок: {engine}).
        </div>
      )}
    </div>
  );
}
