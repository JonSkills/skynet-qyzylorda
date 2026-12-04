// Tiny pub/sub bus so the guided-demo orchestrator can react to WS events
// without importing the store (avoids a circular dependency).
type Listener = (type: string, data: any) => void;

const listeners = new Set<Listener>();

export function onWsEvent(l: Listener): () => void {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
}

export function emitWsEvent(type: string, data: any) {
  listeners.forEach((l) => {
    try {
      l(type, data);
    } catch {
      /* listener errors must not break the store */
    }
  });
}
