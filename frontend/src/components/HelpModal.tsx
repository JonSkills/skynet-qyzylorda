import { BookOpen, GraduationCap, X } from "lucide-react";
import { setHelpOpen, setTutorialOpen, useApp } from "../store";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mb-4">
      <h3 className="text-[11px] font-bold tracking-wider text-cyan-300 uppercase mb-1.5">{title}</h3>
      <div className="text-[11px] text-slate-300 leading-relaxed space-y-1.5">{children}</div>
    </section>
  );
}

function Kbd({ children }: { children: React.ReactNode }) {
  return <span className="px-1 py-0.5 rounded bg-cc-panel2 border border-cc-border text-[10px] font-mono text-cyan-200">{children}</span>;
}

export default function HelpModal() {
  const { helpOpen } = useApp();
  if (!helpOpen) return null;

  return (
    <div className="fixed inset-0 z-[1600] flex items-center justify-center p-4" onClick={() => setHelpOpen(false)}>
      <div className="absolute inset-0 bg-[rgba(2,6,16,0.8)]" />
      <div
        className="relative w-full max-w-2xl max-h-[86vh] overflow-y-auto bg-cc-panel border border-cc-border rounded-lg p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 mb-4">
          <BookOpen size={18} className="text-cyan-400" />
          <h2 className="text-[15px] font-black tracking-wider text-white">СПРАВКА · КАК ПОЛЬЗОВАТЬСЯ SKYNET QYZYLORDA</h2>
          <button
            onClick={() => {
              setHelpOpen(false);
              setTutorialOpen(true);
            }}
            className="ml-auto flex items-center gap-1 px-2 py-1 rounded bg-purple-500/15 border border-purple-500/40 text-purple-300 text-[10px] font-bold hover:bg-purple-500/30"
          >
            <GraduationCap size={12} /> ТУТОРИАЛ
          </button>
          <button onClick={() => setHelpOpen(false)} className="text-slate-500 hover:text-white ml-2">
            <X size={16} />
          </button>
        </div>

        <Section title="Что это">
          <p>
            SKYNET QYZYLORDA — <b>учебная симуляция</b> диспетчерской службы города Кызылорда (DEMO). Все данные
            (звонки, инциденты, координаты) симулируются. <b>Не является действующей службой 112</b>: реальные
            экстренные вызовы выполняйте по телефону 112.
          </p>
        </Section>

        <Section title="Рабочий цикл диспетчера">
          <ol className="list-decimal list-inside space-y-1">
            <li><b>Звонок</b> — слева «Входящие вызовы»: выберите обращение.</li>
            <li><b>Диалог</b> — справа спросите у заявителя адрес / число пострадавших (он отвечает).</li>
            <li><b>Создать инцидент</b> — AI-анализ уже готов; точка берётся из сценария или с карты (режим «Выбрать точку» на карте).</li>
            <li><b>Рекомендовать бригады</b> — AI подберёт ближайшие свободные подразделения и рассчитает маршрут <i>по дорогам</i>.</li>
            <li><b>Направить</b> — бригады едут по улицам (пунктир — остаток маршрута).</li>
            <li><b>Завершить</b> — карточка с оценкой миссии (скорость, выбор бригад, итоговый балл).</li>
          </ol>
        </Section>

        <Section title="Панели">
          <ul className="space-y-1">
            <li><b>Входящие вызовы</b> — очередь звонков со статусом: новый / в работе / создан инцидент.</li>
            <li><b>Инциденты</b> — все происшествия; клик — карточка, выбор для диспетчеризации.</li>
            <li><b>Диалог</b> — переписка с заявителем + кнопка создания инцидента.</li>
            <li><b>AI-анализ</b> — категория, приоритет, нужные службы, уверенность, недостающие детали; метка GROQ LLM или AI FALLBACK.</li>
            <li><b>Диспетчер</b> — рекомендации, выбор бригад, активные назначения, завершение.</li>
            <li><b>Бригады</b> — все подразделения со статусами; «Отозвать» возвращает бригаду на базу.</li>
            <li><b>Журнал</b> — лента событий (звонки, назначение, прибытие, закрытие).</li>
            <li><b>Симуляция</b> — пуск/пауза/стоп/сброс, скорость 1x/2x/4x, сценарии, RESET DEMO.</li>
          </ul>
          <p>
            Кнопки по правому краю (иконки панелей) — скрыть/показать левую, правую и нижнюю панели.
            На узком окне (планшет/телефон) интерфейс складывается в вкладки под картой.
          </p>
        </Section>

        <Section title="Карта">
          <ul className="list-disc list-inside space-y-1">
            <li>Тёмный слой OpenStreetMap + DEMO-геометрия города (улицы, река, мосты, районы, объекты).</li>
            <li>Кнопка «Слои» справа вверху — показать/скрыть отдельные слои.</li>
            <li>Маркеры: 🚒🚑🚓🧯 — базы бригад, ⛨ — объекты (больницы и т.п.), цветные — инциденты по статусу.</li>
            <li><b>Выбрать точку</b> (режим на карте) — отметьте место вручную; иначе для сценария используются предзаданные DEMO-точки.</li>
            <li>Маршруты считаются по дорожному графу (Dijkstra); если сеть не доступна — fallback по прямой (помечается как DEMO).</li>
          </ul>
        </Section>

        <Section title="AI-анализ">
          <p>
            Есть ключ Groq (<Kbd>GROQ_API_KEY</Kbd> в <Kbd>backend/.env</Kbd>) → анализ делает LLM (мета-модель в
            <Kbd>.env</Kbd>). Без ключа — детерминированный демо-классификатор (русский + казахский).
            Поля анализа: <b>category</b> (fire/traffic/medical/flood/other), <b>priority</b> (critical/high/medium/low),
            <b>services</b> (какие службы нужны), <b>confidence</b>, <b>missing_info</b> (что уточнить у заявителя).
          </p>
        </Section>

        <Section title="Сценарии (демо)">
          <ul className="space-y-1">
            <li>🔥 <b>Пожар в жилом доме</b> — звонок, AI-анализ, пожарные + скорая; позднее: «ещё человек у окна».</li>
            <li>🚗 <b>ДТП на перекрёстке</b> — скорая + полиция; позднее дорога перекрыта, маршрут пересчитывается.</li>
            <li>🌊 <b>Затопление дороги</b> — спасатели + полиция, ограничение движения.</li>
            <li>🎬 <b>Три инцидента подряд</b> — не хватает бригад, приоритет решаете вы.</li>
          </ul>
          <p>Клик по карточке сценария — немедленный запуск (звонки приходят по симуляционному времени).</p>
        </Section>

        <Section title="Симуляция и время">
          <p>
            Счётчик T+… — время симуляции (не реальное). Пуск/пауза/стоп управляют движением бригад и приходом
            запланированных событий. Скорость 1x/2x/4x. «Сброс» — время к нулю, бригады на базы.
            <b> RESET DEMO</b> — полная очистка: звонки, инциденты, события (базы и сценарии остаются).
          </p>
        </Section>

        <Section title="Оценка миссии">
          <p>
            После закрытия инцидента — карточка: <b>время реакции</b> (от звонка до прибытия),
            <b>задействованные бригады</b>, соответствие выбранных служб категории, <b>итоговый балл 0–100</b>.
            Методика — учебная: чем быстрее и точнее, тем выше балл.
          </p>
        </Section>

        <div className="text-[9px] text-slate-600 border-t border-cc-border pt-2">
          SKYNET QYZYLORDA · DEMO MODE · симулированные данные · не является службой экстренного вызова 112
        </div>
      </div>
    </div>
  );
}
