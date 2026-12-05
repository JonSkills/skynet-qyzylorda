// SKYNET QYZYLORDA — landing / splash screen.
// First impression: an emergency command center, not a website.
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BrainCircuit, MapPinned, Play, Route as RouteIcon, ShieldAlert, Terminal } from "lucide-react";
import { api } from "../services/api";

interface HealthOut {
  status: string;
  demo_mode: boolean;
  ai_engine: string;
  groq_model: string | null;
}

export default function Landing() {
  const nav = useNavigate();
  const [online, setOnline] = useState<boolean | null>(null);
  const [health, setHealth] = useState<HealthOut | null>(null);
  const [routing, setRouting] = useState<{ engine: string; edges?: number; nodes?: number } | null>(null);
  const [scenarioCount, setScenarioCount] = useState<number | null>(null);

  useEffect(() => {
    let stop = false;
    api
      .health()
      .then((h: HealthOut) => {
        if (stop) return;
        setOnline(true);
        setHealth(h);
      })
      .catch(() => !stop && setOnline(false));
    api.scenarios
      .list()
      .then((list) => !stop && setScenarioCount(list.length))
      .catch(() => undefined);
    const pollRouting = () =>
      api
        .sim
        .state()
        .then((s) => !stop && setRouting(s.routing ?? null))
        .catch(() => undefined);
    pollRouting();
    const iv = window.setInterval(pollRouting, 20000);
    return () => {
      stop = true;
      window.clearInterval(iv);
    };
  }, []);

  const aiLabel = !health ? "…" : health.ai_engine === "groq" ? `GROQ · ${health.groq_model ?? ""}` : "FALLBACK MODE";
  const routingLabel = routing ? (routing.engine === "OSRM" ? "OSRM" : `ROAD GRAPH${routing.edges ? ` · ${routing.edges} seg` : ""}`) : "…";

  return (
    <div className="relative min-h-full w-full overflow-x-hidden overflow-y-auto bg-cc-bg text-slate-200 flex flex-col">
      {/* background layers */}
      <div className="absolute inset-0 landing-grid" />
      <div className="absolute inset-0 landing-glow" />
      <div className="absolute -top-40 left-1/2 -translate-x-1/2 w-[900px] h-[900px] landing-radar opacity-40" />

      {/* top line */}
      <div className="relative z-10 flex items-center justify-between px-6 py-4 text-[11px] tracking-[0.2em] text-slate-500">
        <span className="flex items-center gap-2">
          <span className={`w-2 h-2 rounded-full ${online ? "bg-cc-ok animate-pulse" : online === false ? "bg-cc-critical" : "bg-slate-600"}`} />
          {online ? "SYSTEM ONLINE" : online === false ? "SYSTEM OFFLINE" : "CONNECTING…"}
        </span>
        <span>QYZYLORDA · 44.8067° N, 65.5095° E · DEMO</span>
      </div>

      {/* hero */}
      <div className="relative z-10 flex-1 flex flex-col items-center justify-center px-6 -mt-8">
        <div className="flex items-center gap-3 mb-5">
          <ShieldAlert className="w-8 h-8 text-cc-cyan" strokeWidth={1.5} />
          <span className="text-[11px] tracking-[0.5em] text-cc-cyan/80">EMERGENCY COMMAND CENTER</span>
        </div>

        <h1 className="text-5xl md:text-7xl font-bold tracking-tight text-center leading-none">
          <span className="text-white">SKYNET</span> <span className="text-cc-cyan landing-glow-text">QYZYLORDA</span>
        </h1>
        <p className="mt-4 text-sm md:text-base tracking-[0.25em] text-slate-400 text-center uppercase">
          AI-Powered Urban Emergency Digital Twin
        </p>

        {/* concept line */}
        <div className="mt-8 flex flex-wrap items-center justify-center gap-2 text-[12px]">
          <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-cc-border bg-cc-panel/70 text-slate-300">
            <BrainCircuit className="w-3.5 h-3.5 text-cc-cyan" /> AI-анализ обращений (RU / KZ)
          </span>
          <span className="text-slate-600">→</span>
          <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-cc-border bg-cc-panel/70 text-slate-300">
            <ShieldAlert className="w-3.5 h-3.5 text-cc-warn" /> Умная диспетчеризация
          </span>
          <span className="text-slate-600">→</span>
          <span className="flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-cc-border bg-cc-panel/70 text-slate-300">
            <RouteIcon className="w-3.5 h-3.5 text-cc-ok" /> Маршруты по дорожной сети
          </span>
        </div>

        {/* status chips */}
        <div className="mt-6 flex flex-wrap items-center justify-center gap-2 text-[11px] tracking-wider">
          <Chip label="AI ENGINE" value={aiLabel} tone={health?.ai_engine === "groq" ? "ok" : "warn"} />
          <Chip label="ROUTING" value={`${routingLabel}${online ? "" : " (OFFLINE)"}`} tone={online ? "ok" : "bad"} />
          <Chip label="SCENARIOS" value={scenarioCount != null ? `${scenarioCount} DEMO` : "…"} tone="ok" />
          <Chip label="MODE" value={health?.demo_mode ? "DEMO" : "LIVE"} tone="warn" />
        </div>

        {/* actions */}
        <div className="mt-10 flex flex-col sm:flex-row items-center gap-4">
          <button
            onClick={() => nav("/command")}
            className="group flex items-center gap-2.5 px-8 py-3.5 rounded-md bg-cc-cyan text-cc-bg font-semibold text-sm tracking-[0.15em] uppercase transition-all hover:bg-cyan-300 hover:shadow-[0_0_35px_rgba(34,211,238,0.45)]"
          >
            <Terminal className="w-4 h-4" />
            Enter Command Center
          </button>
          <button
            onClick={() => nav("/command?guided=1")}
            className="group flex items-center gap-2.5 px-8 py-3.5 rounded-md border border-cc-cyan/60 text-cc-cyan font-semibold text-sm tracking-[0.15em] uppercase transition-all hover:bg-cc-cyan/10 hover:shadow-[0_0_25px_rgba(34,211,238,0.25)]"
          >
            <Play className="w-4 h-4" />
            Start Live Demo
            <span className="text-[10px] text-cc-cyan/60 normal-case tracking-normal">(60–90 сек, авто-сценарий)</span>
          </button>
        </div>

        <p className="mt-8 flex items-center gap-2 text-[11px] text-slate-500 max-w-xl text-center">
          <MapPinned className="w-3.5 h-3.5 shrink-0" />
          DEMO SYSTEM — NOT A REAL EMERGENCY SERVICE. Симуляция диспетчеризации для города Кызылорды: карта, подразделения и события являются демонстрационными.
        </p>
      </div>

      {/* bottom line */}
      <div className="relative z-10 flex items-center justify-between px-6 py-3 text-[10px] tracking-[0.18em] text-slate-600 border-t border-cc-border/50">
        <span>SKYNET QYZYLORDA · SMART CITY DIGITAL TWIN</span>
        <span>FASTAPI · REACT · LEAFLET · OSM (DEMO)</span>
      </div>
    </div>
  );
}

function Chip({ label, value, tone }: { label: string; value: string; tone: "ok" | "warn" | "bad" }) {
  const dot = tone === "ok" ? "bg-cc-ok" : tone === "warn" ? "bg-cc-warn" : "bg-cc-critical";
  return (
    <span className="flex items-center gap-2 px-3 py-1.5 rounded border border-cc-border bg-cc-panel/70">
      <span className={`w-1.5 h-1.5 rounded-full ${dot} ${tone !== "bad" ? "animate-pulse" : ""}`} />
      <span className="text-slate-500">{label}</span>
      <span className="text-slate-200">{value}</span>
    </span>
  );
}
