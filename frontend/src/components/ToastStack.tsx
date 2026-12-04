import { useApp } from "../store";

const KIND_STYLES: Record<string, string> = {
  info: "border-cyan-500/50 bg-cyan-500/10 text-cyan-200",
  ok: "border-emerald-500/50 bg-emerald-500/10 text-emerald-200",
  warn: "border-amber-500/50 bg-amber-500/10 text-amber-200",
  critical: "border-red-500/50 bg-red-500/10 text-red-200",
};

export default function ToastStack() {
  const { toasts } = useApp();
  return (
    <div className="fixed bottom-3 right-3 z-[1200] flex flex-col gap-1.5 w-80 pointer-events-none">
      {toasts.map((t) => (
        <div key={t.id} className={`skn-toast px-3 py-2 rounded border text-[11px] shadow-lg ${KIND_STYLES[t.kind]}`}>
          {t.text}
        </div>
      ))}
    </div>
  );
}
