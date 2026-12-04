import { useEffect, useState } from "react";
import { BookOpen, ChevronDown, ChevronUp, Cpu, GraduationCap, PanelBottom, PanelLeft, PanelRight, Radar, Route as RouteIcon, Wifi, WifiOff } from "lucide-react";
import { setBottomOpen, setHelpOpen, setLeftOpen, setRightOpen, setTutorialOpen, useApp } from "../store";
import { connect, disconnect } from "../services/websocket";

function useClock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(t);
  }, []);
  return now;
}

function PanelBtn({ title, active, onClick, children }: { title: string; active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      title={title}
      className={`w-7 h-7 rounded flex items-center justify-center border transition-colors ${
        active ? "bg-cc-panel2 border-cc-border text-slate-400 hover:text-cyan-300" : "bg-cyan-500/15 border-cyan-500/50 text-cyan-300"
      }`}
    >
      {children}
    </button>
  );
}

export default function TopBar() {
  const { connected, aiEngine, sim, demoMode, leftOpen, rightOpen, bottomOpen } = useApp();
  const now = useClock();
  const [wide, setWide] = useState(() => window.matchMedia("(min-width: 1024px)").matches);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, []);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const h = () => setWide(mq.matches);
    mq.addEventListener("change", h);
    return () => mq.removeEventListener("change", h);
  }, []);

  const simColor = sim.state === "running" ? "text-emerald-400" : sim.state === "paused" ? "text-amber-400" : "text-slate-400";

  return (
    <header className="flex items-center gap-2.5 px-3 h-12 bg-cc-panel border-b border-cc-border shrink-0">
      <div className="flex items-center gap-2 min-w-0">
        <div className="w-7 h-7 rounded bg-gradient-to-br from-blue-500 to-cyan-400 flex items-center justify-center text-black shrink-0">
          <Radar size={16} strokeWidth={2.5} />
        </div>
        <div className="leading-tight min-w-0 hidden sm:block">
          <div className="font-black tracking-widest text-[13px] text-white truncate">
            SKYNET <span className="text-cyan-400">QYZYLORDA</span>
          </div>
          <div className="text-[9px] text-slate-500 tracking-[0.18em] uppercase hidden lg:block truncate">
            Цифровой двойник города · аварийная симуляция
          </div>
        </div>
      </div>

      <div className="flex-1" />

      {/* status chips */}
      <div className="hidden lg:flex items-center gap-1.5 text-[10px] font-mono">
        <span className="px-2 py-0.5 rounded bg-cc-panel2 border border-cc-border">
          <span className={connected ? "text-emerald-400" : "text-red-400 skn-blink"}>{connected ? "● ONLINE" : "○ OFFLINE"}</span>
        </span>
        <span className="px-2 py-0.5 rounded bg-cc-panel2 border border-cc-border text-slate-300">
          <Cpu size={10} className="inline mr-1 text-cyan-400" />
          <b className={aiEngine === "groq" ? "text-emerald-400" : "text-amber-400"}>{aiEngine === "groq" ? "GROQ LLM" : "AI FALLBACK"}</b>
        </span>
        <span className={`px-2 py-0.5 rounded bg-cc-panel2 border border-cc-border ${simColor}`}>
          SIM <b>{sim.state.toUpperCase()}</b> · {sim.speed}x · T+{Math.floor(sim.sim_clock_sec)}s
        </span>
        <span
          className="px-2 py-0.5 rounded bg-cc-panel2 border border-cc-border text-slate-300"
          title="Движок маршрутизации: OSRM (если настроен) или локальный граф DEMO-дорожной сети Кызылорды"
        >
          <RouteIcon size={10} className="inline mr-1 text-cyan-400" />
          ROUTING <b className="text-cyan-300">{sim.routing?.engine === "OSRM" ? "OSRM" : sim.routing ? "ROAD GRAPH" : "…"}</b>
          {sim.routing?.edges ? <span className="text-slate-500"> · {sim.routing.edges} seg</span> : null}
        </span>
      </div>

      <span
        className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold tracking-wider border shrink-0 ${
          demoMode ? "bg-red-500/10 border-red-500/40 text-red-400" : "bg-emerald-500/10 border-emerald-500/40 text-emerald-400"
        }`}
        title="DEMO MODE — симулированные данные, не реальная служба 112"
      >
        <span className={`w-1.5 h-1.5 rounded-full ${demoMode ? "bg-red-500 skn-blink" : "bg-emerald-500"}`} />
        {demoMode ? "DEMO" : "LIVE"}
      </span>

      {/* panel toggles (wide only) */}
      {wide && (
        <div className="hidden xl:flex items-center gap-1">
          <PanelBtn title="Левая панель (вызовы, инциденты)" active={leftOpen} onClick={() => setLeftOpen(!leftOpen)}>
            <PanelLeft size={13} />
          </PanelBtn>
          <PanelBtn title="Правая панель (диалог, AI, диспетчер)" active={rightOpen} onClick={() => setRightOpen(!rightOpen)}>
            <PanelRight size={13} />
          </PanelBtn>
          <PanelBtn title="Нижняя панель (журнал, симуляция)" active={bottomOpen} onClick={() => setBottomOpen(!bottomOpen)}>
            {bottomOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
          </PanelBtn>
        </div>
      )}

      <div className="flex items-center gap-1 shrink-0">
        <button
          onClick={() => setTutorialOpen(true)}
          title="Пошаговый туториал (руководство по системе)"
          className="flex items-center gap-1 px-2 py-1 rounded bg-purple-500/15 border border-purple-500/40 text-purple-300 text-[10px] font-bold hover:bg-purple-500/30"
        >
          <GraduationCap size={13} />
          <span className="hidden xl:inline">ТУТОРИАЛ</span>
        </button>
        <button
          onClick={() => setHelpOpen(true)}
          title="Справка: как пользоваться системой"
          data-tut="help"
          className="flex items-center gap-1 px-2 py-1 rounded bg-cc-panel2 border border-cc-border text-slate-400 text-[10px] font-bold hover:text-cyan-300 hover:border-cyan-500/50"
        >
          <BookOpen size={13} />
          <span className="hidden xl:inline">СПРАВКА</span>
        </button>
        {connected ? <Wifi size={14} className="text-emerald-400 hidden md:block" /> : <WifiOff size={14} className="text-red-400 hidden md:block" />}
      </div>
    </header>
  );
}
