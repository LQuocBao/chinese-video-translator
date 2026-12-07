"use client";

import React, { useState } from "react";
import { ArrowDown, ArrowUp, CheckCheck, FileSpreadsheet, FolderInput, Scissors } from "lucide-react";
import { apiClient } from "@/lib/api/client";
import type { Clip, SeriesStatusResponse } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface SeriesAndSplitPanelProps {
  projectId: string;
  seriesStatus: SeriesStatusResponse | null;
  clips: Clip[];
  onRefreshAll: () => Promise<void>;
}

export function SeriesAndSplitPanel({
  projectId,
  seriesStatus,
  clips,
  onRefreshAll,
}: SeriesAndSplitPanelProps): React.JSX.Element {
  const { t } = useI18n();
  const [folderPath, setFolderPath] = useState<string>("");
  const [minS, setMinS] = useState<number>(45);
  const [targetS, setTargetS] = useState<number>(75);
  const [maxS, setMaxS] = useState<number>(120);
  const [paddingMs, setPaddingMs] = useState<number>(300);
  const [busy, setBusy] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const proposedIds = clips.filter((c) => c.review_status === "proposed").map((c) => c.id);
  const episodes = seriesStatus?.episodes ?? [];

  const handleImportFolder = async (): Promise<void> => {
    if (!folderPath.trim()) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiClient.importSeriesFolder(projectId, folderPath.trim());
      setMessage(`${t("series.importedCount")}: ${res.imported_count}`);
      setFolderPath("");
      await onRefreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "IMPORT_FOLDER_ERROR");
    } finally {
      setBusy(false);
    }
  };

  const handleMoveEpisode = async (idx: number, dir: -1 | 1): Promise<void> => {
    const targetIdx = idx + dir;
    if (targetIdx < 0 || targetIdx >= episodes.length) return;
    const ids = episodes.map((e) => e.id);
    const tmp = ids[idx];
    const swap = ids[targetIdx];
    if (!tmp || !swap) return;
    ids[idx] = swap;
    ids[targetIdx] = tmp;
    setBusy(true);
    try {
      await apiClient.reorderEpisodes(projectId, ids);
      await onRefreshAll();
    } finally {
      setBusy(false);
    }
  };

  const handleAutoSplit = async (): Promise<void> => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiClient.autoSplitProject(projectId, {
        min_ms: minS * 1000,
        target_ms: targetS * 1000,
        max_ms: maxS * 1000,
        padding_ms: paddingMs,
      });
      setMessage(`${t("series.proposedCount")}: ${res.clips.length}`);
      await onRefreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "AUTO_SPLIT_ERROR");
    } finally {
      setBusy(false);
    }
  };

  const handleBulkApprove = async (): Promise<void> => {
    if (proposedIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.bulkReviewClips(projectId, proposedIds, "approved");
      setMessage(`${t("series.approvedCount")}: ${res.updated_count}`);
      await onRefreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "BULK_APPROVE_ERROR");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-3.5 text-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold text-slate-900 dark:text-slate-100">
          {t("series.title")} ({seriesStatus?.total_episodes ?? episodes.length})
        </span>
        <div className="flex items-center gap-2">
          <a
            href={`/api/proxy/projects/${encodeURIComponent(projectId)}/exports/manifest?format=csv`}
            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 hover:bg-slate-50 dark:border-slate-700"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Manifest CSV</span>
          </a>
          <a
            href={`/api/proxy/projects/${encodeURIComponent(projectId)}/exports/manifest?format=json`}
            target="_blank"
            rel="noreferrer"
            className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50 dark:border-slate-700"
          >
            JSON
          </a>
        </div>
      </div>

      {/* Folder import */}
      <div className="flex flex-wrap items-center gap-1.5">
        <input
          type="text"
          placeholder={t("series.folderPlaceholder")}
          value={folderPath}
          onChange={(e) => setFolderPath(e.target.value)}
          className="min-w-[160px] flex-1 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
        />
        <button
          type="button"
          disabled={busy || !folderPath.trim()}
          onClick={() => void handleImportFolder()}
          className="inline-flex items-center gap-1 rounded bg-slate-800 px-2.5 py-1 font-medium text-white hover:bg-slate-700 disabled:opacity-50 dark:bg-slate-700"
        >
          <FolderInput className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{t("series.importFolder")}</span>
        </button>
      </div>

      {/* Episode list */}
      {episodes.length > 0 && (
        <div className="max-h-36 space-y-1 overflow-y-auto">
          {episodes.map((ep, idx) => (
            <div
              key={ep.id}
              className="flex items-center justify-between gap-2 rounded border border-slate-200 px-2 py-1 dark:border-slate-800"
            >
              <div className="min-w-0 flex-1 truncate">
                <span className="font-medium">
                  #{ep.episode_index + 1} {ep.label}
                </span>{" "}
                <span className="text-slate-500">
                  · {ep.subtitle_entry_count} sub · {ep.approved_clip_count}/{ep.clip_count} clips
                </span>
              </div>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  disabled={busy || idx === 0}
                  onClick={() => void handleMoveEpisode(idx, -1)}
                  aria-label="Move episode up"
                  className="rounded p-0.5 hover:bg-slate-100 disabled:opacity-30 dark:hover:bg-slate-800"
                >
                  <ArrowUp className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  disabled={busy || idx === episodes.length - 1}
                  onClick={() => void handleMoveEpisode(idx, 1)}
                  aria-label="Move episode down"
                  className="rounded p-0.5 hover:bg-slate-100 disabled:opacity-30 dark:hover:bg-slate-800"
                >
                  <ArrowDown className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Auto-Split D-020 Controls */}
      <div className="space-y-2 border-t border-slate-200 pt-2.5 dark:border-slate-800">
        <div className="grid grid-cols-4 gap-1.5">
          <label className="space-y-0.5">
            <span className="text-[10px] text-slate-500">Min (s)</span>
            <input
              type="number"
              min={5}
              max={600}
              value={minS}
              onChange={(e) => setMinS(Number(e.target.value))}
              className="w-full rounded border border-slate-300 px-1.5 py-1 dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="space-y-0.5">
            <span className="text-[10px] text-slate-500">Target (s)</span>
            <input
              type="number"
              min={5}
              max={900}
              value={targetS}
              onChange={(e) => setTargetS(Number(e.target.value))}
              className="w-full rounded border border-slate-300 px-1.5 py-1 dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="space-y-0.5">
            <span className="text-[10px] text-slate-500">Max (s)</span>
            <input
              type="number"
              min={10}
              max={1800}
              value={maxS}
              onChange={(e) => setMaxS(Number(e.target.value))}
              className="w-full rounded border border-slate-300 px-1.5 py-1 dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
          <label className="space-y-0.5">
            <span className="text-[10px] text-slate-500">Pad (ms)</span>
            <input
              type="number"
              min={0}
              max={5000}
              step={50}
              value={paddingMs}
              onChange={(e) => setPaddingMs(Number(e.target.value))}
              className="w-full rounded border border-slate-300 px-1.5 py-1 dark:border-slate-700 dark:bg-slate-950"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleAutoSplit()}
            className="inline-flex items-center gap-1 rounded bg-indigo-600 px-2.5 py-1 font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <Scissors className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{t("series.runAutoSplit")}</span>
          </button>
          {proposedIds.length > 0 && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleBulkApprove()}
              className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                {t("series.bulkApprove")} ({proposedIds.length})
              </span>
            </button>
          )}
        </div>
      </div>

      {message && <p className="text-emerald-700 dark:text-emerald-400">{message}</p>}
      {error && <p className="text-red-600 dark:text-red-400">{error}</p>}
    </section>
  );
}
