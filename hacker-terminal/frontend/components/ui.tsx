import type { ButtonHTMLAttributes, ReactNode } from "react";

export function Card({
  title,
  actions,
  children,
  className = "",
}: {
  title?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-edge bg-panel/80 backdrop-blur ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-edge px-4 py-2.5">
          {title && <h2 className="text-xs font-semibold tracking-[0.18em] text-neon/90 uppercase">{title}</h2>}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export type Tone = "neutral" | "green" | "amber" | "red" | "blue";

const TONES: Record<Tone, string> = {
  neutral: "border-zinc-700 bg-zinc-900 text-zinc-300",
  green: "border-emerald-800 bg-emerald-950 text-emerald-300",
  amber: "border-amber-800 bg-amber-950 text-amber-300",
  red: "border-red-900 bg-red-950 text-red-300",
  blue: "border-sky-800 bg-sky-950 text-sky-300",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[11px] ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export function statusTone(status: string): Tone {
  switch (status) {
    case "succeeded":
      return "green";
    case "running":
    case "queued":
      return "blue";
    case "cancelled":
    case "timed_out":
      return "amber";
    case "failed":
      return "red";
    default:
      return "neutral";
  }
}

type Variant = "primary" | "ghost" | "danger";

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  const variants: Record<Variant, string> = {
    primary: "bg-neon text-black hover:brightness-110 shadow-[0_0_20px_-6px_rgba(61,255,110,.7)]",
    ghost: "border border-edge text-zinc-300 hover:border-neon/50 hover:text-neon",
    danger: "border border-red-900 text-red-300 hover:bg-red-950",
  };
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${variants[variant]} ${className}`}
      {...props}
    />
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: ReactNode;
  disabled?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-3 select-none">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative h-6 w-11 rounded-full border transition disabled:opacity-40 ${
          checked ? "border-neon bg-neon/30" : "border-zinc-700 bg-zinc-900"
        }`}
      >
        <span
          className={`absolute top-0.5 rounded-full transition-all ${checked ? "bg-neon" : "bg-zinc-500"}`}
          style={{ width: 18, height: 18, left: checked ? 22 : 2 }}
        />
      </button>
      <span className="text-sm text-zinc-200">{label}</span>
    </label>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs font-medium tracking-wide text-zinc-400 uppercase">{label}</span>
      {children}
      {hint && <span className="block text-xs text-zinc-500">{hint}</span>}
    </label>
  );
}

export const inputClass =
  "w-full rounded-md border border-edge bg-black/60 px-3 py-2 font-mono text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-neon/60 focus:outline-none focus:ring-1 focus:ring-neon/40";
