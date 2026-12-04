import { useEffect, useMemo, useRef, useState } from "react";
import { GeoJSON, MapContainer, Marker, Polyline, Popup, TileLayer, useMap, useMapEvents } from "react-leaflet";
import L from "leaflet";
import type { GeoJsonObject } from "geojson";
import { Crosshair, Layers } from "lucide-react";
import { selectIncident, setPickedPoint, useApp } from "../store";
import { CATEGORY_META, PRIORITY_META, SERVICE_META, STATUS_META } from "../types";
import type { Category, IncidentOut, Service, UnitOut } from "../types";

const CENTER: [number, number] = [44.805, 65.779];
const ZOOM = 13;

// Demo city extent (from backend/app/data/city_objects.geojson) — used to fit
// the view so the city fills the map at any container size.
const CITY_BOUNDS: [number, number][] = [
  [44.752, 65.645],
  [44.858, 65.912],
];

const fc = (features: unknown[]): GeoJsonObject => ({ type: "FeatureCollection", features } as unknown as GeoJsonObject);

function incidentIcon(cat: Category, resolved: boolean, selected: boolean) {
  const color = resolved ? "#64748b" : CATEGORY_META[cat]?.color ?? "#64748b";
  const size = selected ? 26 : 18;
  return L.divIcon({
    className: "",
    html: `<div class="skn-incident-marker" style="width:${size}px;height:${size}px">
      <div class="ring" style="border-color:${color}"></div>
      <div class="core" style="background:${color};${selected ? "box-shadow:0 0 0 3px rgba(255,255,255,.35)" : ""}"></div>
    </div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

function unitIcon(u: UnitOut) {
  const meta = SERVICE_META[u.type as Service] ?? SERVICE_META.police;
  const border = u.status === "available" ? "#22c55e" : u.status === "en_route" ? "#f59e0b" : "#ef4444";
  return L.divIcon({
    className: "",
    html: `<div class="skn-unit-marker" style="background:${meta.color};border-color:${border};${u.status === "on_scene" ? "animation:skn-blink 1s infinite" : ""}">${meta.abbr}</div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  });
}

function facilityIcon(kind: string) {
  const map: Record<string, [string, string]> = {
    hospital: ["🏥", "#059669"],
    fire_station: ["🚒", "#dc2626"],
    police_station: ["👮", "#2563eb"],
    rescue_base: ["🛟", "#d97706"],
    infrastructure: ["🏢", "#64748b"],
  };
  const [glyph, color] = map[kind] ?? ["📍", "#64748b"];
  return L.divIcon({
    className: "",
    html: `<div style="width:24px;height:24px;border-radius:6px;background:rgba(10,17,31,.85);border:1px solid ${color};display:flex;align-items:center;justify-content:center;font-size:13px">${glyph}</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

function bridgeIcon() {
  return L.divIcon({
    className: "",
    html: `<div style="width:18px;height:18px;border-radius:50%;background:#0d1526;border:2px solid #38bdf8;display:flex;align-items:center;justify-content:center;font-size:10px">🌉</div>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  });
}

function closureIcon() {
  return L.divIcon({
    className: "",
    html: `<div class="skn-closure-marker" style="width:22px;height:22px;border-radius:50%;background:rgba(127,29,29,.9);border:2px solid #ef4444;display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:12px">✕</div>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function FlyToSelected() {
  const map = useMap();
  const { selectedIncidentId, incidents } = useApp();
  useEffect(() => {
    const inc = incidents.find((i) => i.id === selectedIncidentId);
    if (inc && inc.latitude != null && inc.longitude != null) {
      map.flyTo([inc.latitude, inc.longitude], Math.max(map.getZoom(), 15), { duration: 0.6 });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIncidentId]);
  return null;
}

function PickHandler() {
  const { pickMode } = useApp();
  useMapEvents({
    click(e) {
      if (pickMode) setPickedPoint([e.latlng.lat, e.latlng.lng]);
    },
  });
  return null;
}

// Leaflet does not reflow when its container resizes (panel collapse / responsive layout).
// Force invalidateSize on resize so tiles & overlays stay aligned.
function ResizeHandler({ onStuck }: { onStuck?: () => void }) {
  const map = useMap();
  const stuckRef = useRef(onStuck);
  stuckRef.current = onStuck;
  useEffect(() => {
    const el = map.getContainer();
    if (!el) return;
    // Leaflet must be re-validated several times after mount: flex layouts,
    // panel toggles and window resizes all change the container size late.
    const timers = [80, 300, 800, 1600].map((ms) => window.setTimeout(() => map.invalidateSize(), ms));
    // Watchdog: if the map is still 0-sized a few seconds after mount, the
    // container was collapsed at init — force a clean remount via key.
    const watchdog = window.setTimeout(() => {
      const s = map.getSize();
      if (s.x < 50 || s.y < 50) stuckRef.current?.();
    }, 3500);
    const onWin = () => map.invalidateSize();
    window.addEventListener("resize", onWin);
    const ro = new ResizeObserver(() => map.invalidateSize());
    ro.observe(el);
    return () => {
      timers.forEach((t) => window.clearTimeout(t));
      window.clearTimeout(watchdog);
      window.removeEventListener("resize", onWin);
      ro.disconnect();
    };
  }, [map]);
  return null;
}

// Fit the city to the container once the map is alive (aspect-ratio aware).
function FitCity() {
  const map = useMap();
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    const t = window.setTimeout(() => {
      done.current = true;
      map.fitBounds(L.latLngBounds(CITY_BOUNDS), { padding: [12, 12] });
    }, 80);
    return () => window.clearTimeout(t);
  }, [map]);
  return null;
}

// Measure the map wrapper; only mount Leaflet once it has a real size.
// Mounting into a 0-sized container is the classic cause of a "black map".
function useMapBoxReady() {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const w = el.clientWidth;
      const h = el.clientHeight;
      setSize((s) => (s.w === w && s.h === h ? s : { w, h }));
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return { ref, size, ready: size.w >= 50 && size.h >= 50 };
}

function PickedMarker() {
  const { pickedPoint } = useApp();
  if (!pickedPoint) return null;
  const icon = L.divIcon({
    className: "",
    html: `<div style="width:16px;height:16px;border-radius:50%;background:#22d3ee;border:3px solid #fff;box-shadow:0 0 10px #22d3ee"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8],
  });
  return <Marker position={pickedPoint} icon={icon}><Popup>Точка для происшествия (DEMO)</Popup></Marker>;
}

export default function CityMap() {
  const { map, incidents, units, selectedIncidentId, pickMode, pickedPoint, closures, routeOptions, selectedRouteLabel } = useApp();
  const [layersOpen, setLayersOpen] = useState(false);
  const { ref: boxRef, ready } = useMapBoxReady();
  const [mapKey, setMapKey] = useState(0);
  const bumpMap = useMemo(() => () => setMapKey((k) => k + 1), []);
  const [vis, setVis] = useState({
    incidents: true,
    units: true,
    hospitals: true,
    fire: true,
    police: true,
    rescue: true,
    infrastructure: true,
    roads: true,
    water: true,
    districts: true,
    bridges: true,
    routes: true,
    closures: true,
    routeOpts: true,
  });
  const toggle = (k: keyof typeof vis) => setVis((v) => ({ ...v, [k]: !v[k] }));

  const layers = useMemo(() => {
    const feats = map?.geojson?.features ?? [];
    return {
      roads: feats.filter((f) => f.properties.layer === "roads"),
      water: feats.filter((f) => f.properties.layer === "water"),
      districts: feats.filter((f) => f.properties.layer === "districts"),
      objects: feats.filter((f) => f.properties.layer === "objects"),
      bridges: feats.filter((f) => f.properties.layer === "bridges"),
    };
  }, [map]);

  const visibleObjects = useMemo(
    () =>
      layers.objects.filter((f) => {
        switch (f.properties.kind) {
          case "hospital":
            return vis.hospitals;
          case "fire_station":
            return vis.fire;
          case "police_station":
            return vis.police;
          case "rescue_base":
            return vis.rescue;
          default:
            return vis.infrastructure;
        }
      }),
    [layers.objects, vis]
  );

  const activeRoutes = useMemo(() => {
    const out: { key: string; positions: [number, number][]; color: string; unitName: string }[] = [];
    for (const inc of incidents) {
      if (inc.status === "resolved") continue;
      for (const d of inc.dispatches) {
        if (d.status !== "en_route" || !d.route_points?.length) continue;
        const unit = units.find((u) => u.id === d.unit_id);
        out.push({
          key: `r${d.id}`,
          positions: d.route_points as [number, number][],
          color: unit ? SERVICE_META[unit.type as Service]?.color ?? "#3b82f6" : "#3b82f6",
          unitName: unit?.name ?? `unit#${d.unit_id}`,
        });
      }
    }
    return out;
  }, [incidents, units]);

  const showDistricts = true; // districts always on (context)

  // route options overlay (Route A/B/C) for the selected incident
  const showOpts =
    vis.routeOpts &&
    routeOptions &&
    selectedIncidentId != null &&
    routeOptions.incident_id === selectedIncidentId;

  return (
    <div ref={boxRef} className={`relative rounded border border-cc-border overflow-hidden bg-[#070d18] w-full h-full min-h-[220px] ${pickMode ? "cursor-crosshair" : ""}`}>
      {ready ? (
        <MapContainer key={mapKey} center={CENTER} zoom={ZOOM} className="absolute inset-0" zoomControl={true} attributionControl={true}>
          <TileLayer
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            className="skynet-dark-tiles"
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | DEMO'
          />

        {vis.districts && (
          <GeoJSON
            data={fc(layers.districts)}
            style={() => ({ color: "#1c2a44", weight: 1, fillColor: "#3b82f6", fillOpacity: 0.04 })}
          />
        )}
        {vis.roads && (
          <GeoJSON
            data={fc(layers.roads)}
            style={(f: any) => ({
              color: f?.properties?.kind === "main_avenue" ? "#3b6ea5" : "#27466e",
              weight: f?.properties?.kind === "main_avenue" ? 3 : 1.8,
              opacity: 0.75,
            })}
          />
        )}
        {vis.water && (
          <GeoJSON
            data={fc(layers.water)}
            style={() => ({ color: "#0e7490", weight: 14, opacity: 0.45, lineCap: "round" })}
          />
        )}

        {visibleObjects.map((f, i) => {
          const [lng, lat] = f.geometry.coordinates as [number, number];
          return (
            <Marker key={`obj${i}`} position={[lat, lng]} icon={facilityIcon(f.properties.kind)}>
              <Popup>
                <b>{f.properties.name}</b>
                <br />
                <span style={{ color: "#94a3b8" }}>{f.properties.kind}</span>
              </Popup>
            </Marker>
          );
        })}
        {vis.bridges &&
          layers.bridges.map((f, i) => {
            const [lng, lat] = f.geometry.coordinates as [number, number];
            return (
              <Marker key={`br${i}`} position={[lat, lng]} icon={bridgeIcon()}>
                <Popup>{f.properties.name}</Popup>
              </Marker>
            );
          })}

        {vis.routes &&
          activeRoutes.map((r) => (
            <Polyline
              key={r.key}
              positions={r.positions}
              pathOptions={{ color: r.color, weight: 3, opacity: 0.9, dashArray: "8 8" }}
            />
          ))}

        {/* Route A/B/C comparison (SMART ROUTING) */}
        {showOpts &&
          routeOptions.options.map((o) => {
            const selected = selectedRouteLabel === o.label;
            return (
              <Polyline
                key={`opt${o.label}`}
                positions={o.points}
                pathOptions={
                  selected
                    ? { color: "#22d3ee", weight: 4, opacity: 0.95, dashArray: undefined }
                    : { color: o.recommended ? "#67e8f9" : "#475569", weight: 2, opacity: o.recommended ? 0.75 : 0.5, dashArray: "4 8" }
                }
              />
            );
          })}

        {/* DEMO road closures */}
        {vis.closures &&
          closures.map((c) => (
            <span key={`cl${c.id}`}>
              {c.geo.map((seg, i) => (
                <Polyline
                  key={`${c.id}-${i}`}
                  positions={seg}
                  pathOptions={{ color: "#ef4444", weight: 7, opacity: 0.85, lineCap: "round" }}
                />
              ))}
              <Marker position={c.point} icon={closureIcon()} zIndexOffset={800}>
                <Popup>
                  <b style={{ color: "#fca5a5" }}>{c.id} · ПЕРЕКРЫТИЕ (DEMO)</b>
                  <br />
                  {c.message}
                  <br />
                  <span style={{ color: "#94a3b8" }}>источник: {c.source} · t={c.created_at_clock}с</span>
                </Popup>
              </Marker>
            </span>
          ))}

        {vis.incidents &&
          incidents
          .filter((i) => i.latitude != null && i.longitude != null)
          .map((inc: IncidentOut) => (
            <Marker
              key={`inc${inc.id}`}
              position={[inc.latitude!, inc.longitude!]}
              icon={incidentIcon(inc.category, inc.status === "resolved", inc.id === selectedIncidentId)}
              eventHandlers={{ click: () => selectIncident(inc.id) }}
            >
              <Popup>
                <b>
                  #{inc.id} {CATEGORY_META[inc.category]?.icon} {CATEGORY_META[inc.category]?.label}
                </b>
                <br />
                <span style={{ color: PRIORITY_META[inc.priority]?.color }}>{PRIORITY_META[inc.priority]?.label}</span>
                · {STATUS_META[inc.status]?.label ?? inc.status}
                <br />
                {inc.summary || inc.description.slice(0, 90)}
                {inc.location_text ? (
                  <>
                    <br />
                    📍 {inc.location_text}
                  </>
                ) : null}
              </Popup>
            </Marker>
          ))}

        {vis.units &&
          units.map((u) => (
          <Marker key={`u${u.id}`} position={[u.latitude, u.longitude]} icon={unitIcon(u)} zIndexOffset={u.status === "on_scene" ? 500 : 0}>
            <Popup>
              <b>{u.name}</b>
              <br />
              {SERVICE_META[u.type as Service]?.label} · <span style={{ color: STATUS_META[u.status]?.color }}>{STATUS_META[u.status]?.label ?? u.status}</span>
              <br />
              {u.status === "available" ? `База: ${u.base_latitude.toFixed(4)}, ${u.base_longitude.toFixed(4)}` : `Инцидент #${u.current_incident_id}`}
            </Popup>
          </Marker>
        ))}

        <PickedMarker />
        <FlyToSelected />
        <PickHandler />
        <ResizeHandler onStuck={bumpMap} />
        <FitCity />
        </MapContainer>
      ) : (
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="text-[11px] text-slate-500">Инициализация карты…</div>
        </div>
      )}

      {/* layer toggles (hidden by default) */}
      <div className="absolute top-2 right-2 z-[1000]">
        <button
          onClick={() => setLayersOpen((v) => !v)}
          className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded border text-[10px] font-bold ${
            layersOpen
              ? "bg-cyan-500/20 border-cyan-500/60 text-cyan-200"
              : "bg-cc-panel/90 border-cc-border text-slate-400 hover:text-cyan-300"
          }`}
        >
          <Layers size={12} /> Слои
        </button>
        {layersOpen && (
          <div className="mt-1 bg-cc-panel/95 border border-cc-border rounded px-2.5 py-2 text-[10px] w-44">
            <div className="grid grid-cols-2 gap-x-2">
              <LayerCheckbox label="Инциденты" checked={vis.incidents} onChange={() => toggle("incidents")} />
              <LayerCheckbox label="Бригады" checked={vis.units} onChange={() => toggle("units")} />
              <LayerCheckbox label="Больницы" checked={vis.hospitals} onChange={() => toggle("hospitals")} />
              <LayerCheckbox label="Пожарные" checked={vis.fire} onChange={() => toggle("fire")} />
              <LayerCheckbox label="Полиция" checked={vis.police} onChange={() => toggle("police")} />
              <LayerCheckbox label="Спасатели" checked={vis.rescue} onChange={() => toggle("rescue")} />
              <LayerCheckbox label="Улицы" checked={vis.roads} onChange={() => toggle("roads")} />
              <LayerCheckbox label="Река" checked={vis.water} onChange={() => toggle("water")} />
              <LayerCheckbox label="Районы" checked={vis.districts} onChange={() => toggle("districts")} />
              <LayerCheckbox label="Мосты" checked={vis.bridges} onChange={() => toggle("bridges")} />
              <LayerCheckbox label="Объекты" checked={vis.infrastructure} onChange={() => toggle("infrastructure")} />
              <LayerCheckbox label="Маршруты" checked={vis.routes} onChange={() => toggle("routes")} />
              <LayerCheckbox label="Перекрытия" checked={vis.closures} onChange={() => toggle("closures")} />
              <LayerCheckbox label="Варианты маршрута" checked={vis.routeOpts} onChange={() => toggle("routeOpts")} />
            </div>
            <div className="mt-1.5 pt-1.5 border-t border-cc-border text-[9px] text-slate-500">
              DEMO-геометрия · не для навигации
            </div>
          </div>
        )}
      </div>

      {pickMode && (
        <div className="absolute top-2 left-1/2 -translate-x-1/2 z-[1000] bg-cyan-500/15 border border-cyan-500/50 text-cyan-200 text-[11px] px-3 py-1.5 rounded flex items-center gap-2">
          <Crosshair size={13} className="skn-blink" /> Кликните на карте, чтобы отметить место происшествия
        </div>
      )}
      {!pickMode && pickedPoint && (
        <div className="absolute top-2 left-2 z-[1000] bg-cc-panel/90 border border-cc-border text-[10px] text-slate-300 px-2 py-1 rounded">
          Точка: {pickedPoint[0].toFixed(4)}, {pickedPoint[1].toFixed(4)} <span className="text-cyan-400">(DEMO)</span>
        </div>
      )}
      {closures.length > 0 && (
        <div className="absolute top-10 left-2 z-[1000] bg-red-950/90 border border-red-500/60 text-red-300 text-[10px] px-2 py-1 rounded flex items-center gap-1.5 skn-blink">
          <span className="w-1.5 h-1.5 rounded-full bg-red-500" />
          ПЕРЕКРЫТИЙ ДОРОГ: {closures.length} (DEMO)
        </div>
      )}
      <div className="absolute bottom-6 left-2 z-[1000] bg-cc-panel/80 border border-cc-border text-[9px] text-slate-500 px-2 py-1 rounded max-w-[46%] hidden md:block">
        SKYNET QYZYLORDA · цифровой двойник Кызылорды · DEMO MODE — SIMULATED DATA
      </div>
    </div>
  );
}

function LayerCheckbox({ label, checked, onChange }: { label: string; checked: boolean; onChange: () => void }) {
  return (
    <label className="flex items-center gap-1.5 py-0.5 text-slate-300 cursor-pointer hover:text-white">
      <input type="checkbox" checked={checked} onChange={onChange} className="accent-cyan-500" />
      {label}
    </label>
  );
}
