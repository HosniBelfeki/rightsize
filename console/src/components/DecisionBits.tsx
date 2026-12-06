import type { Decision } from "@/lib/types";
import { cn } from "@/lib/utils";

const LEVEL: Record<string, number> = { easy: 1, medium: 2, hard: 3 };

export function DifficultyTicks({ difficulty, className }: { difficulty: string; className?: string }) {
  const lvl = LEVEL[difficulty] ?? 0;
  return (
    <span className={cn("inline-flex items-center gap-1.5", className)} title={`Difficulty: ${difficulty}`}>
      <span className="inline-flex items-end gap-[2px]" aria-hidden>
        {[1, 2, 3].map((i) => (
          <span key={i} className={cn("w-[5px]", i <= lvl ? "bg-ink" : "bg-rule")} style={{ height: `${4 + i * 4}px` }} />
        ))}
      </span>
      <span className="label text-[0.65rem]">{difficulty}</span>
    </span>
  );
}

export function Markers({ d }: { d: Decision }) {
  return (
    <span className="flex flex-wrap justify-end gap-1.5">
      {d.outcome === "failed" && <Tag className="border-grade-e bg-grade-e text-white">Failed</Tag>}
      {d.outcome === "dry_run" && <Tag className="border-dashed border-ink text-ink">Dry run</Tag>}
      {d.fallbacks > 0 && <Tag className="border-grade-d text-ink bg-grade-d/20">↻ Fallback{d.fallbacks > 1 ? ` ×${d.fallbacks}` : ""}</Tag>}
      {d.via_house_key && <Tag className="border-muted text-muted">House key</Tag>}
    </span>
  );
}

function Tag({ children, className }: { children: React.ReactNode; className?: string }) {
  return <span className={cn("whitespace-nowrap border px-1.5 py-0.5 text-[0.65rem] font-semibold uppercase tracking-[0.1em]", className)}>{children}</span>;
}
