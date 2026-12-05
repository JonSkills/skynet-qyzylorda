import { DollarSign, Gauge, Star } from "lucide-react";
import { useApp } from "../store";

function money(n: number) {
  return `${n < 0 ? "−" : ""}$${Math.abs(n).toLocaleString("ru-RU")}`;
}

function Row({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div className="flex items-center justify-between gap-2 py-[3px] border-b border-cc-border/30">
      <span className="text-[10px] text-slate-400">{label}</span>
      <span className="text-[10px] font-mono font-semibold" style={{ color: color ?? "#cbd5e1" }}>
        {value}
      </span>
    </div>
  );
}

/** СВОДКА О СМЕНЕ — game economy panel (911-Operator style). */
export default function ShiftSummary({ embedded = false }: { embedded?: boolean }) {
  const { shift } = useApp();

  if (!shift) {
    return (
      <div className={embedded ? "" : "bg-cc-panel border border-cc-border rounded"}>
        {!embedded && (
          <div className="px-3 py-1.5 border-b border-cc-border">
            <span className="text-[11px] font-bold tracking-wider text-slate-200">СВОДКА О СМЕНЕ</span>
          </div>
        )}
        <div className="px-3 py-2 text-[10px] text-slate-600">Загрузка…</div>
      </div>
    );
  }

  const m = shift.money;
  const effColor = shift.efficiency_pct >= 80 ? "#22c55e" : shift.efficiency_pct >= 50 ? "#eab308" : "#ef4444";

  const body = (
    <>
      <div className="px-3 py-1.5">
        <Row label="В очереди" value={String(shift.stats.in_queue)} />
        <Row label="Пропущено вызовов" value={String(shift.stats.ignored)} color={shift.stats.ignored ? "#ef4444" : undefined} />
        <div className="flex items-center gap-1.5 py-[3px] border-b border-cc-border/30">
          <Star size={10} className="text-amber-400" />
          <span className="text-[10px] text-slate-400">Репутация</span>
          <span className="flex-1" />
          <span className="text-[10px] font-mono font-bold" style={{ color: shift.reputation >= 0 ? "#fbbf24" : "#ef4444" }}>
            {shift.reputation >= 0 ? `+${shift.reputation}` : shift.reputation}
          </span>
        </div>
        <div className="flex items-center gap-1.5 py-[3px] border-b border-cc-border/30">
          <Gauge size={10} style={{ color: effColor }} />
          <span className="text-[10px] text-slate-400">Эффективность</span>
          <span className="flex-1" />
          <span className="text-[10px] font-mono font-bold" style={{ color: effColor }}>
            {shift.efficiency_pct}%
          </span>
        </div>
      </div>

      <div className="px-3 py-1.5">
        <div className="text-[9px] font-bold tracking-wider text-slate-500 mb-0.5">ДОХОДЫ</div>
        <Row label="Оплата за инциденты" value={`+${money(m.income)}`} color="#22c55e" />
        <Row label="Штрафы (игнор/службы)" value={m.fines ? `−${money(m.fines)}` : money(0)} color={m.fines ? "#ef4444" : "#64748b"} />
        <Row label="Ошибки (отмены)" value={m.mistakes ? `−${money(m.mistakes)}` : money(0)} color={m.mistakes ? "#ef4444" : "#64748b"} />
        <Row label="Зарплата за выезды" value={m.salary ? `−${money(m.salary)}` : money(0)} color={m.salary ? "#f87171" : "#64748b"} />
        <Row label="Техобслуживание" value={m.maintenance ? `−${money(m.maintenance)}` : money(0)} color={m.maintenance ? "#f87171" : "#64748b"} />
        <div className="flex items-center justify-between pt-1.5">
          <span className="text-[10px] font-bold text-slate-200">ОБЩАЯ ПРИБЫЛЬ</span>
          <span className="text-[12px] font-mono font-black" style={{ color: m.profit >= 0 ? "#22c55e" : "#ef4444" }}>
            {money(m.profit)}
          </span>
        </div>
      </div>
    </>
  );

  if (embedded) {
    return <div>{body}</div>;
  }

  return (
    <div className="bg-cc-panel border border-cc-border rounded">
      <div
        className="flex items-center gap-2 px-3 py-1.5 border-b border-cc-border"
        style={{ background: "linear-gradient(90deg, #7f1d1d 0%, #450a0a 55%, transparent 100%)" }}
      >
        <DollarSign size={13} className="text-red-200" />
        <span className="text-[11px] font-bold tracking-wider text-red-50">СВОДКА О СМЕНЕ</span>
        <span className="flex-1" />
        <span className="text-[9px] font-mono text-red-200/70">{shift.stats.resolved} решено</span>
      </div>
      {body}
    </div>
  );
}
