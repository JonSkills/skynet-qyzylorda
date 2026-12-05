import { AlertTriangle, CheckCircle2, Flag, Gauge, PhoneIncoming, RefreshCw, Siren, Users } from "lucide-react";
import { useApp } from "../store";

function Card({ icon, label, value, accent }: { icon: React.ReactNode; label: string; value: string | number; accent?: string }) {
  return (
    <div className="flex items-center gap-2 px-2.5 py-1 bg-cc-panel border border-cc-border rounded shrink-0 min-w-0">
      <div className={`shrink-0 ${accent ?? "text-cyan-400"}`}>{icon}</div>
      <div className="leading-tight min-w-0">
        <div className="text-[8px] uppercase tracking-wider text-slate-500 truncate whitespace-nowrap">{label}</div>
        <div className="text-[13px] font-bold text-white font-mono whitespace-nowrap">{value}</div>
      </div>
    </div>
  );
}

export default function StatCards() {
  const { analytics, units } = useApp();
  const a = analytics;
  const busy = units.filter((u) => u.status !== "available").length;

  return (
    <div className="flex gap-1.5 px-2 pt-1.5 shrink-0 overflow-x-auto [scrollbar-width:thin]">
      <Card icon={<Siren size={15} />} label="Всего" value={a?.total_incidents ?? "—"} accent="text-blue-400" />
      <Card icon={<AlertTriangle size={15} />} label="Активные" value={a?.active_incidents ?? "—"} accent="text-amber-400" />
      <Card icon={<CheckCircle2 size={15} />} label="Закрыто" value={a?.resolved_incidents ?? "—"} accent="text-emerald-400" />
      <Card icon={<Users size={15} />} label="Бригады своб." value={a ? `${a.units_available}/${units.length || "—"}` : "—"} accent="text-emerald-400" />
      <Card icon={<Gauge size={15} />} label="В работе" value={a?.units_busy ?? busy ?? "—"} accent="text-orange-400" />
      <Card icon={<PhoneIncoming size={15} />} label="Ср. реакция (SIM)" value={a?.avg_response_sec != null ? `${Math.round(a.avg_response_sec)}с` : "—"} accent="text-cyan-400" />
      <Card icon={<RefreshCw size={15} />} label="Перестроения" value={a?.route_recalculations ?? 0} accent="text-amber-300" />
      <Card icon={<Flag size={15} />} label="Сценарии" value={a?.completed_scenarios ?? 0} accent="text-purple-400" />
    </div>
  );
}
