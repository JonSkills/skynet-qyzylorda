import { useEffect, useRef, useState } from "react";
import { BrainCircuit, MessageSquareText, Send } from "lucide-react";
import { api } from "../services/api";
import { pushToast, selectIncident, useApp } from "../store";

interface Msg {
  role: "dispatcher" | "caller" | "system";
  text: string;
  topic?: string;
  known?: boolean;
}

const QUICK_RU = [
  "Что произошло?",
  "Где именно произошло?",
  "Есть ли пострадавшие?",
  "Сколько человек нуждается в помощи?",
  "Есть ли непосредственная опасность?",
  "Есть ли дополнительные ориентиры?",
  "Можно ли безопасно покинуть помещение?",
];
const QUICK_KK = [
  "Не болды?",
  "Қайда орын алды?",
  "Жарақаттанғандар бар ма?",
  "Қанша адам көмекке мұқтан?",
  "Тікелей қауіп бар ма?",
  "Қосымша бағдарлар бар ма?",
  "Қауіпсіз шыға ала ма?",
];

export default function CallerDialog() {
  const { calls, selectedCallId, pickedPoint: pt } = useApp();
  const call = calls.find((c) => c.id === selectedCallId) ?? null;
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (call) {
      const restored: Msg[] = [{ role: "system", text: `Обращение #${call.id}: «${call.text}»` }];
      for (const turn of call.dialogue ?? []) {
        restored.push({ role: "dispatcher", text: turn.question });
        restored.push({ role: "caller", text: turn.answer, topic: turn.topic, known: turn.known });
      }
      setMsgs(restored);
    } else {
      setMsgs([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedCallId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs]);

  if (!call) {
    return (
      <div className="bg-cc-panel border border-cc-border rounded h-[220px] shrink-0 flex items-center justify-center text-[11px] text-slate-600 px-4 text-center">
        Выберите входящий вызов слева — здесь откроется чат с заявителем
      </div>
    );
  }

  const kk = call.caller_language === "kk";
  const quick = kk ? QUICK_KK : QUICK_RU;

  async function ask(q: string) {
    if (!call || !q.trim()) return;
    setBusy(true);
    setMsgs((m) => [...m, { role: "dispatcher", text: q.trim() }]);
    try {
      const r = await api.calls.reply(call.id, q.trim());
      setMsgs((m) => [...m, { role: "caller", text: r.answer, topic: r.topic, known: r.known }]);
    } catch (e) {
      pushToast("critical", `Заявитель не ответил: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
      setInput("");
    }
  }

  async function runAnalysis() {
    if (!call) return;
    setAnalyzing(true);
    try {
      const body: { latitude?: number; longitude?: number; location_text?: string } = {};
      if (pt) {
        body.latitude = pt[0];
        body.longitude = pt[1];
      }
      const a = await api.calls.analyze(call.id, body);
      pushToast(
        a.engine === "groq" ? "ok" : "warn",
        `AI-анализ обновлён (${a.engine}): ${a.category}/${a.priority}`
      );
    } catch (e) {
      pushToast("critical", `AI-анализ: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setAnalyzing(false);
    }
  }

  async function createIncident() {
    if (!call) return;
    try {
      const body: { call_id: number; latitude?: number; longitude?: number } = { call_id: call.id };
      if (pt) {
        body.latitude = pt[0];
        body.longitude = pt[1];
      }
      const inc = await api.incidents.create(body);
      pushToast("warn", `Инцидент #${inc.id} создан: ${inc.category}/${inc.priority}`);
      selectIncident(inc.id);
    } catch (e) {
      pushToast("critical", `Инцидент не создан: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  return (
    <div data-tut="dialog" className="bg-cc-panel border border-cc-border rounded flex flex-col h-[300px] min-h-[240px] shrink-0">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-cc-border">
        <MessageSquareText size={14} className="text-cyan-400" />
        <span className="text-[11px] font-bold tracking-wider text-slate-200">
          ЗАЯВИТЕЛЬ: {call.caller_name ?? "—"}
        </span>
        <span className="text-[9px] px-1.5 rounded bg-cc-panel2 border border-cc-border text-slate-400">{kk ? "ҚАЗ" : "РУС"}</span>
        <div className="flex-1" />
        <button
          onClick={runAnalysis}
          disabled={analyzing}
          className="flex items-center gap-1 px-2 py-1 rounded bg-purple-500/15 border border-purple-500/40 text-purple-300 text-[10px] font-semibold hover:bg-purple-500/25 disabled:opacity-50"
        >
          <BrainCircuit size={11} /> {analyzing ? "Анализ…" : "AI-анализ"}
        </button>
        {!call.incident_id && (
          <button
            onClick={createIncident}
            data-tut="create-incident"
            className="px-2 py-1 rounded bg-amber-500/15 border border-amber-500/40 text-amber-300 text-[10px] font-semibold hover:bg-amber-500/25"
          >
            Создать инцидент
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1.5 min-h-[70px]">
        {msgs.map((m, i) =>
          m.role === "system" ? (
            <div key={i} className="text-[10px] text-slate-500 italic bg-cc-panel2/60 border border-cc-border/60 rounded p-1.5">
              {m.text}
            </div>
          ) : (
            <div key={i} className={`max-w-[92%] px-2 py-1.5 rounded text-[11px] leading-snug ${m.role === "dispatcher" ? "ml-auto bg-cyan-600/25 border border-cyan-500/30 text-cyan-100" : "bg-slate-700/30 border border-cc-border text-slate-200"}`}>
              <div className="text-[8px] uppercase tracking-wider opacity-60 mb-0.5">
                {m.role === "dispatcher" ? "Диспетчер" : `Заявитель${m.topic ? ` · ${m.topic}` : ""}${m.known === false ? " · (не знает)" : ""}`}
              </div>
              {m.text}
            </div>
          )
        )}
        <div ref={bottomRef} />
      </div>

      <div className="px-2 pb-1.5 flex flex-wrap gap-1 max-h-14 overflow-y-auto">
        {quick.map((q) => (
          <button
            key={q}
            onClick={() => ask(q)}
            disabled={busy}
            className="px-1.5 py-0.5 rounded bg-cc-panel2 border border-cc-border text-[9px] text-slate-300 hover:border-cyan-500/50 hover:text-cyan-300 disabled:opacity-40"
          >
            {q}
          </button>
        ))}
      </div>
      <div className="px-2 pb-2 flex gap-1.5">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && ask(input)}
          placeholder="Свой вопрос заявителю…"
          disabled={busy}
          className="flex-1 bg-cc-bg border border-cc-border rounded px-2 py-1.5 text-[11px] text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500/60"
        />
        <button onClick={() => ask(input)} disabled={busy} className="px-2.5 rounded bg-cyan-600 text-white hover:bg-cyan-500 disabled:opacity-50">
          <Send size={13} />
        </button>
      </div>
    </div>
  );
}
