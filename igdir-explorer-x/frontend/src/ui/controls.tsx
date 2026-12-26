import { type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, useId } from "react";
import { cx } from "@/lib/format";

type Variant = "primary" | "line" | "quiet" | "danger" | "amber";
type Size = "sm" | "md" | "lg";

const VARIANT: Record<Variant, string> = {
  primary: "bg-cyan text-void hover:bg-[#7cf2e5]",
  line: "border border-line-strong bg-white/[0.02] text-ink hover:border-cyan/70 hover:bg-cyan/[0.07]",
  quiet: "text-soft hover:bg-white/[0.06] hover:text-ink",
  danger: "bg-alert text-void hover:bg-[#ff8a82]",
  amber: "border border-amber/50 bg-amber/10 text-amber hover:bg-amber/20",
};
const SIZE: Record<Size, string> = {
  sm: "h-8 gap-1.5 px-2.5 text-[13px]",
  md: "h-9 gap-2 px-3.5 text-[13px]",
  lg: "h-12 gap-2 px-5 text-[15px]",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  busy?: boolean;
  icon?: ReactNode;
}

export function Button({ variant = "line", size = "md", busy, icon, className, children, disabled, type = "button", ...rest }: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={cx(
        "inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap rounded-[4px] font-medium transition-[background,color,border-color,transform,opacity] duration-150 active:translate-y-px disabled:pointer-events-none disabled:opacity-45",
        VARIANT[variant],
        SIZE[size],
        className,
      )}
      {...rest}
    >
      {busy ? <Spinner /> : icon}
      {children}
    </button>
  );
}

export function IconButton({ label, className, active, small, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; active?: boolean; small?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={active}
      className={cx(
        "grid shrink-0 place-items-center rounded-[4px] transition-colors duration-150 disabled:opacity-40",
        small ? "size-6" : "size-8",
        active ? "bg-cyan/15 text-cyan" : "text-soft hover:bg-white/[0.07] hover:text-ink",
        className,
      )}
      {...rest}
    />
  );
}

export const Spinner = ({ className }: { className?: string }) => (
  <svg viewBox="0 0 16 16" className={cx("size-4 animate-spin", className)} aria-hidden>
    <circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" strokeOpacity=".25" strokeWidth="1.8" />
    <path d="M14.2 8A6.2 6.2 0 0 0 8 1.8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
);

export interface Option<T extends string | number> {
  value: T;
  label: ReactNode;
  hint?: string;
  disabled?: boolean;
}

/** Birbirini dışlayan az sayıda seçenek için */
export function Segmented<T extends string | number>({ value, options, onChange, label, className, stretch }: { value: T; options: Option<T>[]; onChange: (v: T) => void; label: string; className?: string; stretch?: boolean }) {
  return (
    <div role="radiogroup" aria-label={label} className={cx("inline-flex max-w-full overflow-x-auto rounded-[5px] border border-line bg-void/60 p-0.5", stretch && "flex w-full", className)}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          disabled={o.disabled}
          title={o.hint}
          onClick={() => onChange(o.value)}
          className={cx(
            "h-7 whitespace-nowrap rounded-[3px] px-2.5 text-[12.5px] font-medium transition-colors duration-150 disabled:opacity-40",
            stretch && "flex-1",
            o.value === value ? "bg-cyan/[0.16] text-cyan" : "text-soft hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Switch({ checked, onChange, label, hint, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: ReactNode; hint?: ReactNode; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="group flex w-full items-center justify-between gap-3 py-1 text-left text-[13px] disabled:opacity-45"
    >
      <span className="min-w-0">
        <span className="text-ink">{label}</span>
        {hint && <span className="block text-[12px] leading-4 text-faint">{hint}</span>}
      </span>
      <span className={cx("relative h-[18px] w-8 shrink-0 rounded-full border transition-colors duration-200", checked ? "border-cyan bg-cyan/25" : "border-line-strong bg-void group-hover:border-soft")}>
        <span className={cx("absolute top-[2px] size-3 rounded-full transition-all duration-200", checked ? "left-[15px] bg-cyan" : "left-[2px] bg-soft")} />
      </span>
    </button>
  );
}

interface SliderProps {
  label: ReactNode;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
  onCommit?: (v: number) => void;
  display?: ReactNode;
  disabled?: boolean;
  hint?: ReactNode;
  accent?: string;
}

export function Slider({ label, value, min, max, step = 1, onChange, onCommit, display, disabled, hint, accent }: SliderProps) {
  const id = useId();
  const p = ((value - min) / (max - min)) * 100;
  return (
    <div className={cx(disabled && "opacity-45")}>
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="min-w-0 truncate text-[12.5px] text-soft">
          {label}
        </label>
        <output htmlFor={id} className="num shrink-0 text-[12.5px] font-medium text-ink">
          {display ?? value}
        </output>
      </div>
      <input
        id={id}
        type="range"
        className="slider mt-1"
        style={{ "--p": `${p}%`, ...(accent ? { "--accent": accent } : {}) } as React.CSSProperties}
        {...{ min, max, step, value, disabled }}
        onChange={(e) => onChange(Number(e.target.value))}
        onPointerUp={(e) => onCommit?.(Number(e.currentTarget.value))}
        onKeyUp={(e) => onCommit?.(Number(e.currentTarget.value))}
      />
      {hint && <p className="mt-0.5 text-[12px] leading-4 text-faint">{hint}</p>}
    </div>
  );
}

const FIELD = "h-9 w-full rounded-[4px] border border-line-strong bg-void/70 px-3 text-[13px] text-ink placeholder:text-faint transition-colors hover:border-soft/60 focus:border-cyan focus:outline-none disabled:opacity-50";

export function Field({ label, hint, className, unit, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; hint?: ReactNode; unit?: string }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-[12.5px] text-soft">
        {label}
      </label>
      <div className="relative">
        <input id={id} className={cx(FIELD, unit && "pr-9")} {...rest} />
        {unit && <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[12px] text-faint">{unit}</span>}
      </div>
      {hint && <p className="mt-1 text-[12px] leading-4 text-faint">{hint}</p>}
    </div>
  );
}

export function Select({ label, className, children, bare, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & { label: string; bare?: boolean }) {
  const id = useId();
  return (
    <div className={cx("relative", className)}>
      <label htmlFor={id} className={bare ? "sr-only" : "mb-1 block text-[12.5px] text-soft"}>
        {label}
      </label>
      <select id={id} className={cx(FIELD, "select cursor-pointer appearance-none truncate pr-8")} {...rest}>
        {children}
      </select>
    </div>
  );
}

export function Check({ checked, onChange, children, disabled }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode; disabled?: boolean }) {
  return (
    <label className={cx("group relative flex cursor-pointer items-start gap-2.5 text-[13px] leading-5", disabled && "pointer-events-none opacity-50")}>
      <input type="checkbox" className="peer sr-only" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className={cx("mt-0.5 grid size-4 shrink-0 place-items-center rounded-[3px] border transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-cyan", checked ? "border-cyan bg-cyan text-void" : "border-line-strong bg-void group-hover:border-soft")}>
        {checked && (
          <svg viewBox="0 0 12 12" className="size-3" aria-hidden>
            <path d="m2.5 6.3 2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
      </span>
      <span className="min-w-0">{children}</span>
    </label>
  );
}
