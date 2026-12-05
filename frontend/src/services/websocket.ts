import { api } from "./api";
import { handleWsEvent, pushToast, setConnected } from "../store";

let ws: WebSocket | null = null;
let pollTimer: number | null = null;
let reconnectTimer: number | null = null;
let manualClose = false;

function wsUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/ws/events`;
}

function scheduleReconnect() {
  if (manualClose || reconnectTimer !== null) return;
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = null;
    connect();
  }, 1500);
}

function startPolling() {
  if (pollTimer !== null) return;
  if (import.meta.env.DEV) {
    pushToast("warn", "WebSocket недоступен — включён резервный режим опроса (polling 3s)");
  }
  pollTimer = window.setInterval(async () => {
    try {
      const sync = await api.sim.sync();
      handleWsEvent({ type: "sync", data: sync });
    } catch {
      /* backend offline — ignore */
    }
  }, 3000);
}

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer);
    pollTimer = null;
  }
}

/**
 * Race-safe connect: только самый свежий сокет управляет состоянием.
 * Быстрые connect/close/connect (например, при dev-перерендерах)
 * не ломают фолбэк и не создают «призрачные» polling-таймеры.
 */
export function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  manualClose = false;

  let sock: WebSocket;
  try {
    sock = new WebSocket(wsUrl());
  } catch {
    startPolling();
    return;
  }
  ws = sock;

  sock.onopen = () => {
    if (ws !== sock) return;
    stopPolling();
    setConnected(true);
  };
  sock.onerror = () => {
    try {
      sock.close();
    } catch {
      /* ignore */
    }
  };
  sock.onclose = () => {
    if (ws !== sock) return; // старый сокет — не трогаем состояние
    setConnected(false);
    ws = null;
    startPolling();
    if (!manualClose) scheduleReconnect();
  };
  sock.onmessage = (ev) => {
    if (ws !== sock) return;
    try {
      handleWsEvent(JSON.parse(ev.data as string) as { type: string; data?: unknown });
    } catch {
      /* ignore malformed */
    }
  };
}

export function disconnect() {
  manualClose = true;
  if (reconnectTimer !== null) {
    window.clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  if (ws) {
    ws.onclose = null;
    ws.onerror = null;
    ws.onmessage = null;
    ws.onopen = null;
    try {
      ws.close();
    } catch {
      /* ignore */
    }
    ws = null;
  }
  stopPolling();
}
