// Guided DEMO banner: step captions + progress + Pause / Resume / Reset / Exit.
import { AlertTriangle, Pause, Play, RotateCcw, Trash2, X } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../store";
import {
  exitGuidedDemo,
  pauseGuidedDemo,
  resetGuidedDemo,
  restartGuidedDemo,
  resumeGuidedDemo,
} from "../services/guidedDemo";

export default function GuidedDemoBar() {
  const { guided } = useApp();
  const nav = useNavigate();
  if (!guided.active) return null;

  const pct = Math.round((guided.step / guided.totalSteps) * 100);
  const tone =
    guided.status === "done"
      ? "border-cc-ok/50"
      : guided.status === "error" || guided.status === "stopped" || guided.status === "paused"
        ? "border-cc-warn/60"
        : "border-cc-cyan/50";

  return (
    <div className={`shrink-0 border-b bg-cc-panel2 ${tone} px-3 py-2`}>
      <div className="flex items-center gap-3">
        <span
          className={`shrink-0 px-2 py-0.5 rounded text-[10px] font-bold tracking-[0.2em] ${
            guided.status === "done"
              ? "bg-cc-ok/15 text-cc-ok"
              : guided.status === "error" || guided.status === "stopped" || guided.status === "paused"
                ? "bg-cc-warn/15 text-cc-warn"
                : "bg-cc-cyan/15 text-cc-cyan animate-pulse"
          }`}
        >
          LIVE DEMO
        </span>

        <span className="shrink-0 text-[11px] text-slate-500 tabular-nums">
          {guided.step}/{guided.totalSteps}
        </span>

        <div className="flex-1 min-w-0">
          <div className="h-1 rounded bg-cc-border/60 overflow-hidden mb-1.5">
            <div
              className={`h-full transition-all duration-500 ${
                guided.status === "done" ? "bg-cc-ok" : guided.status === "error" ? "bg-cc-warn" : "bg-cc-cyan"
              }`}
              style={{ width: `${guided.status === "done" ? 100 : pct}%` }}
            />
          </div>
          <div className="flex items-center gap-1.5 text-[12px] text-slate-300 truncate">
            {guided.status === "error" && <AlertTriangle className="w-3.5 h-3.5 text-cc-warn shrink-0" />}
            <span className="truncate">{guided.caption || guided.error}</span>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {guided.status === "running" && (
            <button
              onClick={pauseGuidedDemo}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded border border-amber-500/50 text-amber-300 text-[11px] font-semibold tracking-wider hover:bg-amber-500/10"
            >
              <Pause className="w-3 h-3" /> PAUSE DEMO
            </button>
          )}
          {guided.status === "paused" && (
            <button
              onClick={resumeGuidedDemo}
              className="flex items-center gap-1 px-2.5 py-1.5 rounded bg-emerald-600/25 border border-emerald-500/50 text-emerald-300 text-[11px] font-semibold tracking-wider hover:bg-emerald-500/30"
            >
              <Play className="w-3 h-3" /> RESUME DEMO
            </button>
          )}
          {(guided.status === "stopped" || guided.status === "done" || guided.status === "error") && (
            <button
              onClick={restartGuidedDemo}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-cc-cyan text-cc-bg text-[11px] font-semibold tracking-wider hover:bg-cyan-300"
            >
              <RotateCcw className="w-3 h-3" /> {guided.status === "done" ? "REPLAY" : "START DEMO"}
            </button>
          )}
          <button
            onClick={resetGuidedDemo}
            title="Сбросить демо-состояние"
            className="flex items-center gap-1 px-2.5 py-1.5 rounded border border-red-500/40 text-red-300 text-[11px] font-semibold tracking-wider hover:bg-red-500/15"
          >
            <Trash2 className="w-3 h-3" /> RESET DEMO
          </button>
          <button
            onClick={() => {
              exitGuidedDemo();
              nav("/command", { replace: true });
            }}
            title="Выйти из режима демо"
            className="flex items-center gap-1 px-2.5 py-1.5 rounded border border-cc-border text-slate-400 text-[11px] tracking-wider hover:text-slate-200"
          >
            <X className="w-3 h-3" /> EXIT
          </button>
        </div>
      </div>
      {guided.status === "done" && (
        <div className="mt-1.5 text-[11px] text-cc-ok/80 flex items-center gap-1.5">
          <Play className="w-3 h-3" /> Демонстрация завершена: обращение → AI → рекомендация → маршрут → движение → перекрытие → перестроение → прибытие → результат
        </div>
      )}
    </div>
  );
}
