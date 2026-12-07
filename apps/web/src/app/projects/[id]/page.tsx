"use client";

import React, { use, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Download, Languages, Redo2, Undo2, Upload } from "lucide-react";
import { Header } from "@/components/Header";
import { ClipsAndPublishPanel } from "@/components/editor/ClipsAndPublishPanel";
import { ExportModal } from "@/components/editor/ExportModal";
import { SeriesAndSplitPanel } from "@/components/editor/SeriesAndSplitPanel";
import { VideoPreviewPlayer } from "@/components/editor/VideoPreviewPlayer";
import { VirtualizedSubtitleList } from "@/components/editor/VirtualizedSubtitleList";
import { useProjectWorkspace } from "@/features/editor/useProjectWorkspace";
import type { RegionMaskInput } from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

export default function ProjectWorkspacePage({
  params,
}: {
  params: Promise<{ id: string }>;
}): React.JSX.Element {
  const { id } = use(params);
  const { t } = useI18n();
  const ws = useProjectWorkspace(id);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [seekMs, setSeekMs] = useState<number | null>(null);
  const [currentMs, setCurrentMs] = useState<number>(0);
  const [exportOpen, setExportOpen] = useState<boolean>(false);
  const [showSafeZone, setShowSafeZone] = useState<boolean>(false);
  const [safeZonePresetId, setSafeZonePresetId] = useState<string>("");
  const [coverRegions, setCoverRegions] = useState<RegionMaskInput[]>([]);

  const activeSafeZonePreset =
    ws.exportPresets.find((p) => p.id === safeZonePresetId) ?? ws.exportPresets[0] ?? null;
  const activeSafeZone = showSafeZone ? (activeSafeZonePreset?.settings?.safe_zone ?? null) : null;

  const proxyMedia = ws.mediaList.find((m) => m.role === "proxy");
  const sourceMedia = ws.mediaList.find((m) => m.role === "source_video");
  const playableMedia = proxyMedia ?? sourceMedia ?? null;
  const dispW = Number(sourceMedia?.metadata?.display_width ?? sourceMedia?.width ?? 1280);
  const dispH = Number(sourceMedia?.metadata?.display_height ?? sourceMedia?.height ?? 720);

  const saveLabel =
    ws.saveState === "saving"
      ? t("editor.saveSaving")
      : ws.saveState === "error"
        ? t("editor.saveError")
        : t("editor.saveIdle");

  return (
    <div className="min-h-screen">
      <Header onRefresh={() => void ws.refresh()} />

      <main className="mx-auto max-w-7xl space-y-4 px-6 py-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:underline dark:text-blue-400"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>{t("editor.backToProjects")}</span>
            </Link>
            <span className="text-slate-300 dark:text-slate-700">|</span>
            <h2 className="font-semibold text-slate-900 dark:text-slate-100">
              {ws.project?.name ?? "..."}
            </h2>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {saveLabel}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void ws.uploadVideo(f);
              }}
            />
            <button
              type="button"
              disabled={ws.busyAction !== null}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t("editor.importVideo")}</span>
            </button>
            <button
              type="button"
              disabled={ws.busyAction !== null || !sourceMedia}
              onClick={() => void ws.runAsr()}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              {t("editor.runAsr")}
            </button>
            <button
              type="button"
              disabled={ws.busyAction !== null || !sourceMedia}
              onClick={() => void ws.runOcr()}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              {t("editor.runOcr")}
            </button>
            <button
              type="button"
              disabled={ws.busyAction !== null || !ws.activeTrackId}
              onClick={() => {
                if (window.confirm(t("editor.privacyConfirm"))) {
                  void ws.runTranslate(true);
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <Languages className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t("editor.runTranslate")}</span>
            </button>
            <button
              type="button"
              disabled={ws.visibleTrackIds.length === 0}
              onClick={() => setExportOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{t("editor.openExport")}</span>
            </button>
          </div>
        </div>

        {ws.error && (
          <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
            {ws.error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-5">
            {playableMedia ? (
              <VideoPreviewPlayer
                projectId={id}
                mediaId={playableMedia.id}
                visibleTrackIds={ws.visibleTrackIds}
                displayWidth={dispW}
                displayHeight={dispH}
                style={ws.style}
                seekMs={seekMs}
                onTimeUpdateMs={setCurrentMs}
                safeZone={activeSafeZone}
                coverRegions={coverRegions}
              />
            ) : (
              <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center dark:border-slate-700">
                <p className="font-medium text-slate-800 dark:text-slate-200">
                  {t("editor.noVideoTitle")}
                </p>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                  {t("editor.noVideoHint")}
                </p>
              </div>
            )}

            <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
                {t("editor.styleTitle")}
              </h3>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <label className="space-y-1">
                  <span>{t("editor.fontLabel")}</span>
                  <select
                    value={ws.style.font_name}
                    onChange={(e) => ws.setStyle({ ...ws.style, font_name: e.target.value })}
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="Noto Sans">Noto Sans (OFL)</option>
                    <option value="Be Vietnam Pro">Be Vietnam Pro (OFL)</option>
                  </select>
                </label>
                <label className="space-y-1">
                  <span>{t("editor.fontSizeLabel")}</span>
                  <input
                    type="number"
                    step="0.2"
                    min="2"
                    max="10"
                    value={ws.style.font_size_pct}
                    onChange={(e) =>
                      ws.setStyle({ ...ws.style, font_size_pct: Number(e.target.value) })
                    }
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
                <label className="space-y-1">
                  <span>{t("editor.marginVLabel")}</span>
                  <input
                    type="number"
                    step="0.5"
                    min="1"
                    max="25"
                    value={ws.style.margin_v_pct}
                    onChange={(e) =>
                      ws.setStyle({ ...ws.style, margin_v_pct: Number(e.target.value) })
                    }
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
                <label className="space-y-1">
                  <span>{t("editor.colorLabel")}</span>
                  <input
                    type="color"
                    value={ws.style.primary_color}
                    onChange={(e) => ws.setStyle({ ...ws.style, primary_color: e.target.value })}
                    className="h-8 w-full rounded border border-slate-300 bg-white p-0.5 dark:border-slate-700 dark:bg-slate-950"
                  />
                </label>
              </div>
            </section>

            {ws.project && (
              <SeriesAndSplitPanel
                projectId={id}
                seriesStatus={ws.seriesStatus}
                clips={ws.clips}
                onRefreshAll={ws.refresh}
              />
            )}

            {ws.project && (
              <ClipsAndPublishPanel
                project={ws.project}
                episodeId={ws.project.episodes[0]?.id ?? null}
                currentTimeMs={currentMs}
                clips={ws.clips}
                exportPresets={ws.exportPresets}
                selectedSafeZonePresetId={activeSafeZonePreset?.id ?? ""}
                showSafeZone={showSafeZone}
                coverRegions={coverRegions}
                onSeekMs={setSeekMs}
                onToggleSafeZone={setShowSafeZone}
                onChangeSafeZonePreset={setSafeZonePresetId}
                onChangeCoverRegions={setCoverRegions}
                onRefreshClips={ws.refreshClips}
                onProjectUpdated={ws.setProject}
              />
            )}
          </div>

          <div className="space-y-3 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-3 text-xs dark:border-slate-800 dark:bg-slate-900">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-slate-600 dark:text-slate-400">
                  {t("editor.tracks")}:
                </span>
                {ws.tracks.map((tr) => (
                  <div key={tr.id} className="inline-flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={ws.visibleTrackIds.includes(tr.id)}
                      onChange={() => ws.toggleTrackVisibility(tr.id)}
                      aria-label={`toggle-${tr.label}`}
                    />
                    <button
                      type="button"
                      onClick={() => ws.setActiveTrackId(tr.id)}
                      className={`rounded px-2 py-1 ${
                        ws.activeTrackId === tr.id
                          ? "bg-blue-600 text-white"
                          : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      {tr.label}
                    </button>
                  </div>
                ))}
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={!ws.canUndo}
                  onClick={() => void ws.undo()}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 disabled:opacity-40 dark:border-slate-700"
                >
                  <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t("editor.undo")}</span>
                </button>
                <button
                  type="button"
                  disabled={!ws.canRedo}
                  onClick={() => void ws.redo()}
                  className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 disabled:opacity-40 dark:border-slate-700"
                >
                  <Redo2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{t("editor.redo")}</span>
                </button>
                <button
                  type="button"
                  disabled={!ws.activeTrackId}
                  onClick={() => void ws.bulkShift(500)}
                  className="rounded border border-slate-300 px-2 py-1 disabled:opacity-40 dark:border-slate-700"
                >
                  {t("editor.bulkShiftBtn")}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={ws.search}
                onChange={(e) => ws.setSearch(e.target.value)}
                placeholder={t("editor.searchPlaceholder")}
                className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
              <select
                value={ws.qaFilter}
                onChange={(e) =>
                  ws.setQaFilter(e.target.value as "all" | "flagged" | "untranslated")
                }
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="all">{t("editor.filterAll")}</option>
                <option value="flagged">{t("editor.filterFlagged")}</option>
                <option value="untranslated">{t("editor.filterUntranslated")}</option>
              </select>
            </div>

            <VirtualizedSubtitleList
              entries={ws.entries}
              selectedEntryId={ws.selectedEntryId}
              onSelect={(entry) => {
                ws.setSelectedEntryId(entry.id);
                setSeekMs(entry.start_ms);
              }}
              onEditText={ws.editEntryText}
              onSplit={ws.splitEntry}
              onMergeNext={ws.mergeWithNext}
              onDelete={ws.deleteEntry}
            />
          </div>
        </div>

        <section className="rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
          <div className="flex items-center justify-between">
            <span className="font-medium">{t("editor.timelineTitle")}</span>
            <span className="font-mono">
              {(currentMs / 1000).toFixed(2)}s /{" "}
              {sourceMedia?.duration_ms ? `${(sourceMedia.duration_ms / 1000).toFixed(2)}s` : "--"}
            </span>
          </div>
        </section>
      </main>

      <ExportModal
        open={exportOpen}
        projectId={id}
        selectedTrackIds={ws.visibleTrackIds}
        style={ws.style}
        clips={ws.clips}
        coverRegions={coverRegions}
        exportPresets={ws.exportPresets}
        stylePresets={ws.stylePresets}
        onApplyStylePreset={ws.setStyle}
        onClose={() => setExportOpen(false)}
      />
    </div>
  );
}
