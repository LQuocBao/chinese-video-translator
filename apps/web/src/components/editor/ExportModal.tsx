"use client";

import React, { useState } from "react";
import { AlertTriangle, Download } from "lucide-react";
import { apiClient } from "@/lib/api/client";
import type { ExportJob, SubtitleStyleSettings } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface ExportModalProps {
  open: boolean;
  projectId: string;
  selectedTrackIds: string[];
  style: SubtitleStyleSettings;
  onClose: () => void;
}

export function ExportModal({
  open,
  projectId,
  selectedTrackIds,
  style,
  onClose,
}: ExportModalProps): React.JSX.Element | null {
  const { t } = useI18n();
  const [format, setFormat] = useState<"srt" | "ass" | "mp4">("mp4");
  const [burnMode, setBurnMode] = useState<"hard" | "soft_mux">("hard");
  const [useNvenc, setUseNvenc] = useState<boolean>(true);
  const [origMode, setOrigMode] = useState<"keep" | "cover_region" | "disable_embedded">("keep");
  const [job, setJob] = useState<ExportJob | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const pollExport = async (exportId: string): Promise<void> => {
    for (let i = 0; i < 120; i += 1) {
      const current = await apiClient.getExport(exportId);
      setJob(current);
      if (current.status === "completed" || current.status === "failed") {
        if (current.status === "failed") {
          setError(current.error_message ?? "Export failed");
        }
        return;
      }
      await new Promise((r) => setTimeout(r, 1500));
    }
  };

  const handleStart = async (isPreview: boolean): Promise<void> => {
    if (selectedTrackIds.length === 0) return;
    setBusy(true);
    setError(null);
    setJob(null);
    try {
      const created = isPreview
        ? await apiClient.createPreviewExport(projectId, {
            selected_track_ids: selectedTrackIds,
            start_ms: 0,
            duration_ms: 30_000,
            original_subtitle_mode: origMode,
            use_nvenc: useNvenc,
            style_settings: style,
          })
        : await apiClient.createExport(projectId, {
            selected_track_ids: selectedTrackIds,
            format,
            burn_mode: burnMode,
            original_subtitle_mode: origMode,
            use_nvenc: useNvenc,
            style_settings: style,
            region_masks:
              origMode === "cover_region"
                ? [{ x: 0.08, y: 0.8, w: 0.84, h: 0.14, fill: "solid" }]
                : [],
          });
      setJob(created);
      if (created.status !== "completed") {
        await pollExport(created.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "EXPORT_ERROR");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="export-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <h2
          id="export-dialog-title"
          className="text-lg font-semibold text-slate-900 dark:text-slate-100"
        >
          {t("export.title")}
        </h2>

        <div className="mt-4 space-y-4 text-sm">
          <div>
            <p className="mb-1.5 font-medium text-slate-700 dark:text-slate-300">
              {t("export.formatLabel")}
            </p>
            <div className="flex gap-2">
              {(["mp4", "ass", "srt"] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => setFormat(fmt)}
                  className={`rounded-lg border px-3 py-1.5 font-medium uppercase ${
                    format === fmt
                      ? "border-blue-600 bg-blue-600 text-white"
                      : "border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-300"
                  }`}
                >
                  {fmt}
                </button>
              ))}
            </div>
          </div>

          {format === "mp4" && (
            <>
              <div>
                <p className="mb-1.5 font-medium text-slate-700 dark:text-slate-300">
                  {t("export.burnModeLabel")}
                </p>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setBurnMode("hard")}
                    className={`rounded-lg border px-3 py-1.5 ${
                      burnMode === "hard"
                        ? "border-blue-600 bg-blue-600 text-white"
                        : "border-slate-300 dark:border-slate-700"
                    }`}
                  >
                    {t("export.burnHard")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setBurnMode("soft_mux")}
                    className={`rounded-lg border px-3 py-1.5 ${
                      burnMode === "soft_mux"
                        ? "border-blue-600 bg-blue-600 text-white"
                        : "border-slate-300 dark:border-slate-700"
                    }`}
                  >
                    {t("export.burnSoft")}
                  </button>
                </div>
              </div>

              <label className="flex items-center gap-2 text-slate-700 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={useNvenc}
                  onChange={(e) => setUseNvenc(e.target.checked)}
                />
                <span>{t("export.encoderLabel")}</span>
              </label>

              <div>
                <label
                  htmlFor="orig-sub-mode"
                  className="mb-1 block font-medium text-slate-700 dark:text-slate-300"
                >
                  {t("export.origSubLabel")}
                </label>
                <select
                  id="orig-sub-mode"
                  value={origMode}
                  onChange={(e) =>
                    setOrigMode(e.target.value as "keep" | "cover_region" | "disable_embedded")
                  }
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="keep">{t("export.origKeep")}</option>
                  <option value="cover_region">{t("export.origCover")}</option>
                  <option value="disable_embedded">{t("export.origDisable")}</option>
                </select>
                {origMode === "keep" && (
                  <p className="mt-1.5 flex items-start gap-1.5 text-xs text-amber-700 dark:text-amber-300">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{t("export.keepWarning")}</span>
                  </p>
                )}
                {origMode === "cover_region" && (
                  <p className="mt-1.5 flex items-start gap-1.5 text-xs text-amber-700 dark:text-amber-300">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{t("export.coverWarning")}</span>
                  </p>
                )}
              </div>
            </>
          )}

          <p className="text-xs text-slate-500 dark:text-slate-400">{t("export.aspectNote")}</p>

          {error && (
            <p className="rounded bg-red-50 p-2 text-xs text-red-700 dark:bg-red-950/50 dark:text-red-300">
              {error}
            </p>
          )}

          {job?.status === "completed" && (
            <a
              href={`/api/proxy/exports/${encodeURIComponent(job.id)}/download`}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 font-medium text-white hover:bg-emerald-700"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              <span>{t("export.downloadReady")}</span>
            </a>
          )}
        </div>

        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3.5 py-2 text-sm dark:border-slate-700"
          >
            {t("export.close")}
          </button>
          {format === "mp4" && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleStart(true)}
              className="rounded-lg border border-blue-600 px-3.5 py-2 text-sm font-medium text-blue-600 hover:bg-blue-50 disabled:opacity-50 dark:text-blue-400 dark:hover:bg-blue-950/30"
            >
              {t("export.preview30s")}
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleStart(false)}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {busy ? t("export.exporting") : t("export.startExport")}
          </button>
        </div>
      </div>
    </div>
  );
}
