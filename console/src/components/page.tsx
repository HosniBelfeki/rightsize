import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function PageHeader({ kicker, title, children }: { kicker?: string; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-6 border-b border-rule pt-10 pb-6">
      <div>
        {kicker && <p className="label mb-2">{kicker}</p>}
        <h1 className="display text-6xl">{title}</h1>
      </div>
      {children && <div className="flex items-center gap-3">{children}</div>}
    </div>
  );
}

export function Section({ title, aside, children, className }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("border-b border-rule py-8", className)}>
      <div className="mb-5 flex items-baseline justify-between gap-4">
        <h2 className="label text-ink">{title}</h2>
        {aside && <div className="text-sm text-muted">{aside}</div>}
      </div>
      {children}
    </section>
  );
}

export function ReadOnlyNote({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <p className="mt-3 inline-flex items-center gap-2 text-sm text-muted">
      <span className="inline-block h-3 w-3 hatch border border-muted" /> Read-only demo: changes are disabled. Sign up to manage your own projects.
    </p>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="hatch border border-dashed border-rule px-6 py-12 text-center text-muted">{children}</div>;
}
