# SKYNET QYZYLORDA — AI-Powered Urban Emergency Digital Twin

Интерактивный диспетчерский центр и цифровой двойник города Кызылорда (Казахстан) для моделирования реагирования экстренных служб, AI-анализа обращений и интеллектуальной маршрутизации по дорожной сети с динамическим перестроением пути.

> **DEMO SYSTEM — NOT A REAL EMERGENCY SERVICE.**  
> Все обращения, подразделения, координаты объектов на карте и события являются синтетическими демонстрационными данными (`DEMO MODE`) и не подключены к действующим службам 112.

---

## 1. Архитектура и структура проекта

```text
Skynet_Q/
├── backend/
│   ├── .env.example                 # Шаблон переменных окружения (без секретов)
│   ├── requirements.txt             # Python-зависимости (FastAPI, SQLAlchemy, httpx, Pydantic)
│   ├── scripts/
│   │   ├── generate_city_v2.py      # Генератор синтетической геометрии города (seed=42)
│   │   ├── routing_test.py          # Тест графа дорог, OSRM/fallback, перекрытий и /api/routes/*
│   │   └── integration_test.py      # Сквозной e2e тест всех сценариев
│   └── app/
│       ├── main.py                  # FastAPI entrypoint + WebSocket /ws/events + /api/health
│       ├── config.py                # Настройки из .env (Pydantic Settings)
│       ├── database.py              # SQLite + SQLAlchemy + безопасные авто-миграции
│       ├── seed.py                  # Идемпотентный сидинг демо-подразделений и сценариев
│       ├── ws.py                    # WebSocket ConnectionManager
│       ├── data/
│       │   ├── city_objects.geojson # Дороги, мосты, река Сырдарья, районы, объекты (DEMO)
│       │   ├── demo_units.json      # 8 экстренных подразделений (fire/ambulance/police/rescue)
│       │   └── demo_scenarios.json  # 5 воспроизводимых сценариев (вкл. route_recalc_demo)
│       ├── models/                  # SQLAlchemy ORM: Call, Caller, Incident, Unit, Dispatch, Route, RoadClosure, IncidentEvent, Scenario
│       ├── schemas/                 # Pydantic-схемы валидации запросов и AI-ответов
│       ├── services/
│       │   ├── ai_engine.py         # Groq LLM (RU/KK) + детерминированный fallback с учётом диалога
│       │   ├── caller_engine.py     # Диалог с заявителем (без выдумывания фактов)
│       │   ├── gis_engine.py        # OSRM (опционально) -> road_graph -> fallback + compare_routes
│       │   ├── road_graph.py        # Граф дорожной сети (~3356 узлов, ~6283 ребра), Dijkstra, режимы, объезды
│       │   ├── dispatch_engine.py   # Подбор по дорожному ETA, защита от 409 двойного назначения, скоринг
│       │   ├── simulation_engine.py # Серверный цикл симуляции (0.5с тик), движение, перекрытия, пересчёт
│       │   ├── scenario_engine.py   # Запуск сценариев по симуляционному времени
│       │   └── economy.py           # Правила экономики смены
│       └── api/                     # REST-роутеры: calls, incidents, routes, units, map, analytics, shift, scenarios, simulation, demo
└── frontend/
    ├── package.json                 # React 19, TypeScript, Vite 7, Tailwind CSS 4, Leaflet, Recharts, Lucide
    └── src/
        ├── pages/
        │   ├── Landing.tsx          # Стартовый экран Command Center с живыми статусами
        │   └── Dashboard.tsx        # 4-зонный Command Center (TopBar, Left, Map, Right, Bottom)
        ├── services/
        │   ├── api.ts               # REST-клиент
        │   ├── websocket.ts         # WS-клиент с автоматическим polling-fallback (3с)
        │   └── guidedDemo.ts        # Однокнопочный сценарий START LIVE DEMO (Pause/Resume/Reset)
        ├── store.ts                 # Единый state-контейнер на useSyncExternalStore
        └── components/              # CityMap, IncomingCalls, IncidentList, CallerDialog, AIAnalysis, DispatchPanel, RoutePanel, UnitList, EventTimeline, SimulationControls, AnalyticsModal, GuidedDemoBar, MissionResultModal
```

---

## 2. Smart Routing, ETA и Dynamic Rerouting

### Smart Routing Engine (`road_graph.py` + `gis_engine.py`)
1. **Приоритет маршрутизации**:
   - **OSRM API** (если задан `OSRM_URL`, доступен и отсутствуют активные перекрытия) — возвращает реальную GeoJSON-геометрию и альтернативы.
   - **Локальный дорожный граф** (`road_graph.py`) — аналитическое разбиение пересечений улиц/проспектов Кызылорды (~3356 узлов, ~6283 ребра) с учётом реки Сырдарья и двух мостов, алгоритм Дейкстры.
   - **Резервный fallback** — линейная интерполяция только при невозможности графового пути (всегда явно маркируется как `straight_demo`, никогда не называется дорожным маршрутом).
2. **Три режима маршрутизации**:
   - `fastest` — минимизация времени пути по скоростям классов дорог (`main_avenue`: 50 км/ч, `street`: 30 км/ч);
   - `shortest` — минимизация геометрической дистанции;
   - `optimal` — сбалансированная функция стоимости: `travel_time + 60 * distance_km + restriction_penalty`.
3. **Сравнение Route A/B/C**: диспетчер видит альтернативы с расстоянием, стоимостью, наличием ограничений и может вручную переключить маршрут активного экипажа (`POST /api/incidents/dispatches/{id}/select-route`).

### Расчёт ETA
- **Estimated real-world duration (`eta_real_sec`)**: расчёт по длине дорожных сегментов и условным скоростям подразделения/класса дорог.
- **Simulated ETA (`eta_sim_sec`)**: время прибытия с учётом ускорения симуляции (`×1 / ×2 / ×4`). В интерфейсе явно помечается как **`SIMULATED ETA`** / **`SIM`**.

### Dynamic Rerouting (`simulation_engine.py`)
При возникновении перекрытия (`road_block` из сценария или ручное перекрытие через UI / `POST /api/simulation/close-road`):
1. Определяются дорожные рёбра в зоне перекрытия и сохраняются в реестр + таблицу БД `road_closures`.
2. Для всех подразделений `en_route` проверяется, пересекает ли оставшийся участок пути (`_ahead_points`) зону перекрытия.
3. Из текущей позиции подразделения до инцидента строится новый объездной маршрут с исключением закрытых рёбер (`blocked_edges`).
4. Новый путь сохраняется в таблицу `routes`, обновляется `Dispatch`, отправляется WebSocket-событие `route_recalculated` с `old_route` и `new_route`.
5. На карте старый маршрут отображается красным пунктиром, новый — линией подразделения, и появляется баннер **`ROUTE RECALCULATED`**.

---

## 3. Классификация данных и компонентов

- **Реальные открытые данные**: картографические тайлы OpenStreetMap, географический центр и ориентиры города Кызылорда (`44.8067° N, 65.7810° E`).
- **Синтетические данные (`DEMO`)**: дорожная сетка и геометрия реки в `city_objects.geojson`, 8 подразделений (`demo_units.json`), 5 сценариев (`demo_scenarios.json`), обращения и ответы заявителей.
- **AI-функции**: Groq API (`llama-3.3-70b-versatile`) со строгим Pydantic JSON-контрактом (`AIAnalysis`), анализом русского и казахского языков и запретом на выдумывание координат.
- **Алгоритмические fallback**: локальный RU/KK классификатор `fallback_analyze` (учитывает текст обращения + ответы заявителя из диалога) и локальный граф `road_graph.py` на алгоритме Дейкстры.
- **Симуляционные процессы**: серверный цикл `SimulationEngine` (`0.5s` тик), ускорение `×1/×2/×4/×8`, плавная интерполяция по маршруту, динамические события.
- **Внешние API**: Groq Chat Completions API (опционально), OSRM Route API (опционально), OpenStreetMap Tile Server.

---

## 4. Настройка `.env`

Скопируйте `backend/.env.example` в `backend/.env` (файл `.env` добавлен в `.gitignore` и не должен коммититься с ключами):

```env
GROQ_API_KEY=                   # Опционально. Без ключа используется локальный RU/KK fallback
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=llama-3.3-70b-versatile

OSRM_URL=                       # Опционально (например https://router.project-osrm.org или локальный OSRM)

DEMO_MODE=true
DATABASE_URL=sqlite:///./skynet_qyzylorda.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
LOG_LEVEL=INFO
SIM_TICK_SEC=0.5
BASE_UNIT_SPEED_KMH=42
TIME_SCALE=2
```

---

## 5. Локальный запуск (Development)

### Требования
- Python 3.11+
- Node.js 20+ / npm 10+

### Запуск Backend
```powershell
cd backend
py -3.11 -m pip install -r requirements.txt
py -3.11 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Проверка готовности: `http://127.0.0.1:8000/api/health`

### Запуск Frontend
```powershell
cd frontend
npm install
npm run dev
```
Открыть в браузере: `http://localhost:5173`

---

## 6. Тестирование

При запущенном backend (например на `http://127.0.0.1:8000` или `:8001`):

```powershell
cd backend
py -3.11 scripts/routing_test.py http://127.0.0.1:8000
py -3.11 scripts/integration_test.py http://127.0.0.1:8000
```

Production сборка frontend:
```powershell
cd frontend
npm run build
```

---

## 7. Инструкция проведения демонстрации (60–90 секунд)

1. Откройте стартовый экран `/` — жюри сразу видит концепцию, статус `AI ENGINE`, `ROUTING` и число доступных демо-сценариев.
2. Нажмите **`START LIVE DEMO`** (или нажмите `LIVE DEMO` в верхней панели Command Center).
3. Система автоматически пройдёт весь цикл на скорости `×4`:
   - **Step 1–2**: Поступит обращение о пожаре и выполнится AI-анализ (категория `fire`, `critical`, нужные службы `fire + ambulance`).
   - **Step 3–4**: Движок диспетчеризации подберёт ближайшие подразделения **по дорожному ETA** и построит оптимальные маршруты на карте Кызылорды.
   - **Step 5–6**: Подразделения начнут движение по улицам; при ~30% пути появится **демонстрационное перекрытие дороги (DEMO)**.
   - **Step 7**: Сработает автоматический пересчёт — отобразится баннер **`ROUTE RECALCULATED`**, старый маршрут останется красным пунктиром, а подразделение перестроится на объездной путь.
   - **Step 8–9**: Бригады прибудут на место, откроется карточка **Mission Completed** со статистикой, скорингом и таймлайном.
4. Дополнительно можно показать:
   - Пауза/продолжение/сброс демо кнопками `PAUSE DEMO` / `RESUME DEMO` / `RESET DEMO`;
   - Ручное сравнение **Route A/B/C** и переключение режима в панели `SMART ROUTING`;
   - Кнопку **Аналитика** в верхней панели (графики Recharts по реальным записям БД);
   - Сценарий 5 (`Перестроение маршрута`) или Сценарий 4 (`Три инцидента подряд`).

---

## 8. Подготовка к публичному развёртыванию (Deployment)

- Frontend собирается статически командой `cd frontend && npm run build` в `frontend/dist/`.
- Backend запускается командой `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Для публичного размещения необходимо:
  1. Указать домен фронтенда в `CORS_ORIGINS` (и настроить проксирование `/api` и `/ws` на backend, например через Nginx/Caddy/Vercel/Render).
  2. Задать `GROQ_API_KEY` в секретах хостинга (не в репозитории).
  3. **Ограничение SQLite**: бесплатные PaaS с эфемерной ФС (Render Free, Railway ephemeral) сбрасывают файл `skynet_qyzylorda.db` при перезапуске контейнера — для постоянного хранения в production подключите PostgreSQL через `DATABASE_URL` или persistent volume.
