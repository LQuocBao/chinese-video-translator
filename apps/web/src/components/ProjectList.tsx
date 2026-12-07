"use client";

import React from "react";
import Link from "next/link";
import { Archive, ExternalLink, Film, FolderPlus, Layers, Search } from "lucide-react";
import type { Project, RightsStatus } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface ProjectListProps {
  projects: Project[];
  loading: boolean;
  error: string | null;
  search: string;
  includeArchived: boolean;
  archivingId: string | null;
  onSearchChange: (value: string) => void;
  onIncludeArchivedChange: (value: boolean) => void;
  onOpenCreate: () => void;
  onArchive: (projectId: string) => Promise<void>;
}

const RIGHTS_KEY: Record<RightsStatus, string> = {
  own: "projects.rightsOwn",
  licensed: "projects.rightsLicensed",
  other: "projects.rightsOther",
  unspecified: "projects.rightsUnspecified",
};

export function ProjectList({
  projects,
  loading,
  error,
  search,
  includeArchived,
  archivingId,
  onSearchChange,
  onIncludeArchivedChange,
  onOpenCreate,
  onArchive,
}: ProjectListProps): React.JSX.Element {
  const { t } = useI18n();

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          {t("projects.sectionTitle")}
        </h2>
        <button
          type="button"
          onClick={onOpenCreate}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <FolderPlus className="h-4 w-4" aria-hidden="true" />
          <span>{t("projects.newProject")}</span>
        </button>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search
            className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={t("projects.searchPlaceholder")}
            className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
          />
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
          <input
            type="checkbox"
            checked={includeArchived}
            onChange={(e) => onIncludeArchivedChange(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
          />
          <span>{t("projects.showArchived")}</span>
        </label>
      </div>

      {error ? (
        <p className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
          {t("projects.loadError")}
        </p>
      ) : loading ? (
        <p className="py-8 text-center text-sm text-slate-500 dark:text-slate-400">
          {t("projects.loading")}
        </p>
      ) : projects.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 py-10 text-center dark:border-slate-700">
          <p className="font-medium text-slate-800 dark:text-slate-200">
            {t("projects.emptyTitle")}
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {t("projects.emptyDescription")}
          </p>
        </div>
      ) : (
        <ul className="divide-y divide-slate-200 dark:divide-slate-800">
          {projects.map((project) => (
            <li
              key={project.id}
              className="flex flex-wrap items-center justify-between gap-3 py-3.5"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-900 dark:text-slate-100">
                    {project.name}
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                    {project.kind === "series" ? (
                      <Layers className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <Film className="h-3 w-3" aria-hidden="true" />
                    )}
                    {project.kind === "series"
                      ? t("projects.kindSeries")
                      : t("projects.kindSingle")}
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                    {t("projects.episodesCount", { count: project.episodes.length })}
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                    {t(RIGHTS_KEY[project.rights_status])}
                  </span>
                  {project.archived_at && (
                    <span className="rounded-md bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                      {t("projects.archivedBadge")}
                    </span>
                  )}
                </div>
                {project.description && (
                  <p className="mt-1 truncate text-sm text-slate-600 dark:text-slate-400">
                    {project.description}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2">
                <Link
                  href={`/projects/${encodeURIComponent(project.id)}`}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                >
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t("projects.openWorkspace")}</span>
                </Link>
                {!project.archived_at && (
                  <button
                    type="button"
                    disabled={archivingId === project.id}
                    onClick={() => void onArchive(project.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>
                      {archivingId === project.id
                        ? t("projects.archiving")
                        : t("projects.archiveAction")}
                    </span>
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
