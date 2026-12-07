"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Download, ShieldCheck } from "lucide-react";
import { apiClient } from "@/lib/api/client";
import type {
  BatchExportStatusResponse,
  Clip,
  ExportJob,
  ExportPreset,
  ExportValidationResponse,
  RegionMaskInput,
  StylePreset,
  SubtitleStyleSettings,
} from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface ExportModalProps {
  open: boolean;
  projectId: string;
  selectedTrackIds: string[];
  style: SubtitleStyleSettings;
  clips?: Clip[];
  coverRegions?: RegionMaskInput[];
  exportPresets?: ExportPreset[];
  stylePresets?: StylePreset[];
  onApplyStylePreset?: (style: SubtitleStyleSettings) => void;
  onClose: () => void;
}

const EMPTY_CLIPS: Clip[] = [];
const EMPTY_MASKS: RegionMaskInput[] = [];
const EMPTY_EXPORT_PRESETS: ExportPreset[] = [];
const EMPTY_STYLE_PRESETS: StylePreset[] = [];

export function ExportModal({
  open,
  projectId,
  selectedTrackIds,
  style,
  clips = EMPTY_CLIPS,
  coverRegions = EMPTY_MASKS,
  exportPresets = EMPTY_EXPORT_PRESETS,
  stylePresets = EMPTY_STYLE_PRESETS,
  onApplyStylePreset,
  onClose,
}: ExportModalProps): React.JSX.Element | null {
  const { t } = useI18n();
  const [format, setFormat] = useState<"srt" | "ass" | "mp4">("mp4");
  const [burnMode, setBurnMode] = useState<"hard" | "soft_mux">("hard");
  const [useNvenc, setUseNvenc] = useState<boolean>(true);
  const [origMode, setOrigMode] = useState<"keep" | "cover_region" | "disable_embedded">("keep");
  const [exportScope, setExportScope] = useState<"full" | "batch_clips">("full");
  const [selectedPresetId, setSelectedPresetId] = useState<string>("");
  const [selectedStyleId, setSelectedStyleId] = useState<string>("");
  const [selectedClipIds, setSelectedClipIds] = useState<string[]>([]);
  const [validation, setValidation] = useState<ExportValidationResponse | null>(null);
  const [ackWarnings, setAckWarnings] = useState<boolean>(false);
  const [burnPartLabel, setBurnPartLabel] = useState<boolean>(true);
  const [skipCompleted, setSkipCompleted] = useState<boolean>(true);
  const [job, setJob] = useState<ExportJob | null>(null);
  const [batchStatus, setBatchStatus] = useState<BatchExportStatusResponse | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const approvedIds = clips.filter((c) => c.review_status === "approved").map((c) => c.id);
    setSelectedClipIds(approvedIds);
    if (!selectedPresetId && exportPresets[0]) {
      setSelectedPresetId(exportPresets[0].id);
    }
  }, [open, clips, exportPresets, selectedPresetId]);

  if (!open) return null;

  const activeMasks: RegionMaskInput[] =
    origMode === "cover_region"
      ? coverRegions.length > 0
        ? coverRegions
        : [{ x: 0.08, y: 0.8, w: 0.84, h: 0.14, fill: "solid" }]
      : [];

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

  const pollBatch = async (batchId: string): Promise<void> => {
    for (let i = 0; i < 180; i += 1) {
      const current = await apiClient.getBatchStatus(batchId);
      setBatchStatus(current);
      if (current.running === 0 && current.queued === 0) {
        return;
      }
      await new Promise((r) => setTimeout(r, 1500));
    }
  };

  const handleValidate = async (): Promise<ExportValidationResponse | null> => {
    if (selectedTrackIds.length === 0) return null;
    try {
      const res = await apiClient.validateExport(projectId, {
        clip_ids: exportScope === "batch_clips" ? selectedClipIds : [],
        selected_track_ids: selectedTrackIds,
        preset_id: selectedPresetId || null,
        burn_mode: burnMode,
        original_subtitle_mode: origMode,
        region_masks: activeMasks,
        style_settings: style,
      });
      setValidation(res);
      return res;
    } catch (err) {
      setError(err instanceof Error ? err.message : "VALIDATION_ERROR");
      return null;
    }
  };

  const handleStart = async (isPreview: boolean): Promise<void> => {
    if (selectedTrackIds.length === 0) return;
    setBusy(true);
    setError(null);
    setJob(null);
    setBatchStatus(null);
    try {
      if (!isPreview && exportScope === "batch_clips") {
        const val = validation ?? (await handleValidate());
        if (!val) return;
        if (!val.valid) {
          setError(val.blockers[0]?.message ?? "Validation blocked export");
          return;
        }
        if (val.warnings.length > 0 && !ackWarnings) {
          setError(t("publish.ackRequired"));
          return;
        }
        const batch = await apiClient.createBatchExport(projectId, {
          clip_ids: selectedClipIds,
          selected_track_ids: selectedTrackIds,
          preset_id: selectedPresetId || null,
          burn_mode: burnMode,
          original_subtitle_mode: origMode,
          region_masks: activeMasks,
          style_settings: style,
          use_nvenc: useNvenc,
          validation_ack: { acknowledged: ackWarnings, warnings: val.warnings.map((w) => w.code) },
          burn_part_label: burnPartLabel,
          skip_completed: skipCompleted,
        });
        await pollBatch(batch.batch_id);
        return;
      }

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
            region_masks: activeMasks,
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
      <div className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <h2
          id="export-dialog-title"
          className="text-lg font-semibold text-slate-900 dark:text-slate-100"
        >
          {t("export.title")}
        </h2>

        <div className="mt-4 space-y-4 text-sm">
          {clips.length > 0 && (
            <div>
              <p className="mb-1.5 font-medium text-slate-700 dark:text-slate-300">
                {t("publish.exportScope")}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setExportScope("full")}
                  className={`rounded-lg border px-3 py-1.5 ${
                    exportScope === "full"
                      ? "border-blue-600 bg-blue-600 text-white"
                      : "border-slate-300 dark:border-slate-700"
                  }`}
                >
                  {t("publish.scopeFull")}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setExportScope("batch_clips");
                    setFormat("mp4");
                  }}
                  className={`rounded-lg border px-3 py-1.5 ${
                    exportScope === "batch_clips"
                      ? "border-blue-600 bg-blue-600 text-white"
                      : "border-slate-300 dark:border-slate-700"
                  }`}
                >
                  {t("publish.scopeBatchClips")} ({clips.filter((c) => c.review_status === "approved").length})
                </button>
              </div>
            </div>
          )}

          {exportPresets.length > 0 && (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="export-preset-select"
                  className="mb-1 block font-medium text-slate-700 dark:text-slate-300"
                >
                  {t("publish.platformPreset")}
                </label>
                <select
                  id="export-preset-select"
                  value={selectedPresetId}
                  onChange={(e) => {
                    setSelectedPresetId(e.target.value);
                    setValidation(null);
                  }}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 dark:border-slate-700 dark:bg-slate-950"
                >
                  {exportPresets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>

              {stylePresets.length > 0 && (
                <div>
                  <label
                    htmlFor="style-preset-select"
                    className="mb-1 block font-medium text-slate-700 dark:text-slate-300"
                  >
                    {t("publish.stylePreset")}
                  </label>
                  <select
                    id="style-preset-select"
                    value={selectedStyleId}
                    onChange={(e) => {
                      setSelectedStyleId(e.target.value);
                      const found = stylePresets.find((s) => s.id === e.target.value);
                      if (found && onApplyStylePreset) {
                        onApplyStylePreset(found.settings);
                      }
                    }}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="">—</option>
                    {stylePresets.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          )}

          {exportScope === "batch_clips" && (
            <div className="space-y-2 rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
              <div className="flex flex-wrap gap-3 text-xs">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={burnPartLabel}
                    onChange={(e) => setBurnPartLabel(e.target.checked)}
                  />
                  <span>{t("series.burnPartLabel")}</span>
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={skipCompleted}
                    onChange={(e) => setSkipCompleted(e.target.checked)}
                  />
                  <span>{t("series.skipCompleted")}</span>
                </label>
              </div>
              <p className="mb-1.5 text-xs font-medium text-slate-600 dark:text-slate-400">
                {t("publish.selectClipsForBatch")}
              </p>
              <div className="max-h-32 space-y-1 overflow-y-auto">
                {clips.map((c) => (
                  <label key={c.id} className="flex items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={selectedClipIds.includes(c.id)}
                      onChange={(e) => {
                        setValidation(null);
                        setSelectedClipIds((prev) =>
                          e.target.checked ? [...prev, c.id] : prev.filter((id) => id !== c.id),
                        );
                      }}
                    />
                    <span className="truncate font-medium">{c.title || c.name}</span>
                    <span className="text-slate-500">
                      ({Math.round((c.end_ms - c.start_ms) / 1000)}s · {c.review_status})
                    </span>
                  </label>
                ))}
              </div>
            </div>
          )}

          {exportScope === "full" && (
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
          )}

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

          {exportScope === "batch_clips" && (
            <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-xs font-semibold">
                  <ShieldCheck className="h-4 w-4 text-blue-600" aria-hidden="true" />
                  {t("publish.validationGate")}
                </span>
                <button
                  type="button"
                  onClick={() => void handleValidate()}
                  className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-white dark:border-slate-700"
                >
                  {t("publish.runValidation")}
                </button>
              </div>
              {validation && (
                <div className="space-y-1.5 text-xs">
                  {validation.blockers.map((b, i) => (
                    <p key={`b-${i}`} className="text-red-600 dark:text-red-400">
                      [BLOCKER] {b.message}
                    </p>
                  ))}
                  {validation.warnings.map((w, i) => (
                    <p key={`w-${i}`} className="text-amber-700 dark:text-amber-300">
                      [WARN] {w.message}
                    </p>
                  ))}
                  {validation.valid && validation.warnings.length === 0 && (
                    <p className="flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      {t("publish.validationClean")}
                    </p>
                  )}
                  {validation.warnings.length > 0 && (
                    <label className="flex items-center gap-2 pt-1">
                      <input
                        type="checkbox"
                        checked={ackWarnings}
                        onChange={(e) => setAckWarnings(e.target.checked)}
                      />
                      <span>{t("publish.ackCheckbox")}</span>
                    </label>
                  )}
                </div>
              )}
            </div>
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

          {batchStatus && (
            <div className="space-y-1.5 rounded-lg border border-emerald-200 bg-emerald-50/50 p-2.5 text-xs dark:border-emerald-900 dark:bg-emerald-950/20">
              <p className="font-medium">
                Batch: {batchStatus.completed}/{batchStatus.total} completed
                {batchStatus.failed > 0 ? ` (${batchStatus.failed} failed)` : ""}
              </p>
              {batchStatus.jobs.map((j, idx) => (
                <div key={j.id} className="flex items-center justify-between">
                  <span>
                    Clip #{idx + 1}: {j.status}
                  </span>
                  {j.status === "completed" && (
                    <a
                      href={`/api/proxy/exports/${encodeURIComponent(j.id)}/download`}
                      className="text-emerald-700 underline dark:text-emerald-400"
                    >
                      Download
                    </a>
                  )}
                </div>
              ))}
            </div>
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
          {format === "mp4" && exportScope === "full" && (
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
            disabled={busy || (exportScope === "batch_clips" && selectedClipIds.length === 0)}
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
