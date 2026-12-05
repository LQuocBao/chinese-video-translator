"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/lib/api/client";
import type { Project, ProjectCreateInput } from "@/lib/api/types";

export interface ProjectsState {
  projects: Project[];
  total: number;
  loading: boolean;
  error: string | null;
  search: string;
  includeArchived: boolean;
  archivingId: string | null;
  setSearch: (value: string) => void;
  setIncludeArchived: (value: boolean) => void;
  refresh: () => Promise<void>;
  createProject: (payload: ProjectCreateInput) => Promise<Project>;
  archiveProject: (projectId: string) => Promise<void>;
}

export function useProjects(): ProjectsState {
  const [projects, setProjects] = useState<Project[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState<string>("");
  const [includeArchived, setIncludeArchived] = useState<boolean>(false);
  const [archivingId, setArchivingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.listProjects({ includeArchived, search });
      setProjects(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "UNKNOWN_ERROR");
    } finally {
      setLoading(false);
    }
  }, [includeArchived, search]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const createProject = useCallback(
    async (payload: ProjectCreateInput): Promise<Project> => {
      const created = await apiClient.createProject(payload);
      await refresh();
      return created;
    },
    [refresh],
  );

  const archiveProject = useCallback(
    async (projectId: string): Promise<void> => {
      setArchivingId(projectId);
      try {
        await apiClient.archiveProject(projectId);
        await refresh();
      } finally {
        setArchivingId(null);
      }
    },
    [refresh],
  );

  return {
    projects,
    total,
    loading,
    error,
    search,
    includeArchived,
    archivingId,
    setSearch,
    setIncludeArchived,
    refresh,
    createProject,
    archiveProject,
  };
}
