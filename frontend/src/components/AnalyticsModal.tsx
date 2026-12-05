import { BarChart3, X } from "lucide-react";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { setAnalyticsOpen, useApp } from "../store";
import { CATEGORY_META, PRIORITY_META } from "../types";

export default function AnalyticsModal() {
  const { analyticsOpen, analytics, units } = useApp();
  if (!analyticsOpen) return null;

  const a = analytics;
  const catData = Object.entries(a?.by_category ?? {}).map(([key, count]) => ({
    name: CATEGORY_META[key as keyof typeof CATEGORY_META]?.label ?? key,
    count,
    color: CATEGORY_META[key as keyof typeof CATEGORY_META]?.color ?? "#64748b",
  }));
  const prioData = Object.entries(a?.by_priority ?? {}).map(([key, count]) => ({
    name: PRIORITY_META[key as keyof typeof PRIORITY_META]?.label ?? key.toUpperCase(),
    count,
    color: PRIORITY_META[key as keyof typeof PRIORITY_META]?.color ?? "#64748b",
  }));

  return (
    <div className="fixed inset-0 z-[1300] bg-black/75 flex items-center justify-center p-4" onClick={() => setAnalyticsOpen(false)}>
      <div
        className="bg-cc-panel border border-cc-border rounded-lg w-full max-w-3xl max-h-[88vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-cc-border">
          <BarChart3 size={16} className="text-cc-cyan" />
          <span className="text-[13px] font-black tracking-widest text-white">АНАЛИТИКА ОПЕРАЦИОННОГО ЦЕНТРА</span>
          <span className="text-[9px] px-1.5 py-0.5 rounded bg-cc-panel2 border border-cc-border text-slate-400">
            LIVE DB METRICS
          </span>
          <div className="flex-1" />
          <button onClick={() => setAnalyticsOpen(false)} className="text-slate-500 hover:text-white">
            <X size={17} />
          </button>
        </div>

        {!a ? (
          <div className="p-6 text-center text-[12px] text-slate-500">Загрузка аналитики…</div>
        ) : (
          <div className="p-4 space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              <Metric label="Всего инцидентов" value={a.total_incidents} tone="text-white" />
              <Metric label="Активных" value={a.active_incidents} tone="text-amber-400" />
              <Metric label="Завершённых" value={a.resolved_incidents} tone="text-emerald-400" />
              <Metric label="Перестроений" value={a.route_recalculations ?? 0} tone="text-cyan-300" />
              <Metric label="Сценариев" value={a.completed_scenarios ?? 0} tone="text-purple-300" />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <Metric label="Свободных бригад" value={`${a.units_available}/${units.length}`} tone="text-emerald-400" />
              <Metric label="Задействовано" value={a.units_busy} tone="text-orange-400" />
              <Metric
                label="Ср. время реакции (SIM)"
                value={a.avg_response_sec != null ? `${a.avg_response_sec} с` : "—"}
                tone="text-cyan-300"
              />
              <Metric label="Обращений (откр./всего)" value={`${a.open_calls}/${a.total_calls}`} tone="text-slate-200" />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="bg-cc-panel2 border border-cc-border rounded p-3">
                <div className="text-[10px] font-bold tracking-wider text-slate-400 mb-2 uppercase">
                  Инциденты по категориям
                </div>
                {catData.length === 0 ? (
                  <div className="h-44 flex items-center justify-center text-[11px] text-slate-600">
                    Нет данных по категориям
                  </div>
                ) : (
                  <div className="h-44">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={catData} margin={{ top: 6, right: 8, left: -20, bottom: 4 }}>
                        <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 10 }} axisLine={false} tickLine={false} />
                        <YAxis allowDecimals={false} tick={{ fill: "#64748b", fontSize: 10 }} axisLine={false} tickLine={false} />
                        <Tooltip
                          contentStyle={{ background: "#0a111f", border: "1px solid #1c2a44", fontSize: 11, color: "#e2e8f0" }}
                        />
                        <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                          {catData.map((entry, idx) => (
                            <Cell key={idx} fill={entry.color} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="bg-cc-panel2 border border-cc-border rounded p-3">
                <div className="text-[10px] font-bold tracking-wider text-slate-400 mb-2 uppercase">
                  Распределение по приоритетам
                </div>
                {prioData.length === 0 ? (
                  <div className="h-44 flex items-center justify-center text-[11px] text-slate-600">
                    Нет данных по приоритетам
                  </div>
                ) : (
                  <div className="h-44 flex items-center">
                    <div className="w-1/2 h-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie data={prioData} dataKey="count" nameKey="name" innerRadius={32} outerRadius={58} paddingAngle={3}>
                            {prioData.map((entry, idx) => (
                              <Cell key={idx} fill={entry.color} />
                            ))}
                          </Pie>
                          <Tooltip
                            contentStyle={{ background: "#0a111f", border: "1px solid #1c2a44", fontSize: 11, color: "#e2e8f0" }}
                          />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>
                    <div className="w-1/2 space-y-1.5 pl-2">
                      {prioData.map((p) => (
                        <div key={p.name} className="flex items-center justify-between text-[11px]">
                          <span className="flex items-center gap-1.5 text-slate-300">
                            <span className="w-2.5 h-2.5 rounded-sm" style={{ background: p.color }} />
                            {p.name}
                          </span>
                          <span className="font-mono font-bold text-white">{p.count}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="text-[10px] text-slate-500 border-t border-cc-border pt-2 flex items-center justify-between">
              <span>Все показатели рассчитываются динамически из записей SQLite без статических заглушек.</span>
              <span className="text-red-400/80 font-semibold">DEMO SYSTEM</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Metric({ label, value, tone }: { label: string; value: string | number; tone: string }) {
  return (
    <div className="bg-cc-panel2 border border-cc-border rounded px-2.5 py-2">
      <div className="text-[9px] uppercase tracking-wider text-slate-500 truncate">{label}</div>
      <div className={`text-[16px] font-black font-mono mt-0.5 ${tone}`}>{value}</div>
    </div>
  );
}
