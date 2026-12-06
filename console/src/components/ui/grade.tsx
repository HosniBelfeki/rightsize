import { GRADE_COLOR, GRADE_INK } from "@/lib/format";
import type { Grade } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Energy-label arrow tab. Grey "–" when the grade is unknown. */
export function GradeTab({ grade, size = "md", className }: { grade: Grade | null; size?: "sm" | "md" | "lg" | "xl"; className?: string }) {
  const sizes = {
    sm: "h-6 w-9 text-sm pl-2",
    md: "h-9 w-14 text-2xl pl-2.5",
    lg: "h-12 w-[4.5rem] text-4xl pl-3",
    xl: "h-20 w-32 text-7xl pl-5",
  };
  return (
    <span
      className={cn("sticker display inline-flex shrink-0 items-center font-bold leading-none", sizes[size], className)}
      style={{ background: grade ? GRADE_COLOR[grade] : "#C9C5B8", color: grade ? GRADE_INK[grade] : "#6B7268" }}
      aria-label={grade ? `Eco-label grade ${grade}` : "Eco-label grade unknown"}
      title={grade ? `Eco-label ${grade}` : "Eco-label not available"}
    >
      {grade ?? "–"}
    </span>
  );
}

/** Full A–E ladder, the active grade extended. */
export function GradeLadder({ active }: { active: Grade | null }) {
  const grades: Grade[] = ["A", "B", "C", "D", "E"];
  return (
    <div className="flex flex-col gap-[3px]" aria-hidden>
      {grades.map((g, i) => (
        <div key={g} className="flex items-center gap-2">
          <span
            className="sticker display flex h-5 items-center pl-1.5 text-sm font-bold"
            style={{ width: `${2.2 + i * 0.7}rem`, background: GRADE_COLOR[g], color: GRADE_INK[g], opacity: active && active !== g ? 0.35 : 1 }}
          >
            {g}
          </span>
          {active === g && <span className="text-ink text-sm">◀</span>}
        </div>
      ))}
    </div>
  );
}
