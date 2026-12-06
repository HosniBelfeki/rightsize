import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Navigate, NavLink, Outlet, useNavigate } from "react-router";
import { api, ApiError, errorMessage, isMock } from "@/lib/api";
import { ME_KEY, ProjectProvider, READ_ONLY_HINT, useMe, useProject } from "@/lib/session";
import { cn } from "@/lib/utils";
import { Button } from "./ui/button";
import { Dialog, DialogContent } from "./ui/dialog";
import { Input, Label } from "./ui/input";
import { Wordmark } from "./Wordmark";

export function AppShell() {
  const me = useMe();
  if (me.isPending) {
    return (
      <div className="grid min-h-screen place-items-center">
        <div className="w-48">
          <div className="ramp h-1 animate-pulse" />
        </div>
      </div>
    );
  }
  if (me.error) {
    if (me.error instanceof ApiError && me.error.status === 401) return <Navigate to="/login" replace />;
    return (
      <div className="mx-auto max-w-xl p-16">
        <p className="display text-4xl mb-3">Console unavailable</p>
        <p className="text-muted mb-6">{errorMessage(me.error)}</p>
        <Button onClick={() => me.refetch()}>Retry</Button>
      </div>
    );
  }
  return (
    <ProjectProvider me={me.data}>
      <Shell />
    </ProjectProvider>
  );
}

const NAV = [
  { to: "/", label: "Overview", end: true },
  { to: "/models", label: "Models" },
  { to: "/live", label: "Live" },
  { to: "/playground", label: "Playground" },
  { to: "/tokens", label: "Access tokens" },
  { to: "/settings", label: "Settings" },
];

function Shell() {
  const { me, project, setProjectId, readOnly } = useProject();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      qc.clear();
      navigate("/login");
    },
  });

  return (
    <div className="min-h-screen flex flex-col">
      {readOnly && (
        <div className="hatch border-b border-ink bg-grade-c/90 text-ink">
          <div className="mx-auto flex max-w-[1400px] items-center justify-between gap-4 px-6 py-1.5 text-sm">
            <span className="font-medium">
              <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-ink align-middle" />
              Simulated traffic · read-only demo
            </span>
            <NavLink to="/signup" className="font-semibold underline underline-offset-4 hover:no-underline">
              Create your own organization →
            </NavLink>
          </div>
        </div>
      )}
      <header className="border-b border-ink">
        <div className="mx-auto flex max-w-[1400px] items-center gap-6 px-6 py-3">
          <NavLink to="/" aria-label="RightSize Cloud home">
            <Wordmark />
          </NavLink>
          <div className="h-8 w-px bg-rule" />
          <div className="flex items-center gap-2">
            <span className="label">Project</span>
            <select
              aria-label="Switch project"
              value={project.id}
              onChange={(e) => setProjectId(Number(e.target.value))}
              className="h-9 rounded-xs border border-rule bg-transparent pl-2 pr-7 font-display text-xl font-semibold tracking-tight hover:border-ink focus-visible:outline-2 focus-visible:outline-ink cursor-pointer"
            >
              {me.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <NewProjectButton disabled={readOnly} onCreated={setProjectId} />
          </div>
          <div className="ml-auto flex items-center gap-4 text-sm">
            {isMock && <span className="label border border-dashed border-muted px-1.5">mock api</span>}
            <span className="font-mono text-muted">{me.user.email}</span>
            <Button variant="ghost" size="sm" onClick={() => logout.mutate()}>
              Log out
            </Button>
          </div>
        </div>
        <div className="ramp h-[3px]" />
        <nav className="mx-auto flex max-w-[1400px] gap-1 px-6" aria-label="Main">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              className={({ isActive }) =>
                cn(
                  "relative px-3 py-3 text-sm font-medium transition-colors",
                  isActive ? "text-ink after:absolute after:inset-x-3 after:bottom-0 after:h-[3px] after:bg-ink" : "text-muted hover:text-ink",
                )
              }
            >
              {n.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-[1400px] flex-1 px-6 pb-20" key={project.id}>
        <Outlet />
      </main>
      <footer className="border-t border-rule">
        <div className="mx-auto flex max-w-[1400px] justify-between px-6 py-4 text-xs text-muted">
          <span>RightSize routes each request to the lowest-footprint model that meets your quality floor.</span>
          <span className="font-mono">MIT · open source</span>
        </div>
      </footer>
    </div>
  );
}

function NewProjectButton({ disabled, onCreated }: { disabled: boolean; onCreated: (id: number) => void }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const qc = useQueryClient();
  const create = useMutation({
    mutationFn: (n: string) => api.createProject(n),
    onSuccess: async (p) => {
      await qc.invalidateQueries({ queryKey: ME_KEY });
      onCreated(p.id);
      setOpen(false);
      setName("");
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (name.trim()) create.mutate(name.trim());
  };
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button
        variant="outline"
        size="sm"
        disabled={disabled}
        title={disabled ? READ_ONLY_HINT : "Create a project"}
        onClick={() => setOpen(true)}
      >
        + New project
      </Button>
      <DialogContent title="New project" description="One app or agent, with its own routing settings, budget and tokens.">
        <form onSubmit={submit} className="space-y-5">
          <div>
            <Label htmlFor="pname">Name</Label>
            <Input id="pname" autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Support bot" maxLength={60} />
          </div>
          {create.error && <p className="text-sm text-grade-e">{errorMessage(create.error)}</p>}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || create.isPending}>
              {create.isPending ? "Creating…" : "Create project"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
