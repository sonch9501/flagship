import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Glass } from "./Glass";
import { Icon } from "./Icon";

export function Button({ children, variant = "glass", size = "md", icon, ...rest }:
  { children?: ReactNode; variant?: "glass" | "prominent" | "plain" | "destructive"; size?: "sm" | "md" | "lg"; icon?: string } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const content = <>{icon && <Icon name={icon} size={size === "lg" ? 18 : 15} />}{children && <span>{children}</span>}</>;
  if (variant === "glass") {
    return <Glass as="button" type="button" radius={999} variant="thin" interactive className={`btn btn--glass btn--${size}`} {...rest}>{content}</Glass>;
  }
  return <button type="button" className={`btn btn--${variant} btn--${size}`} {...rest}>{content}</button>;
}

export function Switch({ checked, onChange, disabled, label }: { checked: boolean; onChange: (v: boolean) => void; disabled?: boolean; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled}
      className={`switch${checked ? " is-on" : ""}`} onClick={() => onChange(!checked)}>
      <span className="switch__knob" />
    </button>
  );
}

/** Segmented control with a glass thumb that slides on a spring and swells into a lens while pressed. */
export function Segmented<T extends string>({ value, options, onChange, disabled, size = "md", label }:
  { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; disabled?: boolean; size?: "sm" | "md"; label: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ x: number; w: number } | null>(null);
  const [pressed, setPressed] = useState(false);
  useLayoutEffect(() => {
    const measure = () => {
      const root = ref.current; if (!root) return;
      const el = root.querySelector<HTMLElement>(`[data-v="${CSS.escape(value)}"]`);
      if (el) setThumb({ x: el.offsetLeft, w: el.offsetWidth });
    };
    measure();
    const ro = new ResizeObserver(measure); if (ref.current) ro.observe(ref.current);
    return () => ro.disconnect();
  }, [value, options.length]);
  return (
    <div ref={ref} role="radiogroup" aria-label={label} className={`seg seg--${size}${disabled ? " is-disabled" : ""}`}
      onPointerDown={() => setPressed(true)} onPointerUp={() => setPressed(false)} onPointerLeave={() => setPressed(false)}>
      {thumb && <span className={`seg__thumb${pressed ? " is-pressed" : ""}`} style={{ transform: `translateX(${thumb.x}px)`, width: thumb.w }} />}
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === value} data-v={o.value}
          disabled={disabled} className={`seg__opt${o.value === value ? " is-active" : ""}`} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Slider({ value, min, max, step = 1, onCommit, disabled, label, suffix = "" }:
  { value: number; min: number; max: number; step?: number; onCommit: (v: number) => void; disabled?: boolean; label: string; suffix?: string }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const pct = ((v - min) / (max - min)) * 100;
  return (
    <div className="slider">
      <input type="range" min={min} max={max} step={step} value={v} disabled={disabled} aria-label={label}
        style={{ ["--pct" as any]: pct + "%" }}
        onChange={(e) => setV(Number(e.target.value))}
        onPointerUp={() => v !== value && onCommit(v)} onKeyUp={() => v !== value && onCommit(v)} />
      <span className="slider__value mono">{Number.isInteger(step) ? v : v.toFixed(2)}{suffix}</span>
    </div>
  );
}

export function Select({ value, options, onChange, disabled, label }:
  { value: string; options: { value: string; label: string }[]; onChange: (v: string) => void; disabled?: boolean; label: string }) {
  return (
    <label className={`select${disabled ? " is-disabled" : ""}`}>
      <span className="visually-hidden">{label}</span>
      <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
      <Icon name="chevronDown" size={13} stroke={2} />
    </label>
  );
}

export function TextField({ label, hint, error, ...rest }: { label: string; hint?: string; error?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className={`field${error ? " has-error" : ""}`}>
      <span className="field__label">{label}</span>
      <input className="field__input" {...rest} />
      {(error || hint) && <span className="field__hint">{error || hint}</span>}
    </label>
  );
}

export function Badge({ children, tone = "neutral", icon }: { children: ReactNode; tone?: "neutral" | "accent" | "ok" | "warn" | "err"; icon?: string }) {
  return <span className={`badge badge--${tone}`}>{icon && <Icon name={icon} size={11} stroke={2} />}{children}</span>;
}

export function StatusDot({ status }: { status: string }) {
  return <span className={`dot dot--${status}`} aria-hidden="true" />;
}

export function Spinner() {
  return <span className="spinner" role="progressbar" aria-label="loading" />;
}

/** Modal sheet. Glass panel rises on a spring; Esc and backdrop click dismiss. */
export function Sheet({ open, onClose, children, width = 480, label }: { open: boolean; onClose: () => void; children: ReactNode; width?: number; label: string }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return createPortal(
    <div className="sheet-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <Glass role="dialog" aria-modal="true" aria-label={label} radius={28} className="sheet" style={{ width }}>
        {children}
      </Glass>
    </div>, document.body);
}

export type ToastMsg = { id: number; text: string; tone?: "ok" | "warn" | "err"; sub?: string };
export function Toasts({ items }: { items: ToastMsg[] }) {
  return createPortal(
    <div className="toasts" aria-live="polite">
      {items.map((t) => (
        <Glass key={t.id} radius={999} variant="thin" className={`toast toast--${t.tone ?? "ok"}`}>
          <Icon name={t.tone === "err" ? "warn" : t.tone === "warn" ? "info" : "check"} size={15} stroke={2} />
          <span>{t.text}{t.sub && <small>{t.sub}</small>}</span>
        </Glass>
      ))}
    </div>, document.body);
}
