import { useState } from "react";
import { MapPin, PhoneIncoming, Plus, X } from "lucide-react";
import { api } from "../services/api";
import { pushToast, selectCall, setPickMode, useApp } from "../store";
import { CATEGORY_META, PRIORITY_META, STATUS_META } from "../types";

const DEMO_TEXTS = [
  { lang: "ru", text: "В жилом доме пожар. Возможно, внутри находятся люди. Нужна помощь." },
  { lang: "ru", text: "На перекрёстке произошло ДТП. Есть пострадавшие, движение затруднено." },
  { lang: "ru", text: "После сильного дождя затопило участок дороги, проехать сложно." },
  { lang: "ru", text: "Мужчина упал на дороге и не встаёт, сознание спутанное." },
  { lang: "kk", text: "Үйде от шықты, түтін көп. Ішінде адамдар болуы мүмкін. Көмек керек!" },
  { lang: "kk", text: "Жол-көлік апаты болды, екі көлік соқтығысты. Адамдар бар." },
];

function fmtTime(iso: string | null) {
  return iso ? new Date(iso).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";
}

export default function IncomingCalls() {
  const { calls, selectedCallId } = useApp();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [lang, setLang] = useState<string>("auto");
  const [scenario, setScenario] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [demoIdx, setDemoIdx] = useState(0);

  async function ignoreCall(id: number) {
    try {
      await api.calls.ignore(id);
    } catch (e) {
      pushToast("critical", `Игнор: ${e instanceof Error ? e.message : String(e)}`);
    }
  }

  async function submit() {
    if (text.trim().length < 3) {
      pushToast("warn", "Введите текст обращения (мин. 3 символа)");
      return;
    }
    setBusy(true);
    try {
      const call = await api.calls.create({
        text: text.trim(),
        language: lang === "auto" ? undefined : lang,
        scenario_id: scenario || undefined,
      });
      pushToast("ok", `Обращение #${call.id} принято${call.analysis ? ` · ${CATEGORY_META[call.analysis.category]?.label ?? call.analysis.category}` : ""}`);
      selectCall(call.id);
      setText("");
      setOpen(false);
    } catch (e) {
      pushToast("critical", `Ошибка: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setBusy(false);
    }
  }

  function fillDemo() {
    const d = DEMO_TEXTS[demoIdx % DEMO_TEXTS.length];
    setDemoIdx((i) => i + 1);
    setText(d.text);
    setLang(d.lang);
    setScenario("");
  }

  return (
    <div data-tut="calls" className="bg-cc-panel border border-cc-border rounded flex flex-col min-h-0 h-[42%]">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-cc-border">
        <PhoneIncoming size={14} className="text-cyan-400" />
        <span className="text-[11px] font-bold tracking-wider text-slate-200">ВХОДЯЩИЕ ВЫЗОВЫ</span>
        <span className="text-[10px] font-mono text-slate-500">{calls.length}</span>
        <div className="flex-1" />
        <button
          onClick={() => setOpen((v) => !v)}
          className="flex items-center gap-1 px-2 py-1 rounded bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 text-[10px] font-semibold hover:bg-cyan-500/25"
        >
          {open ? <X size={11} /> : <Plus size={11} />} {open ? "Закрыть" : "New Call"}
        </button>
      </div>

      {open && (
        <div className="px-3 py-2 border-b border-cc-border bg-cc-panel2 space-y-1.5">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Текст обращения (русский / қазақша)…"
            rows={3}
            maxLength={2000}
            className="w-full bg-cc-bg border border-cc-border rounded p-2 text-[11px] text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500/60 resize-none"
          />
          <div className="flex gap-1.5">
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value)}
              className="flex-1 bg-cc-bg border border-cc-border rounded px-1.5 py-1 text-[10px] text-slate-300"
            >
              <option value="auto">Язык: авто</option>
              <option value="ru">Русский</option>
              <option value="kk">Қазақша</option>
            </select>
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="flex-[2] bg-cc-bg border border-cc-border rounded px-1.5 py-1 text-[10px] text-slate-300"
            >
              <option value="">Сценарий: ручной ввод</option>
              <option value="fire_residential">Demo: Fire (сценарий)</option>
              <option value="traffic_accident">Demo: ДТП (сценарий)</option>
              <option value="flood_road">Demo: Затопление (сценарий)</option>
              <option value="multiple_incidents">Demo: Множественные (сценарий)</option>
              <option value="route_recalc_demo">Demo: Перестроение (сценарий)</option>
            </select>
            <button
              onClick={fillDemo}
              className="px-2 py-1 rounded bg-slate-700/40 border border-slate-600 text-slate-300 text-[10px] hover:bg-slate-700/60"
              title="Подставить демонстрационный текст"
            >
              Demo текст
            </button>
          </div>
          <div className="flex gap-1.5">
            <button
              onClick={submit}
              disabled={busy}
              className="flex-1 px-2 py-1.5 rounded bg-cyan-600 text-white text-[11px] font-bold hover:bg-cyan-500 disabled:opacity-50"
            >
              {busy ? "AI-анализ…" : "Принять обращение"}
            </button>
          </div>
          <div className="text-[9px] text-slate-500">
            Сценарный вызов — заявитель отвечает по скрипту, точка происшествия предопределена (DEMO).
          </div>
        </div>
      )}

      <div className="flex-1 overflow-y-auto min-h-0">
        {calls.length === 0 && (
          <div className="p-4 text-center text-[11px] text-slate-600">Нет обращений. Создайте обращение или запустите демо-сценарий.</div>
        )}
        {calls.map((c) => {
          const a = c.analysis;
          const selected = c.id === selectedCallId;
          return (
            <div
              key={c.id}
              role="button"
              tabIndex={0}
              onClick={() => selectCall(c.id)}
              onKeyDown={(e) => e.key === "Enter" && selectCall(c.id)}
              className={`w-full text-left px-3 py-2 border-b border-cc-border/60 hover:bg-cc-panel2 cursor-pointer ${selected ? "bg-cyan-500/10 border-l-2 border-l-cyan-400" : ""} ${c.status === "ignored" ? "opacity-50" : ""}`}
            >
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-semibold text-slate-200">#{c.id} · {c.caller_name ?? "Заявитель"}</span>
                <span className="text-[9px] font-mono text-slate-500">{fmtTime(c.created_at)}</span>
                <div className="flex-1" />
                {c.status === "new" || c.status === "in_progress" ? (
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      ignoreCall(c.id);
                    }}
                    className="text-[9px] px-1.5 py-0.5 rounded bg-red-500/10 border border-red-500/40 text-red-300 hover:bg-red-500/25"
                    title="Закрыть обращение без инцидента (штраф $150, репутация −3)"
                  >
                    ИГНОРИРОВАТЬ
                  </button>
                ) : (
                  <span className="text-[9px] px-1.5 rounded" style={{ color: STATUS_META[c.status]?.color, background: `${STATUS_META[c.status]?.color}22` }}>
                    {STATUS_META[c.status]?.label ?? c.status}
                  </span>
                )}
              </div>
              <div className="text-[10px] text-slate-400 mt-0.5 line-clamp-2">{c.text}</div>
              <div className="flex items-center gap-1.5 mt-1">
                {a && (
                  <>
                    <span
                      className="text-[9px] px-1.5 py-0.5 rounded font-bold"
                      style={{ color: CATEGORY_META[a.category]?.color, background: `${CATEGORY_META[a.category]?.color}1e` }}
                    >
                      {CATEGORY_META[a.category]?.icon} {CATEGORY_META[a.category]?.label}
                    </span>
                    <span className="text-[9px] px-1.5 py-0.5 rounded font-bold" style={{ color: PRIORITY_META[a.priority]?.color, background: `${PRIORITY_META[a.priority]?.color}1e` }}>
                      {PRIORITY_META[a.priority]?.label}
                    </span>
                    <span className="text-[9px] text-slate-500">
                      {a.engine === "groq" ? "LLM" : "fallback"} · {a.language} · {Math.round(a.confidence * 100)}%
                    </span>
                  </>
                )}
                {c.scenario_id && <span className="text-[9px] text-purple-400">🎬 {c.scenario_id}</span>}
                {c.incident_id && <span className="text-[9px] text-emerald-400">→ инцидент #{c.incident_id}</span>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
