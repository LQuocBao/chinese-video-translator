"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Cpu, Database, Film, HardDrive, Server } from "lucide-react";
import type { CapabilitiesResponse, HealthResponse } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface SystemHealthPanelProps {
  health: HealthResponse | null;
  capabilities: CapabilitiesResponse | null;
  loading: boolean;
  error: string | null;
}

function StatusBadge({ ok, label }: { ok: boolean; label: string }): React.JSX.Element {
  return (
    <span
      className={
        ok
          ? "inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
          : "inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-950 dark:text-amber-300"
      }
    >
      {ok ? (
        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
      ) : (
        <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      <span>{label}</span>
    </span>
  );
}

export function SystemHealthPanel({
  health,
  capabilities,
  loading,
  error,
}: SystemHealthPanelProps): React.JSX.Element {
  const { t } = useI18n();

  if (error) {
    return (
      <section className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
        <div className="flex items-center gap-2 font-medium">
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{t("health.loadError")}</span>
        </div>
      </section>
    );
  }

  const freeGb =
    capabilities?.disk.free_mb != null ? (capabilities.disk.free_mb / 1024).toFixed(1) : "--";

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          {t("health.sectionTitle")}
        </h2>
        {health && (
          <StatusBadge
            ok={health.status === "ok"}
            label={health.status === "ok" ? t("health.overallOk") : t("health.overallDegraded")}
          />
        )}
      </div>

      {loading && !health ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3, 4, 5, 6].map((idx) => (
            <div
              key={idx}
              className="h-16 animate-pulse rounded-lg bg-slate-100 dark:bg-slate-800"
            />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <Server className="h-4 w-4" aria-hidden="true" />
              <span>{t("health.api")}</span>
            </div>
            <StatusBadge
              ok={health?.api === "ok"}
              label={health?.api === "ok" ? t("health.online") : t("health.offline")}
            />
          </div>

          <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <Database className="h-4 w-4" aria-hidden="true" />
              <span>{t("health.database")}</span>
            </div>
            <StatusBadge
              ok={health?.database === "ok"}
              label={health?.database === "ok" ? t("health.online") : t("health.offline")}
            />
          </div>

          <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <Cpu className="h-4 w-4" aria-hidden="true" />
              <span>{t("health.worker")}</span>
            </div>
            <StatusBadge
              ok={(health?.worker.workers_online ?? 0) > 0}
              label={
                (health?.worker.workers_online ?? 0) > 0
                  ? t("health.workersCount", { count: health?.worker.workers_online ?? 0 })
                  : t("health.noWorkers")
              }
            />
          </div>

          <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <Film className="h-4 w-4" aria-hidden="true" />
              <span>{t("health.ffmpeg")}</span>
            </div>
            <StatusBadge
              ok={Boolean(capabilities?.ffmpeg.available)}
              label={
                capabilities?.ffmpeg.available ? t("health.available") : t("health.unavailable")
              }
            />
          </div>

          <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <Cpu className="h-4 w-4" aria-hidden="true" />
              <span>{t("health.gpu")}</span>
            </div>
            <StatusBadge
              ok={Boolean(capabilities?.gpu.available)}
              label={
                capabilities?.gpu.available && capabilities.gpu.name
                  ? `${capabilities.gpu.name} (${capabilities.gpu.vram_total_mib ?? "?"} MiB)`
                  : t("health.cpuFallback")
              }
            />
          </div>

          <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <HardDrive className="h-4 w-4" aria-hidden="true" />
              <span>{t("health.disk")}</span>
            </div>
            <StatusBadge
              ok={Boolean(capabilities?.disk.meets_minimum)}
              label={t("health.diskFree", { gb: freeGb })}
            />
          </div>
        </div>
      )}
    </section>
  );
}
