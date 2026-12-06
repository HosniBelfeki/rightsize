import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import type { Me, Project } from "./types";

export const ME_KEY = ["me"] as const;

export function useMe() {
  return useQuery({ queryKey: ME_KEY, queryFn: api.me, retry: false, staleTime: 15_000 });
}

export function useSetMe() {
  const qc = useQueryClient();
  return useCallback((me: Me) => {
    qc.clear();
    qc.setQueryData(ME_KEY, me);
  }, [qc]);
}

interface Ctx {
  me: Me;
  project: Project;
  setProjectId: (id: number) => void;
  readOnly: boolean;
}

const ProjectCtx = createContext<Ctx | null>(null);
const STORAGE_KEY = "rs_project";

export function ProjectProvider({ me, children }: { me: Me; children: ReactNode }) {
  const [selected, setSelected] = useState<number | null>(() => {
    const v = Number(localStorage.getItem(STORAGE_KEY));
    return Number.isFinite(v) && v > 0 ? v : null;
  });
  const project = me.projects.find((p) => p.id === selected) ?? me.projects[0];
  const setProjectId = useCallback((id: number) => {
    localStorage.setItem(STORAGE_KEY, String(id));
    setSelected(id);
  }, []);
  const value = useMemo(
    () => (project ? { me, project, setProjectId, readOnly: me.org.is_demo } : null),
    [me, project, setProjectId],
  );
  if (!value) {
    return <div className="p-10 text-muted">This organization has no projects yet.</div>;
  }
  return <ProjectCtx.Provider value={value}>{children}</ProjectCtx.Provider>;
}

export function useProject(): Ctx {
  const ctx = useContext(ProjectCtx);
  if (!ctx) throw new Error("useProject outside ProjectProvider");
  return ctx;
}

export const READ_ONLY_HINT = "Read-only demo. Sign up to make changes.";
