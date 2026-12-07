"use client";

import React, { useState } from "react";
import { Check, Plus, Scissors, Sparkles, Trash2, X } from "lucide-react";
import { apiClient } from "@/lib/api/client";
import type {
  Clip,
  ExportPreset,
  Project,
  RegionMaskInput,
  RightsStatus,
} from "@/lib/api/types";
import { useI18n } from "@/lib/i18n/I18nProvider";

interface ClipsAndPublishPanelProps {
  project: Project;
  episodeId: string | null;
  currentTimeMs: number;
  clips: Clip[];
  exportPresets: ExportPreset[];
  selectedSafeZonePresetId: string;
  showSafeZone: boolean;
  coverRegions: RegionMaskInput[];
  onSeekMs: (ms: number) => void;
  onToggleSafeZone: (show: boolean) => void;
  onChangeSafeZonePreset: (presetId: string) => void;
  onChangeCoverRegions: (masks: RegionMaskInput[]) => void;
  onRefreshClips: () => Promise<void>;
  onProjectUpdated: (proj: Project) => void;
}

function formatShortMs(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export function ClipsAndPublishPanel({
  project,
  episodeId,
  currentTimeMs,
  clips,
  exportPresets,
  selectedSafeZonePresetId,
  showSafeZone,
  coverRegions,
  onSeekMs,
  onToggleSafeZone,
  onChangeSafeZonePreset,
  onChangeCoverRegions,
  onRefreshClips,
  onProjectUpdated,
}: ClipsAndPublishPanelProps): React.JSX.Element {
  const { t } = useI18n();
  const [inMs, setInMs] = useState<number>(0);
  const [outMs, setOutMs] = useState<number>(15_000);
  const [clipName, setClipName] = useState<string>("");
  const [autoSnap, setAutoSnap] = useState<boolean>(true);
  const [clipError, setClipError] = useState<string | null>(null);

  const [selectedClipId, setSelectedClipId] = useState<string>("");
  const [platform, setPlatform] = useState<string>("tiktok");
  const [postTitle, setPostTitle] = useState<string>("");
  const [postDesc, setPostDesc] = useState<string>("");
  const [postTags, setPostTags] = useState<string>("");
  const [postSaved, setPostSaved] = useState<boolean>(false);

  const [rightsStatus, setRightsStatus] = useState<RightsStatus>(project.rights_status);
  const [rightsNote, setRightsNote] = useState<string>(project.rights_note ?? "");
  const [rightsSaved, setRightsSaved] = useState<boolean>(false);

  const handleCreateClip = async (): Promise<void> => {
    setClipError(null);
    const label = clipName.trim() || `Clip ${clips.length + 1}`;
    try {
      await apiClient.createClip(project.id, {
        episode_id: episodeId ?? undefined,
        name: label,
        title: label,
        start_ms: inMs,
        end_ms: outMs,
        review_status: "proposed",
        cover_regions: coverRegions,
        auto_snap_subtitles: autoSnap,
      });
      setClipName("");
      await onRefreshClips();
    } catch (err) {
      setClipError(err instanceof Error ? err.message : "CLIP_ERROR");
    }
  };

  const handleReviewClip = async (
    clipId: string,
    reviewStatus: "approved" | "rejected",
  ): Promise<void> => {
    await apiClient.updateClip(clipId, { review_status: reviewStatus });
    await onRefreshClips();
  };

  const handleDeleteClip = async (clipId: string): Promise<void> => {
    await apiClient.deleteClip(clipId);
    await onRefreshClips();
  };

  const handleAddCoverRegion = (): void => {
    onChangeCoverRegions([
      ...coverRegions,
      { x: 0.08, y: 0.8, w: 0.84, h: 0.14, fill: "blur", color: "black" },
    ]);
  };

  const handleSuggestPost = async (): Promise<void> => {
    const res = await apiClient.suggestPostMetadata(project.id, {
      clip_id: selectedClipId || null,
      episode_id: episodeId,
      platform_label: platform,
    });
    setPostTitle(res.title);
    setPostDesc(res.description);
    setPostTags(res.hashtags.join(" "));
    setPostSaved(false);
  };

  const handleSavePost = async (): Promise<void> => {
    const tags = postTags
      .split(/[\s,]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    await apiClient.upsertPostMetadata(project.id, {
      clip_id: selectedClipId || null,
      platform_label: platform,
      title: postTitle,
      description: postDesc,
      hashtags: tags,
      status: "ready",
    });
    setPostSaved(true);
  };

  const handleSaveRights = async (): Promise<void> => {
    const updated = await apiClient.updateProject(project.id, {
      rights_status: rightsStatus,
      rights_note: rightsNote || null,
    });
    onProjectUpdated(updated);
    setRightsSaved(true);
  };

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-3.5 text-xs dark:border-slate-800 dark:bg-slate-900">
      {/* Safe-Zone & Cover Regions */}
      <div className="space-y-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="flex items-center gap-1.5 font-medium">
            <input
              type="checkbox"
              checked={showSafeZone}
              onChange={(e) => onToggleSafeZone(e.target.checked)}
            />
            <span>{t("publish.safeZoneOverlay")}</span>
          </label>
          {showSafeZone && (
            <select
              value={selectedSafeZonePresetId}
              onChange={(e) => onChangeSafeZonePreset(e.target.value)}
              className="rounded border border-slate-300 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
            >
              {exportPresets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="flex items-center justify-between">
          <span className="font-medium text-slate-700 dark:text-slate-300">
            {t("publish.coverRegions")} ({coverRegions.length})
          </span>
          <button
            type="button"
            onClick={handleAddCoverRegion}
            className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            <Plus className="h-3 w-3" aria-hidden="true" />
            <span>{t("publish.addCoverRegion")}</span>
          </button>
        </div>

        {coverRegions.map((mask, idx) => (
          <div key={idx} className="flex flex-wrap items-center gap-1.5 rounded bg-slate-50 p-1.5 dark:bg-slate-950">
            <select
              value={mask.fill}
              onChange={(e) => {
                const next = [...coverRegions];
                next[idx] = { ...mask, fill: e.target.value as "solid" | "blur" | "brand_strip" };
                onChangeCoverRegions(next);
              }}
              className="rounded border border-slate-300 bg-white px-1.5 py-0.5 dark:border-slate-700 dark:bg-slate-900"
            >
              <option value="blur">Blur</option>
              <option value="solid">Solid</option>
              <option value="brand_strip">Brand strip</option>
            </select>
            <label className="flex items-center gap-1">
              <span>Y</span>
              <input
                type="number"
                step={0.02}
                min={0}
                max={0.95}
                value={mask.y}
                onChange={(e) => {
                  const next = [...coverRegions];
                  next[idx] = { ...mask, y: Number(e.target.value) };
                  onChangeCoverRegions(next);
                }}
                className="w-14 rounded border border-slate-300 px-1 py-0.5 dark:border-slate-700 dark:bg-slate-900"
              />
            </label>
            <label className="flex items-center gap-1">
              <span>H</span>
              <input
                type="number"
                step={0.02}
                min={0.04}
                max={0.6}
                value={mask.h}
                onChange={(e) => {
                  const next = [...coverRegions];
                  next[idx] = { ...mask, h: Number(e.target.value) };
                  onChangeCoverRegions(next);
                }}
                className="w-14 rounded border border-slate-300 px-1 py-0.5 dark:border-slate-700 dark:bg-slate-900"
              />
            </label>
            <button
              type="button"
              onClick={() => onChangeCoverRegions(coverRegions.filter((_, i) => i !== idx))}
              className="ml-auto text-red-600 hover:underline"
              aria-label="Remove cover region"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Clips In/Out Marks */}
      <div className="space-y-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-semibold">
            <Scissors className="h-3.5 w-3.5 text-blue-600" aria-hidden="true" />
            {t("publish.clipsTitle")} ({clips.length})
          </span>
          <label className="flex items-center gap-1">
            <input
              type="checkbox"
              checked={autoSnap}
              onChange={(e) => setAutoSnap(e.target.checked)}
            />
            <span>{t("publish.autoSnap")}</span>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setInMs(currentTimeMs)}
            className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50 dark:border-slate-700"
          >
            Set In ({formatShortMs(inMs)})
          </button>
          <button
            type="button"
            onClick={() => setOutMs(Math.max(inMs + 1000, currentTimeMs))}
            className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50 dark:border-slate-700"
          >
            Set Out ({formatShortMs(outMs)})
          </button>
          <input
            type="text"
            placeholder={t("publish.clipNamePlaceholder")}
            value={clipName}
            onChange={(e) => setClipName(e.target.value)}
            className="min-w-[120px] flex-1 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="button"
            onClick={() => void handleCreateClip()}
            className="rounded bg-blue-600 px-2.5 py-1 font-medium text-white hover:bg-blue-700"
          >
            {t("publish.createClip")}
          </button>
        </div>

        {clipError && <p className="text-red-600 dark:text-red-400">{clipError}</p>}

        {clips.length > 0 && (
          <div className="max-h-36 space-y-1 overflow-y-auto">
            {clips.map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between gap-2 rounded border border-slate-200 px-2 py-1 dark:border-slate-800"
              >
                <button
                  type="button"
                  onClick={() => {
                    setSelectedClipId(c.id);
                    onSeekMs(c.start_ms);
                  }}
                  className="truncate text-left font-medium hover:text-blue-600"
                >
                  {c.title || c.name} ({formatShortMs(c.start_ms)}–{formatShortMs(c.end_ms)})
                </button>
                <div className="flex items-center gap-1">
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                      c.review_status === "approved"
                        ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                        : c.review_status === "rejected"
                          ? "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300"
                          : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                    }`}
                  >
                    {c.review_status}
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleReviewClip(c.id, "approved")}
                    title="Approve clip"
                    className="rounded p-0.5 text-emerald-600 hover:bg-emerald-50"
                  >
                    <Check className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleReviewClip(c.id, "rejected")}
                    title="Reject clip"
                    className="rounded p-0.5 text-amber-600 hover:bg-amber-50"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteClip(c.id)}
                    title="Delete clip"
                    className="rounded p-0.5 text-rose-600 hover:bg-rose-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Post Metadata & Rights */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-semibold">{t("publish.postMetadataTitle")}</span>
          <div className="flex items-center gap-1.5">
            <select
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className="rounded border border-slate-300 bg-white px-1.5 py-1 dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="tiktok">TikTok</option>
              <option value="youtube_shorts">YouTube Shorts</option>
              <option value="facebook_reels">Facebook Reels</option>
              <option value="telegram">Telegram</option>
              <option value="x">X (Twitter)</option>
            </select>
            <button
              type="button"
              onClick={() => void handleSuggestPost()}
              className="inline-flex items-center gap-1 rounded border border-purple-400 px-2 py-1 text-purple-700 hover:bg-purple-50 dark:text-purple-300"
            >
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              <span>{t("publish.suggestMetadata")}</span>
            </button>
          </div>
        </div>

        <input
          type="text"
          placeholder={t("publish.postTitlePlaceholder")}
          value={postTitle}
          onChange={(e) => {
            setPostTitle(e.target.value);
            setPostSaved(false);
          }}
          className="w-full rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
        />
        <textarea
          rows={2}
          placeholder={t("publish.postDescPlaceholder")}
          value={postDesc}
          onChange={(e) => {
            setPostDesc(e.target.value);
            setPostSaved(false);
          }}
          className="w-full rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
        />
        <div className="flex items-center gap-2">
          <input
            type="text"
            placeholder="#vietsub #tiktok"
            value={postTags}
            onChange={(e) => {
              setPostTags(e.target.value);
              setPostSaved(false);
            }}
            className="flex-1 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="button"
            onClick={() => void handleSavePost()}
            className="rounded bg-slate-800 px-2.5 py-1 font-medium text-white hover:bg-slate-700 dark:bg-slate-700"
          >
            {postSaved ? t("publish.saved") : t("publish.saveMetadata")}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 border-t border-slate-200 pt-2 dark:border-slate-800">
          <span className="font-medium">{t("publish.rightsLabel")}:</span>
          <select
            value={rightsStatus}
            onChange={(e) => {
              setRightsStatus(e.target.value as RightsStatus);
              setRightsSaved(false);
            }}
            className="rounded border border-slate-300 bg-white px-1.5 py-1 dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="unspecified">unspecified</option>
            <option value="own">own</option>
            <option value="licensed">licensed</option>
            <option value="other">other</option>
          </select>
          <input
            type="text"
            placeholder={t("publish.rightsNotePlaceholder")}
            value={rightsNote}
            onChange={(e) => {
              setRightsNote(e.target.value);
              setRightsSaved(false);
            }}
            className="min-w-[140px] flex-1 rounded border border-slate-300 px-2 py-1 dark:border-slate-700 dark:bg-slate-950"
          />
          <button
            type="button"
            onClick={() => void handleSaveRights()}
            className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50 dark:border-slate-700"
          >
            {rightsSaved ? t("publish.saved") : t("publish.saveRights")}
          </button>
        </div>
      </div>
    </section>
  );
}
