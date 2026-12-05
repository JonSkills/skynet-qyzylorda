# SKYNET QYZYLORDA — PROJECT AUDIT & MODERNIZATION PLAN

Дата аудита: 2026-12-05  
Базовый коммит Git: `835af54` (рабочая копия в `C:\Users\user\Desktop\Skynet_Q`, скопирована из `C:\Users\user\Desktop\SKYNET-QYZYLORDA`)

---

## 1. Существующая архитектура и технологический стек

### Backend (`backend/`)
- **Стек**: Python 3.11.6, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2 / `pydantic-settings`, SQLite (`skynet_qyzylorda.db`), `httpx`, WebSocket (`/ws/events`).
- **Модели БД (`backend/app/models/`)**: `Call`, `Caller`, `Incident`, `Unit`, `Dispatch`, `IncidentEvent`, `Scenario`.
- **Сервисы (`backend/app/services/`)**:
  - `ai_engine.py` — triage обращений (Groq API + локальный rule-based fallback для RU/KK).
  - `caller_engine.py` — сценарный и базовый диалог с заявителем.
  - `gis_engine.py` — загрузка `city_objects.geojson`, расчёт расстояний, `build_route` (OSRM → `road_graph` → прямая линия), интерполяция `position_along`.
  - `road_graph.py` — граф дорожной сети (3356 узлов, 6283 ребра), Dijkstra, режимы `fastest` / `shortest` / `optimal`, `route_options` (Route A/B/C), `edges_near` для перекрытий.
  - `dispatch_engine.py` — рекомендация подразделений, назначение с защитой от двойного назначения (`409`), отмена, разрешение инцидента, скоринг миссии (`build_mission_result`).
  - `simulation_engine.py` — тик-цикл `0.5s`, ускорение `1x–8x`, движение подразделений по геометрии, динамические события, реестр перекрытий и перестроение маршрутов.
  - `scenario_engine.py` — загрузка 5 демо-сценариев из `demo_scenarios.json`.
  - `economy.py`, `api_helpers.py` — экономика смены и общие сериализаторы REST/WS.
- **API (`backend/app/api/`)**: `calls`, `incidents`, `units`, `map`, `analytics`, `shift`, `scenarios`, `simulation`, `demo`, `health`, `/ws/events`.

### Frontend (`frontend/`)
- **Стек**: React 19.1, TypeScript 5.8, Vite 7.0, Tailwind CSS 4.1, React Router 7.6, Leaflet 1.9 + React Leaflet 5.0, Lucide React.
- **Состояние**: модульный store (`store.ts`) на `useSyncExternalStore`, WebSocket-клиент (`websocket.ts`) с fallback-поллингом `3s`.
- **Страницы**: `Landing.tsx` (`/`), `Dashboard.tsx` (`/command`).
- **Компоненты**: `TopBar`, `GuidedDemoBar`, `StatCards`, `IncomingCalls`, `IncidentList`, `CityMap`, `CallerDialog`, `AIAnalysis`, `DispatchPanel`, `RoutePanel`, `UnitList`, `ShiftSummary`, `EventTimeline`, `SimulationControls`, `MissionResultModal`, `ToastStack`, `Tutorial`, `HelpModal`.

---

## 2. Работающие модули (сохранить как основу)

1. **Дорожный граф (`road_graph.py`)**: аналитическое разбиение пересечений улиц и проспектов, клиппинг по реке Сырдарья с сохранением 2 мостов, Dijkstra, три режима (`fastest`, `shortest`, `optimal`), генерация альтернатив и реальный объезд заблокированных рёбер (11/11 проверок Part 1 в `routing_test.py` проходят).
2. **Движение подразделений (`simulation_engine.py`)**: серверный цикл, единый источник истины на backend, плавная интерполяция по маршруту, фиксация `arrived_at` и `unit_arrived`, передача координат по WebSocket (`unit_moving`).
3. **Защита от двойного назначения и переходов статусов (`dispatch_engine.py`, `incidents.py`)**: серверная проверка занятости подразделения (`409`) и таблицы допустимых переходов статусов.
4. **Сценарный движок (`demo_scenarios.json`, `scenario_engine.py`)**: 5 сценариев (`fire_residential`, `traffic_accident`, `flood_road`, `multiple_incidents`, `route_recalc_demo`) и 8 демо-подразделений (`demo_units.json`).
5. **Базовый поток WebSocket + fallback polling** и `demo/reset`.

---

## 3. Частично работающие модули

1. **AI Engine (`ai_engine.py`)**:
   - Groq работает только при наличии `GROQ_API_KEY` (в текущем `.env` ключ пустой, поэтому активен `fallback`).
   - **Пробел**: `fallback_analyze(text)` игнорирует контекст `dialogue` (ответы заявителя из диалога не влияют на анализ в fallback-режиме). В ключевых словах `infrastructure` ошибочно присутствует `"сәлем"` и дублируется `"горит"` в `fire`.
2. **Dispatch Engine (`dispatch_engine.py`)**:
   - `recommend()` выбирает ближайшее подразделение по **прямой (haversine)**, а не по времени дорожного маршрута (`road_graph`/OSRM), что нарушает ТЗ (п. 8.2), особенно при наличии реки Сырдарья и мостов.
   - Нет возврата альтернативных доступных подразделений и текстового обоснования рекомендации (почему выбрана именно эта бригада).
3. **Routing & OSRM (`gis_engine.py`, `road_graph.py`)**:
   - `fetch_osrm_route` не запрашивает `alternatives=true` и `steps=true`, игнорирует `mode`, а `build_route` при включённом OSRM игнорирует `blocked_edges`.
   - Нет разделения `real_eta_sec` и `sim_eta_sec`, нет поля наличия ограничений и детализации стоимости маршрута в `route_options`.
   - Нет сохранения маршрутов и перекрытий в БД (таблицы `routes` и `road_closures` отсутствуют — перекрытия живут только в памяти `SimulationEngine`).
4. **Сценарии (`demo_scenarios.json`, `SimulationControls.tsx`, `IncomingCalls.tsx`)**:
   - В `demo_scenarios.json` есть 5-й сценарий `route_recalc_demo`, но `SimulationControls.tsx` (`SCENARIO_META`) и `IncomingCalls.tsx` (`<select>`) знают только про 4.
   - В сценарии `flood_road` динамическое событие — только `incident_note`, без реального перекрытия/ограничения дороги и перестроения маршрута.
5. **Аналитика (`analytics.py`)**:
   - В `avg_response_sec` используется `d.completed_at` вместо `d.arrived_at or d.completed_at`.
   - Отсутствуют метрики `route_recalculations` и `completed_scenarios` из ТЗ п. 20; на фронтенде нет визуализации распределения по категориям/приоритетам и графиков.
6. **Guided Demo (`guidedDemo.ts`, `GuidedDemoBar.tsx`)**:
   - Есть STOP / RESTART / EXIT, но нет явных **Pause Demo / Resume Demo** и **Reset Demo** согласно ТЗ п. 16.
   - Шаги Guided Demo используют собственную нумерацию (10 шагов), а при гонке между `road_block` сценария и ручным `closeRoad` возможны граничные случаи.

---

## 4. Сломанные функции (критические дефекты)

1. **[КРИТИЧНО] Сломанная геометрия слоёв карты (`city_objects.geojson` + `CityMap.tsx`)**:
   - `generate_city_v2.py` сохранил объекты с `properties.kind` (`street`, `main_avenue`, `river`, `bridge`, `district`, `hospital`, `fire_station`, `police_station`, `rescue_base`, `infrastructure`), но **без поля `properties.layer`**.
   - `CityMap.tsx` фильтрует фичи по `f.properties.layer === "roads" | "water" | "districts" | "objects" | "bridges"`.
   - **Итог**: на карте не отображается ни одна дорога, ни река Сырдарья, ни мосты, ни районы, ни больницы/пожарные части/полиция! Также падает проверка `{"roads", "water", "districts", "objects"} <= layers` в `integration_test.py`.
2. **[КРИТИЧНО] Сломанная вёрстка Command Center (`Dashboard.tsx`, строка 91)**:
   - На главном контейнере рабочей зоны написано `className="flex-1 min-h-0 p-2 gap-2 flex-row"` **без класса `flex`**.
   - Из-за отсутствия `flex` три колонки (Left Panel, Map, Right Panel) не выстраиваются горизонтально как flex-контейнер!
3. **[БАГ] Ложная подпись маршрута в `DispatchPanel.tsx` (строки 160–162)**:
   - Для любого метода кроме `"osrm"` (включая реальный дорожный маршрут `"road_network_demo"`) UI пишет `"DEMO-маршрут"` с подсказкой `"Демо-маршрут по прямой (OSRM не подключён)"`.
4. **[БАГ] Диалог с заявителем теряет историю (`CallerDialog.tsx`, `api_helpers.py`)**:
   - Сообщения диалога хранятся только в локальном `useState` и сбрасываются при переключении вызова или обновлении страницы; `call_to_out` не отдаёт сохранённый `dialogue`.
5. **[БАГ] `routing_test.py` падает с необработанным `URLError`** при недоступности сервера вместо штатного `SKIP`.
6. **[БАГ] Неверная кнопка/передача данных в `create_incident`**: при повторном AI-анализе с выбранными координатами координаты сохраняются в `call.analysis`, но `create_incident` не подхватывает их, если не переданы повторно в `IncidentCreate`.

---

## 5. Отсутствующие функции (по ТЗ)

1. **API-эндпоинты (ТЗ п. 18)**:
   - `POST /api/incidents/analyze`
   - `GET /api/routes`
   - `POST /api/routes/calculate`
   - `POST /api/routes/compare`
   - `POST /api/routes/recalculate`
2. **Таблицы БД (ТЗ п. 17)**:
   - `routes` (история построенных и выбранных маршрутов с GeoJSON-геометрией, расстоянием, длительностью, типом и провайдером);
   - `road_closures` (персистентные перекрытия дорог в БД, синхронизируемые с `SimulationEngine`).
3. **Визуализация перестроения маршрута (ТЗ п. 6.8)**:
   - На карте не сохраняется и не отображается **старый маршрут** (до перекрытия) в сравнении с **новым объездным маршрутом**, и нет явного баннера/индикатора `ROUTE RECALCULATED` на карте/панели.
4. **Интерактивные элементы Command Center (ТЗ п. 4.4, 7.3, 20)**:
   - В `TopBar`: отображение текущей даты и времени (`useClock` объявлен, но не выведен!), панель/дропдаун уведомлений, кнопка перехода в аналитику и быстрого запуска `START LIVE DEMO`.
   - В `Left Panel` (`IncidentList`): фильтры по статусу, приоритету и поиск.
   - В `CityMap`: слои `Roads` (улицы), `Incidents`, `Units`, `Hospitals`, `Fire Stations`, `Police`, `Infrastructure`, `Road Closures`, `Routes`, выбор единицы на карте, центрирование города, подсказки, сравнение старого и нового маршрута.
   - В `UnitList` / детали юнита: отображение Unit ID, текущей задачи, начальных/текущих координат, оставшегося расстояния, SIMULATED ETA, выбранного маршрута.
   - В `Analytics`: панель/модалка аналитики с реальными метриками (категории, приоритеты, `route_recalculations`, `completed_scenarios`, графики/диаграммы Recharts).
   - `README.md` в корне репозитория отсутствует.

---

## 6. Проблемы интерфейса и производительности

- **Интерфейс**:
  - На `Landing.tsx` установлен `overflow-hidden` на корневом экране — на ноутбуках с небольшим по высоте экраном возможна обрезка нижней части. Также не показывается количество доступных демо-сценариев.
  - В `Dashboard.tsx` при `1920×1080` и `1280×720` отсутствующий `flex` ломает композицию; после исправления нужно проверить, чтобы центральная карта стабильно занимала ~55–65% площади, а панели не обрезали кнопки.
  - В `DispatchPanel.tsx` блоки имеют жёсткие `max-h-[52%]` внутри `overflow-y-auto`, из-за чего на средних экранах внутренние скроллы конкурируют.
  - Единицы в `SimulationControls` отображают только 4 сценария в `grid-cols-2`, 5-й сценарий отображается без метаданных и ломает симметрию.
- **Производительность**:
  - `CityMap.tsx` перерисовывает `<GeoJSON>` для 200+ объектов при любом изменении состояния, если не мемоизирован/стабилен `data`; мемоизация `FeatureCollection` исключит лишние перерисовки.
  - В `SimulationEngine.tick()` при каждом тике для всех активных назначений пересчитывается `haversine` по всем точкам маршрута; кэширование длины сегментов безопасно ускорит тик при большом числе юнитов.
  - В `road_graph.py` `_build_graph()` кэшируется через `@lru_cache(maxsize=1)` — это хорошо, но `edges_near()` делает линейный проход по 6283 рёбрам (для одиночных кликов приемлемо, занимает несколько миллисекунд).

---

## 7. План модернизации

### 1. Что сохраняем
- Весь рабочий backend-фундамент: FastAPI + SQLAlchemy + SQLite + WebSocket + `SimulationEngine` + `road_graph.py` + `dispatch_engine.py` + `caller_engine.py` + `economy.py`.
- Все 5 существующих сценариев в `demo_scenarios.json` и 8 подразделений в `demo_units.json`.
- Совместимость всех существующих REST-эндпоинтов и WS-событий.
- Тёмный стиль Command Center (`#05080f`, `#0a111f`, `#22d3ee`) и Leaflet + OpenStreetMap.

### 2. Что исправляем
- `Dashboard.tsx`: восстанавливаем `flex` в главном контейнере и адаптивные размеры (карта 55–65% на 1920×1080, отсутствие переполнений на 1280×720 / 1366×768).
- `city_objects.geojson` + `generate_city_v2.py` + `CityMap.tsx`: добавляем/нормализуем `properties.layer` (`roads`, `water`, `districts`, `objects`, `bridges`) и гарантируем отображение всех слоёв и их корректное переключение.
- `DispatchPanel.tsx`: исправляем ложную подпись `"Демо-маршрут по прямой"` → реальное отображение `ROAD GRAPH (DEMO)` / `OSRM` / `STRAIGHT FALLBACK`.
- `dispatch_engine.py`: переводим `recommend()` на подбор подразделений по **реальному времени дорожного маршрута** (`road_graph` / OSRM), возвращаем также альтернативные подразделения и объяснение рекомендации.
- `ai_engine.py`: передаём `dialogue` и в `fallback_analyze()`, очищаем ошибочные ключевые слова (`"сәлем"` и дубликат `"горит"`), сохраняем координаты из `call.analysis` при создании инцидента.
- `CallerDialog.tsx` + `api_helpers.py`: возвращаем историю диалога с сервера, чтобы она не терялась.
- `analytics.py`: исправляем расчёт `avg_response_sec` на `arrived_at`, добавляем `route_recalculations` и `completed_scenarios`.
- `routing_test.py` и `integration_test.py`: исправляем обработку `URLError` и обновляем проверку количества сценариев (5).

### 3. Что перерабатываем
- **Command Center UI** (`Landing.tsx`, `TopBar.tsx`, `Dashboard.tsx`, `IncidentList.tsx`, `CityMap.tsx`, `DispatchPanel.tsx`, `RoutePanel.tsx`, `UnitList.tsx`, `SimulationControls.tsx`, `GuidedDemoBar.tsx`):
  - Профессиональная композиция Emergency Operations Center: стартовый экран с живыми статусами и числом сценариев;
  - TopBar с датой/временем, уведомлениями, кнопками аналитики и `START LIVE DEMO`;
  - Левая панель с фильтрами по приоритету/статусу;
  - Центральная карта с чётким разделением: активный маршрут vs старый перечёркнутый маршрут (`ROUTE RECALCULATED`), Route A/B/C сравнение, перекрытия, попапы и клик по юниту/инциденту;
  - Правая панель с полным контекстом инцидента, диалогом, AI-анализом, рекомендациями (причина + ручной выбор + альтернативы маршрута) и деталями подразделений (ID, задача, координаты, остаток пути, `SIMULATED ETA`);
  - Нижняя панель с журналом событий (вкл. `route_recalculated`), управлением симуляцией (`1x/2x/4x`, Pause/Resume/Stop/Reset) и всеми 5 сценариями.

### 4. Что добавляем
- Модели БД `Route` (`routes`) и `RoadClosure` (`road_closures`) с безопасным автосозданием и сохранением истории маршрутов и перекрытий.
- Недостающие API-маршруты: `POST /api/incidents/analyze`, `GET /api/routes`, `POST /api/routes/calculate`, `POST /api/routes/compare`, `POST /api/routes/recalculate`.
- Расширение `road_graph.py` и `gis_engine.py`: настраиваемая функция стоимости маршрута, `real_eta_sec` vs `sim_eta_sec`, статус ограничений по маршруту, поддержка альтернатив OSRM (если настроен).
- Расширение `flood_road` сценария реальным дорожным перекрытием/объездом.
- Панель/модальное окно **Analytics** (Recharts) с реальными расчётами из БД: по категориям, по приоритетам, среднее время реагирования, количество перестроений маршрутов, завершённые сценарии.
- Поддержка **Pause / Resume / Reset** в `GuidedDemoBar` + визуальная индикация `ROUTE RECALCULATED`.
- Актуальный `README.md` с инструкцией запуска, `.env`, архитектурой и руководством по демонстрации.

### 5. Какие файлы затрагиваем
- **Backend**: `app/models/` (`route.py`, `road_closure.py`, `__init__.py`), `app/schemas/` (`ai.py`, `incident.py`, `sim.py`), `app/services/` (`ai_engine.py`, `road_graph.py`, `gis_engine.py`, `dispatch_engine.py`, `simulation_engine.py`, `api_helpers.py`), `app/api/` (`calls.py`, `incidents.py`, `routes.py`, `simulation.py`, `analytics.py`, `demo.py`), `app/main.py`, `app/data/city_objects.geojson`, `app/data/demo_scenarios.json`, `scripts/generate_city_v2.py`, `scripts/routing_test.py`, `scripts/integration_test.py`.
- **Frontend**: `package.json` (если добавим `recharts`), `src/types/index.ts`, `src/store.ts`, `src/services/api.ts`, `src/services/guidedDemo.ts`, `src/pages/Landing.tsx`, `src/pages/Dashboard.tsx`, `src/components/*` (`TopBar`, `GuidedDemoBar`, `StatCards`, `IncomingCalls`, `IncidentList`, `CityMap`, `CallerDialog`, `AIAnalysis`, `DispatchPanel`, `RoutePanel`, `UnitList`, `EventTimeline`, `SimulationControls`, новый `AnalyticsModal.tsx`).
- **Docs**: `PROJECT_AUDIT.md`, `README.md`.

### 6. Какие риски есть
- **Связанные порты в среде**: на портах `8000` и `5173` уже запущены процессы (вероятно из исходной папки `SKYNET-QYZYLORDA`). При тестировании необходимо проверять, к какому экземпляру обращаются тесты, и запускать тестовый сервер на изолированном порту (например `8001` / `5174`), не ломая чужие процессы.
- **SQLite база данных**: существующий файл `backend/skynet_qyzylorda.db` содержит таблицы старой схемы; при добавлении таблиц `routes` и `road_closures` через `Base.metadata.create_all` новые таблицы создадутся безопасно, а если добавляются колонки в существующие таблицы — нужна аккуратная `ALTER TABLE` проверка при старте (`init_db()`).
- **Внешние API (Groq / OSRM / OSM tiles)**: в оффлайн/демо-сети внешние сервисы могут быть недоступны — все сценарии должны на 100% работать на локальном `road_graph` и `fallback`-классификаторе с честной маркировкой.
- **Гонка в Guided Demo**: автоматический `road_block` в сценарии `fire_residential` (`at_sec: 40`) и ручной вызов `closeRoad` при 30% пути — необходимо синхронизировать, чтобы перекрытие происходило гарантированно 1 раз и визуально отображалось.
