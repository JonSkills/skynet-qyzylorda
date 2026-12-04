# SKYNET QYZYLORDA — АУДИТ СУЩЕСТВУЮЩЕЙ СБОРКИ (V2.0)

Дата: 2026-12-05 · git baseline: `db5deb0`

## 1. Что уже работает (СОХРАНИТЬ)

**Backend (FastAPI + SQLAlchemy + SQLite + WebSocket):**
- 6 сервисов: `ai_engine` (Groq + локальный fallback, RU/KK), `dispatch_engine`,
  `gis_engine`, `road_graph`, `simulation_engine` (тик-цикл 0.5с, скорость ×1/×2/×4,
  пауза), `scenario_engine` (+ `caller_engine`, `economy`).
- API: calls (входящие, диалог, analyze, ignore), incidents (create, recommend,
  dispatch, dispatch-all, cancel, resolve, reports), units (recall), simulation
  (state/pause/resume/stop/speed/reset/sync), scenarios (list/start), shift,
  analytics, demo/reset, map, health (`ai_engine`, `demo_mode`).
- **Маршрутизация — НАСТОЯЩАЯ**: Dijkstra по графу дорожной сети (191 улица +
  3 проспекта + 2 моста, пересечения вычисляются аналитически, ~1000+ узлов),
  snap точки к дороге (узлы + виртуальные узлы на сегментах), упрощение ломаной.
  Приоритет: OSRM (опционально) → road_graph → прямая линия (fallback, метится).
- **Движение — НАСТОЯЩЕЕ**: интерполяция позиции по геометрии маршрута
  (`position_along`), скорость каждой единицы, ETA, прогресс, прибытие по радиусу.
- Сценарии: `fire_residential` (caller_update на 25с), `traffic_accident`
  (road_block на 20с), `flood_road` (note на 15с), `multiple_incidents` (3 вызова).
- 8 демо-единиц (2 fire, 3 ambulance, 2 police, 1 rescue), скорости 40–60 км/ч.
- Экономика: сводка смены, отчёты, штрафы, репутация, «проигнорировать вызов».

**Frontend (React + TS + Vite + Tailwind + Leaflet):**
- Command-center дашборд: TopBar, IncomingCalls, IncidentList, CallerDialog,
  AIAnalysis, DispatchPanel (рекомендации + назначение), UnitList, EventTimeline,
  SimulationControls (start/pause/resume/reset/speed), ShiftSummary,
  MissionResultModal, Tutorial, ToastStack, HelpModal.
- Карта: OSM-тайлы + тёмный фильтр (без ключей), fitBounds по городу, guard от
  0-размера, слои (дороги/водоём/районы/объекты/маршруты/единицы), выбор точки,
  маркеры, попапы.
- WS-события обрабатываются в store + polling-fallback 3с.

## 2. Что работает частично / слабые места (ИСПРАВИТЬ)

1. **road_block — псевдо-перестроение**: флаг `blocked` не исключает сегмент из
   графа (маршрут фактически тот же), метод неверно подписывается
   `straight_demo_detour`, на карте перекрытие не видно, событие приходит как
   `dynamic_event/road_block` вместо отдельного `route_recalculated`.
2. Нет режимов маршрута (FASTEST/SHORTEST/OPTIMAL) и альтернативных маршрутов.
3. Нет выбора/сравнения маршрутов диспетчером (Route A/B/C).
4. Нет объектов «перекрытия» (closure): нет реестра, слоя, API.
5. TopBar: нет статусов SYSTEM / ROUTING (есть только SIM + AI + связь).
6. ETA не подписан как симуляционный.

## 3. Что отсутствует (ДОБАВИТЬ, P0)

1. Стартовый экран (landing): SKYNET QYZYLORDA, ENTER COMMAND CENTER,
   START LIVE DEMO, статусы системы.
2. Guided Demo: один сценарий одной кнопкой (пожар → AI → dispatch → маршрут по
   дорогам → движение → перекрытие → перестроение → прибытие → результат),
   с подписями шагов, STOP / RESTART.
3. Route recalculation demo как отдельный сценарий.
4. Визуализация перекрытий на карте (слой Road Closures).

## 4. Соответствие требованиям V2.0

- Категории: в системе fire/medical/police/rescue/hazard/traffic/flood/other —
  надмножество списка из ТЗ (accident≈traffic, crime≈police, infrastructure≈
  hazard). Сохраняются: на них завязаны промпты AI и экономика.
- Языки RU/KK — есть.
- WebSocket + polling — есть.
- Fallback AI (Groq→локальный) — есть, метится в /api/health.
- Fallback маршрутизации (OSRM→граф→прямая) — есть, метится в route_method.
- DEMO-маркировка данных — есть (адреса «(DEMO)», demo_mode в health).

## 5. Решение по архитектуре

- Backend: не переписывать. Расширить `road_graph.py` (скорости по классам дорог,
  режимы, альтернативы, перекрытия рёбер), `gis_engine.build_route` (mode,
  blocked), `simulation_engine` (реестр перекрытий, реальное перестроение,
  события road_closure / route_recalculated), новые API:
  `GET /api/simulation/closures`, `POST /api/simulation/close-road`,
  `GET /api/incidents/{id}/route-options?unit_id=`, `POST /api/dispatches/{id}/select-route`.
  Миграции БД не требуются (алтернативы считаются на лету).
- Frontend: сохранить все компоненты, добавить Landing, GuidedDemo,
  RoutePanel (в DispatchPanel), слой перекрытий, статусы в TopBar.
