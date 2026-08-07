import { ReactNode } from "react";

export function Panel({
  title,
  subtitle,
  icon,
  right,
  children,
  className = "",
}: {
  title: string;
  subtitle?: string;
  icon?: string;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`glass rounded-2xl border border-white/5 overflow-hidden flex flex-col ${className}`}>
      <header className="flex items-center justify-between gap-2 px-4 py-3 border-b border-white/5">
        <div className="flex items-center gap-2 min-w-0">
          {icon && <span className="text-sm">{icon}</span>}
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-onglass truncate">{title}</h3>
            {subtitle && <p className="text-[10px] text-gray-400 truncate">{subtitle}</p>}
          </div>
        </div>
        {right}
      </header>
      <div className="flex-1 p-4 min-h-0">{children}</div>
    </section>
  );
}

export function Stat({
  label,
  value,
  unit,
  accent = "text-primary",
}: {
  label: string;
  value: string | number;
  unit?: string;
  accent?: string;
}) {
  return (
    <div className="rounded-xl bg-subtle border border-subtle px-3 py-2.5 text-center">
      <div className="text-[10px] text-gray-400 uppercase tracking-wider truncate">{label}</div>
      <div className={`text-xl font-bold font-mono ${accent} truncate`}>
        {typeof value === "number" ? value.toLocaleString() : value}
        {unit && <span className="text-xs font-normal text-gray-400"> {unit}</span>}
      </div>
    </div>
  );
}

export function EmptyHint({ text }: { text: string }) {
  return (
    <div className="flex items-center justify-center h-full min-h-[80px]">
      <p className="text-xs text-gray-400">{text}</p>
    </div>
  );
}

export function formatTime(ts: number): string {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function intensityColor(v: number): string {
  if (v >= 0.9) return "rgba(0,212,170,0.95)";
  if (v >= 0.7) return "rgba(0,212,170,0.7)";
  if (v >= 0.5) return "rgba(34,211,238,0.55)";
  if (v >= 0.3) return "rgba(124,58,237,0.5)";
  if (v > 0) return "rgba(124,58,237,0.3)";
  return "rgba(255,255,255,0.06)";
}