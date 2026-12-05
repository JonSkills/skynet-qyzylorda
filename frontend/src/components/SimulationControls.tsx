import { useEffect, useState } from "react";
import { FastForward, Pause, Play, RotateCcw, Square, Trash2 } from "lucide-react";
import { api } from "../services/api";
import { pushToast, useApp } from "../store";

/** Friendly per-scenario hints (id → icon + what happens). */
const SCENARIO_META: Record<string, { icon: string; hint: string }> = {
  fire_residential: { icon: "🔥", hint: "Пожар → AI-анализ → пожарные + скорая по дорогам → перекрытие" },
  traffic_accident: { icon: "🚗", hint: "ДТП с пострадавшими → скорая + полиция, обход перекрытия" },
  flood_road: { icon: "🌊", hint: "Затопление участка → спасатели + полиция, объезд ограничения" },
  multiple_incidents: { icon: "🎬", hint: "3 вызова подряд — конкурирующие инциденты, выбор приоритетов" },
  route_recalc_demo: { icon: "🔄", hint: "Перекрытие проспекта во время движения → автоперестроение пути" },
};

export default function SimulationControls({ compact = false }: { compact?: boolean }) {
  const { sim } = useApp();
  const [scenarios, setScenarios] = useState<{ id: string; name: string }[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.scenarios
      .list()
      .then(setScenarios)
      .catch(() => {});
  }, []);

  async function act(fn: () => Promise<unknown>, toast?: string) {
    try {
      await fn();
      if (toast) pushToast("info", toast);
    } catch (e) {
      pushToast("critical", `Ошибка: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  async function startScenario(id: string) {
    setBusy(true);
    try {
      const r = await api.scenarios.start(id);
      pushToast("info", r.message);
    } catch (e) {
      pushToast("critical", `Сценарий: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function resetDemo() {
    if (!window.confirm("RESET DEMO: очистить все демонстрационные обращения, инциденты и события?")) return;
    await act(() => api.demo.reset());
  }

  const running = sim.state === "running";
  const paused = sim.state === "paused";

  if (compact) {
    return (
      <div className="bg-cc-panel border border-cc-border rounded p-1.5 flex flex-col gap-1.5">
        <div className="flex items-center gap-1 overflow-x-auto">
          <button onClick={() => act(() => api.sim.resume())} disabled={running} className="shrink-0 flex items-center gap-1 px-2 py-1 rounded bg-emerald-600/20 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold hover:bg-emerald-600/30 disabled:opacity-40">
            <Play size={11} /> Пуск
          </button>
          <button onClick={() => act(() => api.sim.pause())} disabled={!running} className="shrink-0 flex items-center gap-1 px-2 py-1 rounded bg-amber-600/20 border border-amber-500/40 text-amber-300 text-[10px] font-bold hover:bg-amber-600/30 disabled:opacity-40">
            <Pause size={11} /> Пауза
          </button>
          <button onClick={() => act(() => api.sim.stop())} disabled={sim.state === "stopped"} className="shrink-0 flex items-center gap-1 px-2 py-1 rounded bg-slate-600/20 border border-slate-500/40 text-slate-300 text-[10px] font-bold hover:bg-slate-600/30 disabled:opacity-40">
            <Square size={11} /> Стоп
          </button>
          <button onClick={() => act(() => api.sim.reset(), "Симуляция сброшена")} className="shrink-0 flex items-center gap-1 px-2 py-1 rounded bg-slate-600/20 border border-slate-500/40 text-slate-300 text-[10px] font-bold hover:bg-slate-600/30">
            <RotateCcw size={11} />
          </button>
          <span className="shrink-0 text-[9px] font-mono text-slate-500 ml-1">
            {sim.state.toUpperCase()} · T+{Math.floor(sim.sim_clock_sec)}s
          </span>
          <div className="flex-1" />
          {[1, 2, 4].map((s) => (
            <button key={s} onClick={() => act(() => api.sim.speed(s))} className={`shrink-0 px-1.5 py-0.5 rounded text-[9px] font-mono border ${sim.speed === s ? "bg-cyan-500/20 border-cyan-500/60 text-cyan-300" : "border-cc-border text-slate-400"}`}>
              {s}x
            </button>
          ))}
          <button onClick={resetDemo} className="shrink-0 flex items-center gap-1 px-2 py-1 rounded bg-red-600/15 border border-red-500/40 text-red-300 text-[10px] font-bold">
            <Trash2 size={11} />
          </button>
        </div>
        <div className="flex gap-1 overflow-x-auto pb-0.5">
          {scenarios.map((s) => {
            const m = SCENARIO_META[s.id];
            return (
              <button
                key={s.id}
                data-tut={s.id === "fire_residential" ? "load-demo" : undefined}
                onClick={() => void startScenario(s.id)}
                disabled={busy}
                title={m?.hint}
                className="shrink-0 flex items-center gap-1.5 px-2 py-1 rounded bg-purple-500/10 border border-purple-500/30 text-purple-200 text-[10px] font-semibold hover:bg-purple-500/25 disabled:opacity-40"
              >
                <span>{m?.icon ?? "🎬"}</span>
                <span className="whitespace-nowrap">{s.name.replace(/^Сценарий \d+ · /, "")}</span>
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <div className="bg-cc-panel border border-cc-border rounded p-2 w-[360px] shrink-0 flex flex-col gap-1.5 min-h-0">
      <div className="flex items-center gap-1.5">
        <span className="text-[10px] font-bold tracking-wider text-slate-300">СИМУЛЯЦИЯ</span>
        <span
          className={`text-[9px] px-1.5 rounded font-mono ${
            running ? "bg-emerald-500/15 text-emerald-400" : paused ? "bg-amber-500/15 text-amber-400" : "bg-slate-600/20 text-slate-400"
          }`}
        >
          {sim.state.toUpperCase()}
        </span>
        <span className="text-[9px] font-mono text-slate-500">T+{Math.floor(sim.sim_clock_sec)}s</span>
        <div className="flex-1" />
        <span className="text-[9px] text-slate-500">скорость</span>
        {[1, 2, 4].map((s) => (
          <button
            key={s}
            onClick={() => act(() => api.sim.speed(s))}
            className={`px-1.5 py-0.5 rounded text-[9px] font-mono border ${sim.speed === s ? "bg-cyan-500/20 border-cyan-500/60 text-cyan-300" : "border-cc-border text-slate-400 hover:text-slate-200"}`}
          >
            {s}x
          </button>
        ))}
      </div>

      <div className="grid grid-cols-4 gap-1">
        <button
          onClick={() => act(() => api.sim.resume())}
          disabled={running}
          className="flex items-center justify-center gap-1 py-1 rounded bg-emerald-600/20 border border-emerald-500/40 text-emerald-300 text-[10px] font-semibold hover:bg-emerald-600/30 disabled:opacity-40"
        >
          <Play size={11} /> Пуск
        </button>
        <button
          onClick={() => act(() => api.sim.pause())}
          disabled={!running}
          className="flex items-center justify-center gap-1 py-1 rounded bg-amber-600/20 border border-amber-500/40 text-amber-300 text-[10px] font-semibold hover:bg-amber-600/30 disabled:opacity-40"
        >
          <Pause size={11} /> Пауза
        </button>
        <button
          onClick={() => act(() => api.sim.stop())}
          disabled={sim.state === "stopped"}
          className="flex items-center justify-center gap-1 py-1 rounded bg-slate-600/20 border border-slate-500/40 text-slate-300 text-[10px] font-semibold hover:bg-slate-600/30 disabled:opacity-40"
        >
          <Square size={11} /> Стоп
        </button>
        <button
          onClick={() => act(() => api.sim.reset(), "Симуляция сброшена")}
          className="flex items-center justify-center gap-1 py-1 rounded bg-slate-600/20 border border-slate-500/40 text-slate-300 text-[10px] font-semibold hover:bg-slate-600/30"
        >
          <RotateCcw size={11} /> Сброс
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto pr-0.5">
        <div className="text-[9px] text-slate-500 tracking-wider uppercase mb-1 flex items-center gap-1">
          <FastForward size={10} className="text-purple-400" />
          Демо-сценарии ({scenarios.length}) — нажмите для запуска
        </div>
        <div className="grid grid-cols-2 gap-1">
          {scenarios.map((s) => {
            const m = SCENARIO_META[s.id];
            return (
              <button
                key={s.id}
                data-tut={s.id === "fire_residential" ? "load-demo" : undefined}
                onClick={() => void startScenario(s.id)}
                disabled={busy}
                title={m?.hint}
                className="text-left px-2 py-1 rounded bg-purple-500/10 border border-purple-500/30 hover:bg-purple-500/25 hover:border-purple-400/60 disabled:opacity-40 transition-colors"
              >
                <div className="flex items-center gap-1 text-[10px] font-bold text-purple-200">
                  <span className="text-xs leading-none">{m?.icon ?? "🎬"}</span>
                  <span className="truncate">{s.name.replace(/^Сценарий \d+ · /, "")}</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      <button
        onClick={resetDemo}
        className="flex items-center justify-center gap-1 py-1 rounded bg-red-600/15 border border-red-500/40 text-red-300 text-[10px] font-bold hover:bg-red-600/25 shrink-0"
      >
        <Trash2 size={11} /> RESET DEMO — очистить всё
      </button>

      <div className="text-[8px] text-slate-500 leading-tight shrink-0">
        DEMO SYSTEM — NOT A REAL EMERGENCY SERVICE. Симулированные данные.
      </div>
    </div>
  );
}
