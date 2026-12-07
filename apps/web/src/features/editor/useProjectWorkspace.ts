"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiClient } from "@/lib/api/client";
import type {
  Clip,
  ExportPreset,
  MediaFile,
  Project,
  SeriesStatusResponse,
  StylePreset,
  SubtitleEntry,
  SubtitleStyleSettings,
  SubtitleTrack,
} from "@/lib/api/types";

export interface UndoOperation {
  entryId: string;
  prevVersion: number;
  prevText: string | null;
  nextText: string | null;
}

export interface WorkspaceState {
  project: Project | null;
  mediaList: MediaFile[];
  tracks: SubtitleTrack[];
  clips: Clip[];
  seriesStatus: SeriesStatusResponse | null;
  exportPresets: ExportPreset[];
  stylePresets: StylePreset[];
  activeTrackId: string | null;
  visibleTrackIds: string[];
  entries: SubtitleEntry[];
  selectedEntryId: string | null;
  search: string;
  qaFilter: "all" | "flagged" | "untranslated";
  saveState: "idle" | "saving" | "error";
  loading: boolean;
  busyAction: string | null;
  error: string | null;
  style: SubtitleStyleSettings;
  canUndo: boolean;
  canRedo: boolean;
  setActiveTrackId: (id: string) => void;
  toggleTrackVisibility: (id: string) => void;
  setSelectedEntryId: (id: string | null) => void;
  setSearch: (q: string) => void;
  setQaFilter: (f: "all" | "flagged" | "untranslated") => void;
  setStyle: (next: SubtitleStyleSettings) => void;
  setProject: (next: Project) => void;
  refreshClips: () => Promise<void>;
  refresh: () => Promise<void>;
  uploadVideo: (file: File) => Promise<void>;
  runAsr: () => Promise<void>;
  runOcr: () => Promise<void>;
  runTranslate: (confirmed: boolean) => Promise<void>;
  editEntryText: (entry: SubtitleEntry, nextText: string) => Promise<void>;
  splitEntry: (entry: SubtitleEntry) => Promise<void>;
  mergeWithNext: (entry: SubtitleEntry) => Promise<void>;
  deleteEntry: (entry: SubtitleEntry) => Promise<void>;
  bulkShift: (offsetMs: number) => Promise<void>;
  undo: () => Promise<void>;
  redo: () => Promise<void>;
}

const DEFAULT_STYLE: SubtitleStyleSettings = {
  font_name: "Noto Sans",
  font_size_pct: 4.8,
  primary_color: "#FFFFFF",
  outline_color: "#000000",
  outline: 2.2,
  shadow: 1.0,
  alignment: 2,
  margin_v_pct: 5.5,
};

export function useProjectWorkspace(projectId: string): WorkspaceState {
  const [project, setProject] = useState<Project | null>(null);
  const [mediaList, setMediaList] = useState<MediaFile[]>([]);
  const [tracks, setTracks] = useState<SubtitleTrack[]>([]);
  const [clips, setClips] = useState<Clip[]>([]);
  const [seriesStatus, setSeriesStatus] = useState<SeriesStatusResponse | null>(null);
  const [exportPresets, setExportPresets] = useState<ExportPreset[]>([]);
  const [stylePresets, setStylePresets] = useState<StylePreset[]>([]);
  const [activeTrackId, setActiveTrackId] = useState<string | null>(null);
  const [visibleTrackIds, setVisibleTrackIds] = useState<string[]>([]);
  const [entries, setEntries] = useState<SubtitleEntry[]>([]);
  const [selectedEntryId, setSelectedEntryId] = useState<string | null>(null);
  const [search, setSearch] = useState<string>("");
  const [qaFilter, setQaFilter] = useState<"all" | "flagged" | "untranslated">("all");
  const [saveState, setSaveState] = useState<"idle" | "saving" | "error">("idle");
  const [loading, setLoading] = useState<boolean>(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [style, setStyle] = useState<SubtitleStyleSettings>(DEFAULT_STYLE);
  const [undoStack, setUndoStack] = useState<UndoOperation[]>([]);
  const [redoStack, setRedoStack] = useState<UndoOperation[]>([]);

  const loadEntries = useCallback(async (trackId: string) => {
    const res = await apiClient.listEntries(trackId);
    setEntries(res.items);
  }, []);

  const refreshClips = useCallback(async () => {
    const cls = await apiClient.listClips(projectId);
    setClips(cls);
  }, [projectId]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [proj, med, trk, cls, serSt, expP, styP] = await Promise.all([
        apiClient.getProject(projectId),
        apiClient.listMedia(projectId),
        apiClient.listTracks(projectId),
        apiClient.listClips(projectId),
        apiClient.getSeriesStatus(projectId),
        apiClient.listExportPresets(),
        apiClient.listStylePresets(),
      ]);
      setProject(proj);
      setMediaList(med.items);
      setTracks(trk.items);
      setClips(cls);
      setSeriesStatus(serSt);
      setExportPresets(expP);
      setStylePresets(styP);

      const defaultVisible = trk.items.filter((t) => t.is_visible_default).map((t) => t.id);
      setVisibleTrackIds((prev) => (prev.length > 0 ? prev : defaultVisible));

      const nextActive =
        activeTrackId && trk.items.some((t) => t.id === activeTrackId)
          ? activeTrackId
          : (trk.items[0]?.id ?? null);
      setActiveTrackId(nextActive);
      if (nextActive) {
        await loadEntries(nextActive);
      } else {
        setEntries([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "LOAD_ERROR");
    } finally {
      setLoading(false);
    }
  }, [projectId, activeTrackId, loadEntries]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (activeTrackId) {
      void loadEntries(activeTrackId);
    }
  }, [activeTrackId, loadEntries]);

  const toggleTrackVisibility = useCallback((id: string) => {
    setVisibleTrackIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }, []);

  const pollJobUntilDone = useCallback(
    async (jobId: string) => {
      for (let i = 0; i < 120; i += 1) {
        await new Promise((r) => setTimeout(r, 1500));
        const job = await apiClient.getJob(jobId);
        if (job.status === "completed") {
          await refresh();
          return;
        }
        if (job.status === "failed" || job.status === "cancelled") {
          setError(job.error_message ?? `Job ${job.status}`);
          return;
        }
      }
    },
    [refresh],
  );

  const uploadVideo = useCallback(
    async (file: File) => {
      setBusyAction("upload");
      setError(null);
      try {
        const media = await apiClient.uploadMedia(projectId, file);
        const proxyJob = await apiClient.enqueueProxy(media.id);
        await pollJobUntilDone(proxyJob.id);
      } catch (err) {
        setError(err instanceof Error ? err.message : "UPLOAD_ERROR");
      } finally {
        setBusyAction(null);
      }
    },
    [projectId, pollJobUntilDone],
  );

  const runAsr = useCallback(async () => {
    setBusyAction("asr");
    setError(null);
    try {
      const fan = await apiClient.enqueueAsr(projectId);
      if (fan.jobs[0]) await pollJobUntilDone(fan.jobs[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ASR_ERROR");
    } finally {
      setBusyAction(null);
    }
  }, [projectId, pollJobUntilDone]);

  const runOcr = useCallback(async () => {
    setBusyAction("ocr");
    setError(null);
    try {
      const fan = await apiClient.enqueueOcr(projectId);
      if (fan.jobs[0]) await pollJobUntilDone(fan.jobs[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "OCR_ERROR");
    } finally {
      setBusyAction(null);
    }
  }, [projectId, pollJobUntilDone]);

  const runTranslate = useCallback(
    async (confirmed: boolean) => {
      if (!activeTrackId) return;
      setBusyAction("translate");
      setError(null);
      try {
        await apiClient.translateTrack(activeTrackId, confirmed);
        await loadEntries(activeTrackId);
      } catch (err) {
        setError(err instanceof Error ? err.message : "TRANSLATE_ERROR");
      } finally {
        setBusyAction(null);
      }
    },
    [activeTrackId, loadEntries],
  );

  const editEntryText = useCallback(async (entry: SubtitleEntry, nextText: string) => {
    if ((entry.translated_text ?? "") === nextText) return;
    setSaveState("saving");
    try {
      const updated = await apiClient.patchEntry(entry.id, entry.version, {
        translated_text: nextText,
      });
      setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
      setUndoStack((prev) => [
        ...prev,
        {
          entryId: entry.id,
          prevVersion: updated.version,
          prevText: entry.translated_text,
          nextText,
        },
      ]);
      setRedoStack([]);
      setSaveState("idle");
    } catch {
      setSaveState("error");
    }
  }, []);

  const splitEntry = useCallback(
    async (entry: SubtitleEntry) => {
      const mid = Math.floor((entry.start_ms + entry.end_ms) / 2);
      if (mid <= entry.start_ms || mid >= entry.end_ms) return;
      setSaveState("saving");
      try {
        await apiClient.splitEntry(entry.id, mid);
        if (activeTrackId) await loadEntries(activeTrackId);
        setSaveState("idle");
      } catch {
        setSaveState("error");
      }
    },
    [activeTrackId, loadEntries],
  );

  const mergeWithNext = useCallback(
    async (entry: SubtitleEntry) => {
      const idx = entries.findIndex((e) => e.id === entry.id);
      const next = idx >= 0 ? entries[idx + 1] : undefined;
      if (!next) return;
      setSaveState("saving");
      try {
        await apiClient.mergeEntry(entry.id, next.id);
        if (activeTrackId) await loadEntries(activeTrackId);
        setSaveState("idle");
      } catch {
        setSaveState("error");
      }
    },
    [entries, activeTrackId, loadEntries],
  );

  const deleteEntry = useCallback(
    async (entry: SubtitleEntry) => {
      setSaveState("saving");
      try {
        await apiClient.patchEntry(entry.id, entry.version, { status: "ignored" });
        if (activeTrackId) await loadEntries(activeTrackId);
        setSaveState("idle");
      } catch {
        setSaveState("error");
      }
    },
    [activeTrackId, loadEntries],
  );

  const bulkShift = useCallback(
    async (offsetMs: number) => {
      if (!activeTrackId) return;
      setSaveState("saving");
      try {
        await apiClient.bulkShiftTrack(activeTrackId, offsetMs);
        await loadEntries(activeTrackId);
        setSaveState("idle");
      } catch {
        setSaveState("error");
      }
    },
    [activeTrackId, loadEntries],
  );

  const undo = useCallback(async () => {
    const op = undoStack[undoStack.length - 1];
    if (!op) return;
    setSaveState("saving");
    try {
      const updated = await apiClient.patchEntry(op.entryId, op.prevVersion, {
        translated_text: op.prevText ?? "",
      });
      setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
      setUndoStack((prev) => prev.slice(0, -1));
      setRedoStack((prev) => [...prev, { ...op, prevVersion: updated.version }]);
      setSaveState("idle");
    } catch {
      setSaveState("error");
    }
  }, [undoStack]);

  const redo = useCallback(async () => {
    const op = redoStack[redoStack.length - 1];
    if (!op) return;
    setSaveState("saving");
    try {
      const updated = await apiClient.patchEntry(op.entryId, op.prevVersion, {
        translated_text: op.nextText ?? "",
      });
      setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
      setRedoStack((prev) => prev.slice(0, -1));
      setUndoStack((prev) => [...prev, { ...op, prevVersion: updated.version }]);
      setSaveState("idle");
    } catch {
      setSaveState("error");
    }
  }, [redoStack]);

  const filteredEntries = useMemo(() => {
    const q = search.trim().toLowerCase();
    return entries.filter((e) => {
      if (qaFilter === "flagged" && e.flags.length === 0) return false;
      if (qaFilter === "untranslated" && (e.translated_text ?? "").trim().length > 0) return false;
      if (q) {
        const hay = `${e.source_text ?? ""} ${e.translated_text ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [entries, search, qaFilter]);

  return {
    project,
    mediaList,
    tracks,
    clips,
    seriesStatus,
    exportPresets,
    stylePresets,
    activeTrackId,
    visibleTrackIds,
    entries: filteredEntries,
    selectedEntryId,
    search,
    qaFilter,
    saveState,
    loading,
    busyAction,
    error,
    style,
    canUndo: undoStack.length > 0,
    canRedo: redoStack.length > 0,
    setActiveTrackId,
    toggleTrackVisibility,
    setSelectedEntryId,
    setSearch,
    setQaFilter,
    setStyle,
    setProject,
    refreshClips,
    refresh,
    uploadVideo,
    runAsr,
    runOcr,
    runTranslate,
    editEntryText,
    splitEntry,
    mergeWithNext,
    deleteEntry,
    bulkShift,
    undo,
    redo,
  };
}
