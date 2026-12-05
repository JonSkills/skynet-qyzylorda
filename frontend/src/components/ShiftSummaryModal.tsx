import { DollarSign, FileText, X } from "lucide-react";
import { setShiftOpen, useApp } from "../store";
import ShiftSummary from "./ShiftSummary";
import { CATEGORY_META } from "../types";

/** СВОДКА О СМЕНЕ — modal, shown on demand and after mission completion.
 *  Here the ОТЧЁТЫ (per-incident rewards) are kept as well. */
export default function ShiftSummaryModal() {
  const { shiftOpen, shift, reports } = useApp();
  if (!shiftOpen) return null;

  return (
    <div
      className="fixed inset-0 z-[1300] bg-black/75 flex items-center justify-center p-4"
      onClick={() => setShiftOpen(false)}
    >
      <div
        className="bg-cc-panel border border-cc-border rounded-lg w-full max-w-md max-h-[88vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-cc-border">
          <DollarSign size={16} className="text-amber-300" />
          <span className="text-[13px] font-black tracking-widest text-white">СВОДКА О СМЕНЕ</span>
          <span className="text-[9px] px-1.5 py-0.5 rounded bg-cc-panel2 border border-cc-border text-slate-400">
            ECONOMY
          </span>
          <div className="flex-1" />
          <button onClick={() => setShiftOpen(false)} className="text-slate-500 hover:text-white">
            <X size={17} />
          </button>
        </div>
        <div className="p-3">
          {shift ? <ShiftSummary embedded /> : <div className="text-[10px] text-slate-500">Загрузка…</div>}
          {reports.length > 0 && (
            <div className="mt-3">
              <div className="flex items-center gap-2 px-1 pb-1">
                <FileText size={12} className="text-red-300" />
                <span className="text-[10px] font-bold tracking-wider text-red-200">ОТЧЁТЫ — НАГРАДЫ ЗА СМЕНУ</span>
                <span className="text-[9px] font-mono text-red-200/60">решено: {reports.length}</span>
              </div>
              <div className="max-h-40 overflow-y-auto border border-cc-border/50 rounded">
                {reports.map((r) => (
                  <div key={r.id} className="flex items-center gap-2 px-2 py-1 border-b border-cc-border/30 last:border-b-0 text-[10px]">
                    <span>{CATEGORY_META[r.category as keyof typeof CATEGORY_META]?.icon ?? "•"}</span>
                    <span className="text-slate-300 flex-1 truncate">
                      #{r.id} {r.location_text ?? r.category}
                      {r.services_missing.length > 0 && (
                        <span className="text-amber-400"> · недо: {r.services_missing.join(", ")}</span>
                      )}
                    </span>
                    <span className="text-[9px] font-mono text-emerald-400 shrink-0">РЕШЕНО</span>
                    <span className="text-[9px] font-mono font-bold text-amber-400 shrink-0">+{r.rep_reward}⭐ ${r.payment.toLocaleString("ru-RU")}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
