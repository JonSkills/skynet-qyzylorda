import { useEffect, useState } from "react";
import { GraduationCap, LayoutList } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import TopBar from "../components/TopBar";
import GuidedDemoBar from "../components/GuidedDemoBar";
import StatCards from "../components/StatCards";
import IncomingCalls from "../components/IncomingCalls";
import IncidentList from "../components/IncidentList";
import CityMap from "../components/CityMap";
import CallerDialog from "../components/CallerDialog";
import AIAnalysis from "../components/AIAnalysis";
import DispatchPanel from "../components/DispatchPanel";
import UnitList from "../components/UnitList";
import ShiftSummary from "../components/ShiftSummary";
import EventTimeline from "../components/EventTimeline";
import SimulationControls from "../components/SimulationControls";
import MissionResultModal from "../components/MissionResultModal";
import ToastStack from "../components/ToastStack";
import Tutorial from "../components/Tutorial";
import HelpModal from "../components/HelpModal";
import { startGuidedDemo } from "../services/guidedDemo";
import { bootstrap, clearMission, getState, hasSeenTutorial, setBottomOpen, setLeftOpen, setRightOpen, setTutorialOpen, useApp } from "../store";

type Tab = "calls" | "incidents" | "dispatch" | "units" | "events";

const TABS: { id: Tab; label: string }[] = [
  { id: "calls", label: "Звонки" },
  { id: "incidents", label: "Инциденты" },
  { id: "dispatch", label: "Диспетчер" },
  { id: "units", label: "Бригады" },
  { id: "events", label: "Журнал" },
];

export default function Dashboard() {
  const { leftOpen, rightOpen, bottomOpen, guided } = useApp();
  const [searchParams] = useSearchParams();
  const [wide, setWide] = useState(() => window.matchMedia("(min-width: 1024px)").matches);
  const [tab, setTab] = useState<Tab>("calls");
  const [showOnboard, setShowOnboard] = useState(() => !hasSeenTutorial());

  useEffect(() => {
    void bootstrap();
    const close = () => clearMission();
    window.addEventListener("skynet-close-mission", close);
    const mq = window.matchMedia("(min-width: 1024px)");
    const h = () => setWide(mq.matches);
    mq.addEventListener("change", h);
    return () => {
      window.removeEventListener("skynet-close-mission", close);
      mq.removeEventListener("change", h);
    };
  }, []);

  // ?guided=1 — auto-start the one-button demo
  useEffect(() => {
    if (searchParams.get("guided") === "1" && !getState().guided.active) {
      const t = window.setTimeout(() => startGuidedDemo(), 600);
      return () => window.clearTimeout(t);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  return (
    <div className="h-screen flex flex-col bg-cc-bg text-slate-200 overflow-hidden">
      <TopBar />
      <GuidedDemoBar />
      <StatCards />

      {showOnboard && !guided.active && (
        <div className="mx-2 mt-1.5 shrink-0 flex items-center gap-2 px-3 py-1.5 rounded bg-cyan-500/10 border border-cyan-500/40 text-[11px] text-cyan-200">
          <GraduationCap size={14} className="shrink-0" />
          <span className="flex-1 min-w-0 truncate">
            Первый раз здесь? <b>Туториал</b> (вверху справа) проведёт полный цикл: вызов → AI-анализ → вылет бригады по дорогам → разрешение.
          </span>
          <button
            onClick={() => {
              setShowOnboard(false);
              setTutorialOpen(true);
            }}
            className="shrink-0 px-2.5 py-1 rounded bg-cyan-500/25 border border-cyan-400/60 text-cyan-100 text-[10px] font-bold hover:bg-cyan-500/40"
          >
            НАЧАТЬ ТУТОРИАЛ
          </button>
          <button onClick={() => setShowOnboard(false)} className="shrink-0 text-cyan-500/70 hover:text-cyan-200 text-[10px]">
            ✕
          </button>
        </div>
      )}

      {/* main area */}
      <div className={`flex-1 min-h-0 p-2 gap-2 ${wide ? "flex-row" : "flex-col"}`}>
        {wide && leftOpen && (
          <aside className="w-[280px] min-[1700px]:w-[330px] min-[2300px]:w-[380px] shrink-0 min-h-0 overflow-y-auto flex flex-col gap-2 pr-0.5">
            <IncomingCalls />
            <IncidentList />
          </aside>
        )}

        <div className={`${wide ? "flex-1 min-w-0" : "h-[38vh] min-h-[200px] shrink-0"} min-h-0`} data-tut="map">
          <CityMap />
        </div>

        {wide && rightOpen && (
          <aside className="w-[340px] min-[1700px]:w-[400px] min-[2300px]:w-[460px] shrink-0 min-h-0 overflow-y-auto flex flex-col gap-2 pr-0.5">
            <CallerDialog />
            <AIAnalysis />
            <DispatchPanel />
            <UnitList />
            <ShiftSummary />
          </aside>
        )}

        {!wide && (
          <div className="flex-1 min-h-0 flex flex-col gap-1.5">
            <div className="flex gap-1 shrink-0 overflow-x-auto">
              {TABS.map((t) => (
                <button
                  key={t.id}
                  onClick={() => setTab(t.id)}
                  className={`shrink-0 flex items-center gap-1.5 px-2.5 py-1 text-[10px] font-semibold border-b-2 ${
                    tab === t.id ? "bg-cc-panel text-cyan-300 border-cyan-400" : "bg-cc-panel2/50 text-slate-500 border-transparent hover:text-slate-300"
                  }`}
                >
                  <LayoutList size={11} />
                  {t.label}
                </button>
              ))}
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto">
              {tab === "calls" && <IncomingCalls />}
              {tab === "incidents" && <IncidentList />}
              {tab === "dispatch" && (
                <div className="flex flex-col gap-1.5">
                  <CallerDialog />
                  <AIAnalysis />
                  <DispatchPanel />
                </div>
              )}
              {tab === "units" && (
                <div className="flex flex-col gap-1.5">
                  <UnitList />
                  <ShiftSummary />
                </div>
              )}
              {tab === "events" && <EventTimeline />}
            </div>
          </div>
        )}
      </div>

      {/* bottom: timeline + simulation controls */}
      {wide && bottomOpen && (
        <div className="flex gap-2 px-2 pb-2 h-[150px] shrink-0 min-h-0">
          <EventTimeline />
          <SimulationControls />
        </div>
      )}
      {!wide && (
        <div className="shrink-0 px-2 pb-2">
          <SimulationControls compact />
        </div>
      )}

      <ToastStack />
      <MissionResultModal />
      <Tutorial />
      <HelpModal />
    </div>
  );
}
