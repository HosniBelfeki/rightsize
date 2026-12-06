import { cn } from "@/lib/utils";

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  disabled,
  label,
}: {
  value: T;
  options: { value: T; label: string; hint?: string }[];
  onChange: (v: T) => void;
  disabled?: boolean;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex border border-ink rounded-xs">
      {options.map((o, i) => {
        const active = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={active}
            title={o.hint}
            disabled={disabled}
            onClick={() => onChange(o.value)}
            className={cn(
              "h-9 px-4 text-sm font-medium transition-colors cursor-pointer disabled:cursor-not-allowed",
              i > 0 && "border-l border-ink",
              active ? "bg-ink text-paper" : "text-ink hover:bg-paper-2",
              disabled && !active && "opacity-50",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
