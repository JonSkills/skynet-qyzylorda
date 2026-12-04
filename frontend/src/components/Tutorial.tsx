import { useCallback, useEffect, useRef, useState } from "react";
import { BookOpen, ChevronRight, GraduationCap, SkipForward, X } from "lucide-react";
import { api } from "../services/api";
import { getState, pushToast, selectCall, setHelpOpen, setTutorialOpen, useApp } from "../store";

type Step = {
  key: string; // data-tut anchor; "" = centered card
  title: string;
  text: string;
  auto?: () => Promise<void> | void;
  wait?: () => boolean;
  waitMs?: number; // max wait for `wait` (default 20000)
  minMs?: number; // min show time before auto-advance (default 4000)
};

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const clickSel = (sel: string) => {
  const el = document.querySelector(sel) as HTMLElement | null;
  if (el) el.click();
  return !!el;
};

const latestCallId = () => getState().calls[0]?.id ?? null;
const latestIncidentId = () => getState().incidents[0]?.id ?? null;

const STEPS: Step[] = [
  {
    key: "",
    title: "Добро пожаловать в SKYNET QYZYLORDA",
    text: "Это учебный цифровой двойник города Кызылорда: вы — диспетчер аварийной службы. Туториал проведёт полный цикл: вызов → AI-анализ → диалог с заявителем → вылет бригады по дорогам → разрешение. В авто-режиме система нажимает сама, вы наблюдаете.",
    minMs: 6000,
  },
  {
    key: "load-demo",
    title: "1 · Запускаем демо-сценарий",
    text: "Внизу справа — 4 сценария. Запускаем «Пожар в жилом доме»: система примет звонок от соседки Гульнары. Скорость ускорим до 4x, чтобы всё показать быстрее.",
    auto: async () => {
      const s = getState().sim;
      if (s.state !== "running") await api.sim.resume();
      if (s.speed < 4) await api.sim.speed(4);
      await sleep(600);
      clickSel('[data-tut="load-demo"]');
    },
    wait: () => {
      const s = getState();
      return s.calls.length > 0 && (s.calls[0].analysis != null || s.calls[0].status === "in_progress");
    },
    waitMs: 20000,
    minMs: 5000,
  },
  {
    key: "calls",
    title: "2 · Входящий вызов",
    text: "Звонок поступил: слева — панель «Входящие вызовы». В реальном контуре диспетчер сам расспрашивает заявителя об адресе. Здесь заявитель отвечает на ваши вопросы.",
    auto: async () => {
      const id = latestCallId();
      if (id != null) selectCall(id);
    },
    wait: () => getState().selectedCallId === latestCallId() && getState().selectedCallId != null,
    waitMs: 8000,
    minMs: 4500,
  },
  {
    key: "dialog",
    title: "3 · Диалог с заявителем",
    text: "Справа — диалог. Можно спросить «Где именно?» или «Есть ли пострадавшие?». Кнопка «Создать инцидент» уже активна — AI разобрал текст звонка.",
    minMs: 5000,
  },
  {
    key: "create-incident",
    title: "4 · Создаём инцидент",
    text: "Нажимаем «Создать инцидент». Система зафиксирует происшествие на карте (для сценария точка предзадана).",
    auto: async () => {
      clickSel('[data-tut="create-incident"]');
    },
    wait: () => {
      const s = getState();
      return s.incidents.length > 0 && s.selectedIncidentId != null;
    },
    waitMs: 15000,
    minMs: 5000,
  },
  {
    key: "ai",
    title: "5 · AI-анализ",
    text: "AI определил: категория — пожар, приоритет — критический, нужны службы: пожарные + скорая. Без ключа Groq работает демо-классификатор (на это указывает метка AI FALLBACK в шапке).",
    minMs: 6000,
  },
  {
    key: "recommend",
    title: "6 · Рекомендации AI",
    text: "Кнопка «Рекомендовать бригады» подберёт ближайшие свободные подразделения и рассчитает путь по дорожной сети города (не по прямой).",
    auto: async () => {
      clickSel('[data-tut="recommend"]');
    },
    minMs: 6000,
  },
  {
    key: "dispatch",
    title: "7 · Направляем бригады",
    text: "Рекомендованные бригады отмечены. Нажимаем «Направить выбранных» — статусы поменяются на «в пути».",
    auto: async () => {
      clickSel('[data-tut="dispatch"]');
    },
    wait: () => getState().units.some((u) => u.status === "en_route" || u.status === "on_scene"),
    waitMs: 20000,
    minMs: 5000,
  },
  {
    key: "map",
    title: "8 · Смотрим на карту",
    text: "Бригада движется по улицам: пунктир — оставшийся маршрут, рассчитанный по дорожному графу (Dijkstra). Реку пересекают только мосты. Кликните по маркеру — карточка подразделения.",
    minMs: 6000,
  },
  {
    key: "resolve",
    title: "9 · Завершение происшествия",
    text: "Когда действия выполнены, диспетчер закрывает происшествие. Система выдаст карточку с оценкой: время реакции, задействованные бригады, итоговый балл.",
    auto: async () => {
      clickSel('[data-tut="resolve"]');
    },
    wait: () => getState().lastMission != null || getState().incidents.every((i) => i.status === "resolved"),
    waitMs: 20000,
    minMs: 5000,
  },
  {
    key: "mission",
    title: "10 · Итоговая оценка",
    text: "Модальное окно с результатом миссии: оценка по критериям (скорость, выбор бригад, закрытие). Так выглядит обратная связь диспетчера в учебном контуре.",
    wait: () => getState().lastMission != null,
    waitMs: 15000,
    minMs: 4000,
  },
  {
    key: "",
    title: "Готово!",
    text: "Вы прошли полный цикл. Дальше — экспериментируйте: другие сценарии (ДТП, наводнение, «три инцидента подряд»), выбор точки на карте, вопросы заявителю. Справка всегда слева внизу.",
    minMs: 4000,
  },
];

export default function Tutorial() {
  const { tutorialOpen } = useApp();
  const [idx, setIdx] = useState(0);
  const [auto, setAuto] = useState(true);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [found, setFound] = useState(true);
  const step = STEPS[idx];
  const finished = idx >= STEPS.length - 1;

  const close = useCallback(() => {
    setTutorialOpen(false);
  }, []);

  const next = useCallback(() => {
    setIdx((i) => Math.min(i + 1, STEPS.length - 1));
  }, []);

  // --- spotlight tracking ---
  useEffect(() => {
    if (!tutorialOpen) return;
    let raf = 0;
    let gone = 0;
    const track = () => {
      if (!step.key) {
        setRect(null);
        setFound(true);
        return;
      }
      const el = document.querySelector(`[data-tut="${step.key}"]`) as HTMLElement | null;
      if (el) {
        gone = 0;
        el.scrollIntoView({ block: "center", behavior: "smooth" });
        setRect(el.getBoundingClientRect());
        setFound(true);
      } else {
        gone += 1;
        setFound(gone < 30); // ~7.5s grace
        if (!found) setRect(null);
      }
      raf = requestAnimationFrame(track);
    };
    raf = requestAnimationFrame(track);
    const onResize = () => {
      if (step.key) {
        const el = document.querySelector(`[data-tut="${step.key}"]`) as HTMLElement | null;
        if (el) setRect(el.getBoundingClientRect());
      }
    };
    window.addEventListener("resize", onResize);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tutorialOpen, step.key]);

  // --- auto runner ---
  useEffect(() => {
    if (!tutorialOpen || !auto || !step.auto) return;
    let cancelled = false;
    (async () => {
      try {
        await step.auto?.();
      } catch (e) {
        if (!cancelled) pushToast("critical", `Туториал: ${e instanceof Error ? e.message : String(e)}`);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tutorialOpen, auto, idx]);

  useEffect(() => {
    if (!tutorialOpen || !auto) return;
    const minMs = step.minMs ?? 4000;
    const waitMs = step.waitMs ?? 20000;
    const t0 = Date.now();
    const timer = window.setInterval(() => {
      const dt = Date.now() - t0;
      const ok = step.wait ? step.wait() : true;
      if (dt >= minMs && ok) {
        window.clearInterval(timer);
        next();
      } else if (step.wait && dt >= waitMs) {
        window.clearInterval(timer);
        pushToast("warn", "Шаг туториала: ожидаемое состояние не появилось — перехожу дальше");
        next();
      }
    }, 400);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tutorialOpen, auto, idx]);

  if (!tutorialOpen) return null;

  const cardPos = cardPosition(rect);

  return (
    <div className="fixed inset-0 z-[1500]">
      {/* dim layers */}
      {rect ? (
        <>
          <div className="fixed bg-[rgba(2,6,16,0.78)]" style={{ top: 0, left: 0, right: 0, height: Math.max(0, rect.top - 6) }} />
          <div className="fixed bg-[rgba(2,6,16,0.78)]" style={{ top: rect.bottom + 6, left: 0, right: 0, bottom: 0 }} />
          <div className="fixed bg-[rgba(2,6,16,0.78)]" style={{ top: rect.top - 6, bottom: 0, left: 0, width: Math.max(0, rect.left - 6) }} />
          <div className="fixed bg-[rgba(2,6,16,0.78)]" style={{ top: rect.top - 6, bottom: 0, left: rect.right + 6, right: 0 }} />
          <div
            className="fixed border-2 border-cyan-400 rounded-md pointer-events-none skn-tut-glow"
            style={{ top: rect.top - 6, left: rect.left - 6, width: rect.width + 12, height: rect.height + 12 }}
          />
        </>
      ) : (
        <div className="fixed inset-0 bg-[rgba(2,6,16,0.78)]" />
      )}

      {/* card */}
      <div
        className="fixed w-[340px] max-w-[92vw] bg-cc-panel border border-cyan-500/50 rounded-lg shadow-2xl p-3.5"
        style={cardPos}
        data-tut-card
      >
        <div className="flex items-center gap-2 mb-1.5">
          <GraduationCap size={15} className="text-purple-400 shrink-0" />
          <span className="text-[9px] font-mono text-slate-500 tracking-wider uppercase shrink-0">
            Шаг {Math.min(idx + 1, STEPS.length)} / {STEPS.length}
          </span>
          {auto && !finished && <span className="text-[9px] text-purple-300 font-mono ml-auto animate-pulse">⏩ АВТО</span>}
        </div>
        <div className="text-[13px] font-bold text-white mb-1">{step.title}</div>
        <div className="text-[11px] text-slate-300 leading-relaxed">{step.text}</div>
        {!found && step.key && (
          <div className="mt-2 text-[10px] text-amber-400">Элемент сейчас не на экране — прокрутите или нажмите «Далее».</div>
        )}

        <div className="flex items-center gap-1.5 mt-3">
          {idx === 0 && (
            <div className="flex rounded border border-cc-border overflow-hidden mr-auto">
              <button
                onClick={() => setAuto(true)}
                className={`px-2 py-1 text-[10px] font-bold ${auto ? "bg-purple-500/30 text-purple-200" : "text-slate-500"}`}
              >
                АВТО
              </button>
              <button
                onClick={() => setAuto(false)}
                className={`px-2 py-1 text-[10px] font-bold ${!auto ? "bg-purple-500/30 text-purple-200" : "text-slate-500"}`}
              >
                РУЧНОЙ
              </button>
            </div>
          )}
          <button onClick={close} className="flex items-center gap-1 px-2 py-1 rounded text-[10px] text-slate-500 hover:text-slate-300">
            <SkipForward size={11} /> Пропустить
          </button>
          {finished ? (
            <>
              <button
                onClick={() => {
                  setHelpOpen(true);
                  close();
                }}
                className="flex items-center gap-1 px-2.5 py-1 rounded bg-cc-panel2 border border-cc-border text-slate-300 text-[10px] font-bold hover:text-cyan-300"
              >
                <BookOpen size={11} /> Справка
              </button>
              <button
                onClick={close}
                className="flex items-center gap-1 px-2.5 py-1 rounded bg-cyan-600 text-white text-[10px] font-bold hover:bg-cyan-500"
              >
                Закрыть <X size={11} />
              </button>
            </>
          ) : (
            <button
              onClick={next}
              className="flex items-center gap-1 px-2.5 py-1 rounded bg-cyan-600 text-white text-[10px] font-bold hover:bg-cyan-500"
            >
              Далее <ChevronRight size={11} />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function cardPosition(rect: DOMRect | null): React.CSSProperties {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const W = 340;
  const estH = 190;
  if (!rect) {
    return { top: Math.max(40, vh / 2 - estH / 2), left: Math.max(16, (vw - W) / 2) };
  }
  const below = rect.bottom + estH + 24 < vh;
  const top = below ? rect.bottom + 14 : Math.max(12, rect.top - estH - 14);
  const left = Math.min(Math.max(12, rect.left), vw - W - 12);
  return { top, left };
}
