import { X } from "lucide-react";
import { useApp, getState } from "../store";
import { CATEGORY_META, PRIORITY_META } from "../types";
import ShiftSummary from "./ShiftSummary";

export default function MissionResultModal() {
  const { lastMission } = useApp();
  if (!lastMission) return null;
  const m = lastMission;
  const scoreColor = m.score >= 80 ? "#22c55e" : m.score >= 60 ? "#f59e0b" : "#ef4444";

  return (
    <div className="fixed inset-0 z-[1300] bg-black/70 flex items-center justify-center p-6" onClick={() => window.dispatchEvent(new Event("skynet-close-mission"))}>
      <div
        data-tut="mission"
        className="bg-cc-panel border border-cc-border rounded-lg w-full max-w-2xl max-h-[85vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 px-4 py-3 border-b border-cc-border">
          <div className="text-2xl">🎖️</div>
          <div className="flex-1">
            <div className="text-[14px] font-black tracking-widest text-white">MISSION COMPLETED</div>
            <div className="text-[10px] text-slate-500">
              Инцидент #{m.incident_id} · {CATEGORY_META[m.category as keyof typeof CATEGORY_META]?.label ?? m.category} ·{" "}
              <span style={{ color: PRIORITY_META[m.priority as keyof typeof PRIORITY_META]?.color }}>{PRIORITY_META[m.priority as keyof typeof PRIORITY_META]?.label}</span>
            </div>
          </div>
          <div className="text-right">
            <div className="text-[9px] uppercase text-slate-500">Оценка эффективности</div>
            <div className="text-3xl font-black font-mono" style={{ color: scoreColor }}>
              {m.score}
              <span className="text-sm text-slate-500">/100</span>
            </div>
          </div>
          <button onClick={() => window.dispatchEvent(new Event("skynet-close-mission"))} className="text-slate-500 hover:text-white">
            <X size={18} />
          </button>
        </div>

        <div className="px-4 py-3 grid grid-cols-3 gap-2 text-center">
          <div className="bg-cc-panel2 border border-cc-border rounded p-2">
            <div className="text-[9px] uppercase text-slate-500">Время симуляции</div>
            <div className="text-[15px] font-bold font-mono text-white">{m.sim_duration_sec}s</div>
          </div>
          <div className="bg-cc-panel2 border border-cc-border rounded p-2">
            <div className="text-[9px] uppercase text-slate-500">Первое прибытие</div>
            <div className="text-[15px] font-bold font-mono text-cyan-300">{m.first_arrival_sec != null ? `${m.first_arrival_sec}s` : "—"}</div>
          </div>
          <div className="bg-cc-panel2 border border-cc-border rounded p-2">
            <div className="text-[9px] uppercase text-slate-500">Подразделений</div>
            <div className="text-[15px] font-bold font-mono text-white">{m.units_involved.length}</div>
          </div>
        </div>

        <div className="px-4 py-2 flex items-center gap-3 bg-cc-panel2 border-b border-cc-border rounded m-2 mb-0">
          <span className="text-[10px] font-bold tracking-wider text-amber-300">НАГРАДА</span>
          {m.payment != null && (
            <span className="text-[13px] font-black font-mono text-emerald-400">+${m.payment.toLocaleString("ru-RU")}</span>
          )}
          {m.rep_reward != null && (
            <span className="text-[11px] font-mono font-bold" style={{ color: m.rep_reward >= 3 ? "#fbbf24" : m.rep_reward > 0 ? "#f59e0b" : "#ef4444" }}>
              {m.rep_reward > 0 ? `+${m.rep_reward}` : m.rep_reward} репутации
            </span>
          )}
          <span className="text-[9px] text-slate-500 ml-auto">
            {m.services_missing && m.services_missing.length > 0 ? `недо: ${m.services_missing.join(", ")}` : "все нужные службы направлены"}
          </span>
        </div>

        <div className="px-4 py-2 border-b border-cc-border">
          <div className="text-[10px] font-bold tracking-wider text-red-300 mb-1">СВОДКА О СМЕНЕ</div>
          <ShiftSummary embedded />
        </div>

        <div className="px-4 py-2">
          <div className="text-[10px] font-bold text-slate-300 mb-1">Службы</div>
          <div className="flex gap-3 text-[11px]">
            <div>
              <span className="text-slate-500">Требовалось: </span>
              {m.services_required.join(", ") || "—"}
            </div>
            <div>
              <span className="text-slate-500">Направлено: </span>
              {m.services_dispatched.join(", ") || "—"}
            </div>
          </div>
          <div className="text-[11px] mt-0.5">
            <span className="text-slate-500">Бригады: </span>
            {m.units_involved.join(", ") || "—"}
          </div>
        </div>

        <div className="px-4 py-2">
          <div className="text-[10px] font-bold text-slate-300 mb-1">Критерии оценки (объяснимая оценка)</div>
          <table className="w-full text-[10px]">
            <tbody>
              {m.score_breakdown.map((b, i) => (
                <tr key={i} className="border-b border-cc-border/40">
                  <td className="py-1 text-slate-300">{b.criterion}</td>
                  <td className="py-1 text-right font-mono" style={{ color: b.points < 0 ? "#ef4444" : "#22c55e" }}>
                    {b.points < 0 ? `−${Math.abs(b.points)}` : "OK"}
                  </td>
                  <td className="py-1 text-slate-500 pl-3">{b.comment}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {m.mistakes.length > 0 && (
          <div className="px-4 py-2">
            <div className="text-[10px] font-bold text-red-300 mb-1">Ошибки диспетчера</div>
            <ul className="text-[10px] text-red-300/80 list-disc list-inside">
              {m.mistakes.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ul>
          </div>
        )}

        {m.recommendations.length > 0 && (
          <div className="px-4 py-2">
            <div className="text-[10px] font-bold text-cyan-300 mb-1">Рекомендации по улучшению</div>
            <ul className="text-[10px] text-cyan-300/80 list-disc list-inside">
              {m.recommendations.map((x, i) => (
                <li key={i}>{x}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="px-4 py-2 border-t border-cc-border mt-1">
          <div className="text-[10px] font-bold text-slate-300 mb-1">Последовательность действий</div>
          <div className="max-h-40 overflow-y-auto font-mono text-[9px] space-y-0.5">
            {m.timeline.map((t, i) => (
              <div key={i} className="flex gap-2">
                <span className="text-slate-600">T+{t.t_sec}s</span>
                <span className="text-cyan-400 w-40 truncate">{t.type}</span>
                <span className="text-slate-400 truncate">{t.message}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
