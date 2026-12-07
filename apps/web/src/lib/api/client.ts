import type {
  ApiErrorEnvelope,
  AutoSplitResponse,
  BatchExportResponse,
  BatchExportStatusResponse,
  CapabilitiesResponse,
  Clip,
  EpisodeSummary,
  ExportJob,
  ExportPreset,
  ExportValidationResponse,
  HealthResponse,
  JobFanoutResponse,
  MediaFile,
  MediaListResponse,
  PostMetadata,
  PostMetadataSuggestResponse,
  ProcessingJob,
  Project,
  ProjectCreateInput,
  ProjectDeleteResponse,
  ProjectListResponse,
  RegionMaskInput,
  RightsStatus,
  SeriesStatusResponse,
  StylePreset,
  SubtitleEntry,
  SubtitleEntryListResponse,
  SubtitleStyleSettings,
  SubtitleTrackListResponse,
  TranslationSettingsResponse,
} from "./types";

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(`/api/proxy${path}`, {
    ...init,
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    let code = "HTTP_ERROR";
    let message = `Request failed (${response.status})`;
    try {
      const data = (await response.json()) as Partial<ApiErrorEnvelope>;
      if (data.error?.code) code = data.error.code;
      if (data.error?.message) message = data.error.message;
    } catch {
      // Non-JSON error body
    }
    throw new ApiClientError(code, message, response.status);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return apiFetch<HealthResponse>("/health");
  },

  getCapabilities(): Promise<CapabilitiesResponse> {
    return apiFetch<CapabilitiesResponse>("/system/capabilities");
  },

  getTranslationSettings(): Promise<TranslationSettingsResponse> {
    return apiFetch<TranslationSettingsResponse>("/settings/translation");
  },

  listProjects(params?: {
    includeArchived?: boolean;
    search?: string;
  }): Promise<ProjectListResponse> {
    const query = new URLSearchParams();
    if (params?.includeArchived) query.set("include_archived", "true");
    if (params?.search?.trim()) query.set("search", params.search.trim());
    const qs = query.toString();
    return apiFetch<ProjectListResponse>(`/projects${qs ? `?${qs}` : ""}`);
  },

  getProject(projectId: string): Promise<Project> {
    return apiFetch<Project>(`/projects/${encodeURIComponent(projectId)}`);
  },

  createProject(payload: ProjectCreateInput): Promise<Project> {
    return apiFetch<Project>("/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  archiveProject(projectId: string): Promise<ProjectDeleteResponse> {
    return apiFetch<ProjectDeleteResponse>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    });
  },

  listMedia(projectId: string): Promise<MediaListResponse> {
    return apiFetch<MediaListResponse>(`/projects/${encodeURIComponent(projectId)}/media`);
  },

  uploadMedia(projectId: string, file: File): Promise<MediaFile> {
    const fd = new FormData();
    fd.append("file", file);
    return apiFetch<MediaFile>(`/projects/${encodeURIComponent(projectId)}/media/upload`, {
      method: "POST",
      body: fd,
    });
  },

  enqueueProxy(mediaId: string): Promise<ProcessingJob> {
    return apiFetch<ProcessingJob>(`/media/${encodeURIComponent(mediaId)}/proxy`, {
      method: "POST",
      body: JSON.stringify({}),
    });
  },

  enqueueAsr(projectId: string): Promise<JobFanoutResponse> {
    return apiFetch<JobFanoutResponse>(
      `/projects/${encodeURIComponent(projectId)}/recognition/asr`,
      { method: "POST", body: JSON.stringify({}) },
    );
  },

  enqueueOcr(projectId: string): Promise<JobFanoutResponse> {
    return apiFetch<JobFanoutResponse>(
      `/projects/${encodeURIComponent(projectId)}/recognition/ocr`,
      { method: "POST", body: JSON.stringify({ roi_mode: "bottom_band" }) },
    );
  },

  getJob(jobId: string): Promise<ProcessingJob> {
    return apiFetch<ProcessingJob>(`/jobs/${encodeURIComponent(jobId)}`);
  },

  listTracks(projectId: string): Promise<SubtitleTrackListResponse> {
    return apiFetch<SubtitleTrackListResponse>(
      `/projects/${encodeURIComponent(projectId)}/tracks`,
    );
  },

  listEntries(trackId: string): Promise<SubtitleEntryListResponse> {
    return apiFetch<SubtitleEntryListResponse>(
      `/tracks/${encodeURIComponent(trackId)}/entries?limit=500`,
    );
  },

  patchEntry(
    entryId: string,
    version: number,
    payload: {
      start_ms?: number;
      end_ms?: number;
      translated_text?: string;
      status?: string;
      restore?: boolean;
    },
  ): Promise<SubtitleEntry> {
    return apiFetch<SubtitleEntry>(`/entries/${encodeURIComponent(entryId)}`, {
      method: "PATCH",
      headers: { "If-Match": String(version) },
      body: JSON.stringify(payload),
    });
  },

  splitEntry(entryId: string, splitAtMs: number): Promise<{ first: SubtitleEntry; second: SubtitleEntry }> {
    return apiFetch<{ first: SubtitleEntry; second: SubtitleEntry }>(
      `/entries/${encodeURIComponent(entryId)}/split`,
      {
        method: "POST",
        body: JSON.stringify({ split_at_ms: splitAtMs }),
      },
    );
  },

  mergeEntry(entryId: string, otherEntryId: string): Promise<SubtitleEntry> {
    return apiFetch<SubtitleEntry>(`/entries/${encodeURIComponent(entryId)}/merge`, {
      method: "POST",
      body: JSON.stringify({ other_entry_id: otherEntryId }),
    });
  },

  bulkShiftTrack(trackId: string, shiftMs: number): Promise<{ updated_count: number }> {
    return apiFetch<{ updated_count: number }>(
      `/tracks/${encodeURIComponent(trackId)}/entries/bulk`,
      {
        method: "POST",
        body: JSON.stringify({ shift_ms: shiftMs }),
      },
    );
  },

  translateTrack(trackId: string, cloudPrivacyConfirmed: boolean): Promise<{ id: string; status: string }> {
    return apiFetch<{ id: string; status: string }>(
      `/tracks/${encodeURIComponent(trackId)}/translate`,
      {
        method: "POST",
        body: JSON.stringify({ cloud_privacy_confirmed: cloudPrivacyConfirmed }),
      },
    );
  },

  createExport(
    projectId: string,
    payload: {
      selected_track_ids: string[];
      format: "srt" | "ass" | "mp4";
      burn_mode: "hard" | "soft_mux";
      original_subtitle_mode: "keep" | "cover_region" | "disable_embedded";
      use_nvenc: boolean;
      style_settings: SubtitleStyleSettings;
      region_masks?: Array<{ x: number; y: number; w: number; h: number; fill: string }>;
    },
  ): Promise<ExportJob> {
    return apiFetch<ExportJob>(`/projects/${encodeURIComponent(projectId)}/exports`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  createPreviewExport(
    projectId: string,
    payload: {
      selected_track_ids: string[];
      start_ms: number;
      duration_ms: number;
      original_subtitle_mode: "keep" | "cover_region" | "disable_embedded";
      use_nvenc: boolean;
      style_settings: SubtitleStyleSettings;
    },
  ): Promise<ExportJob> {
    return apiFetch<ExportJob>(`/projects/${encodeURIComponent(projectId)}/exports/preview`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getExport(exportId: string): Promise<ExportJob> {
    return apiFetch<ExportJob>(`/exports/${encodeURIComponent(exportId)}`);
  },

  updateProject(
    projectId: string,
    payload: {
      name?: string;
      rights_status?: RightsStatus;
      rights_note?: string | null;
    },
  ): Promise<Project> {
    return apiFetch<Project>(`/projects/${encodeURIComponent(projectId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listClips(projectId: string, episodeId?: string): Promise<Clip[]> {
    const qs = episodeId ? `?episode_id=${encodeURIComponent(episodeId)}` : "";
    return apiFetch<Clip[]>(`/projects/${encodeURIComponent(projectId)}/clips${qs}`);
  },

  createClip(
    projectId: string,
    payload: {
      episode_id?: string;
      name: string;
      title?: string | null;
      start_ms: number;
      end_ms: number;
      review_status?: "proposed" | "approved" | "rejected";
      cover_regions?: RegionMaskInput[];
      auto_snap_subtitles?: boolean;
    },
  ): Promise<Clip> {
    return apiFetch<Clip>(`/projects/${encodeURIComponent(projectId)}/clips`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateClip(
    clipId: string,
    payload: {
      name?: string;
      title?: string | null;
      start_ms?: number;
      end_ms?: number;
      review_status?: "proposed" | "approved" | "rejected";
      cover_regions?: RegionMaskInput[];
      auto_snap_subtitles?: boolean;
    },
  ): Promise<Clip> {
    return apiFetch<Clip>(`/clips/${encodeURIComponent(clipId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deleteClip(clipId: string): Promise<void> {
    return apiFetch<void>(`/clips/${encodeURIComponent(clipId)}`, { method: "DELETE" });
  },

  listExportPresets(): Promise<ExportPreset[]> {
    return apiFetch<ExportPreset[]>("/export-presets");
  },

  listStylePresets(): Promise<StylePreset[]> {
    return apiFetch<StylePreset[]>("/style-presets");
  },

  validateExport(
    projectId: string,
    payload: {
      clip_ids: string[];
      selected_track_ids: string[];
      preset_id?: string | null;
      burn_mode: "hard" | "soft_mux";
      original_subtitle_mode: "keep" | "cover_region" | "disable_embedded";
      region_masks: RegionMaskInput[];
      style_settings: SubtitleStyleSettings;
    },
  ): Promise<ExportValidationResponse> {
    return apiFetch<ExportValidationResponse>(
      `/projects/${encodeURIComponent(projectId)}/exports/validate`,
      { method: "POST", body: JSON.stringify(payload) },
    );
  },

  createBatchExport(
    projectId: string,
    payload: {
      clip_ids: string[];
      selected_track_ids: string[];
      preset_id?: string | null;
      burn_mode: "hard" | "soft_mux";
      original_subtitle_mode: "keep" | "cover_region" | "disable_embedded";
      region_masks: RegionMaskInput[];
      style_settings: SubtitleStyleSettings;
      use_nvenc: boolean;
      validation_ack: Record<string, unknown>;
      burn_part_label?: boolean;
      skip_completed?: boolean;
    },
  ): Promise<BatchExportResponse> {
    return apiFetch<BatchExportResponse>(
      `/projects/${encodeURIComponent(projectId)}/exports/batch`,
      { method: "POST", body: JSON.stringify(payload) },
    );
  },

  getBatchStatus(batchId: string): Promise<BatchExportStatusResponse> {
    return apiFetch<BatchExportStatusResponse>(
      `/export-batches/${encodeURIComponent(batchId)}`,
    );
  },

  listPostMetadata(projectId: string, clipId?: string): Promise<PostMetadata[]> {
    const qs = clipId ? `?clip_id=${encodeURIComponent(clipId)}` : "";
    return apiFetch<PostMetadata[]>(
      `/projects/${encodeURIComponent(projectId)}/post-metadata${qs}`,
    );
  },

  upsertPostMetadata(
    projectId: string,
    payload: {
      clip_id?: string | null;
      platform_label: string;
      title: string;
      description: string;
      hashtags: string[];
      status: "draft" | "ready" | "published";
    },
  ): Promise<PostMetadata> {
    return apiFetch<PostMetadata>(`/projects/${encodeURIComponent(projectId)}/post-metadata`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  suggestPostMetadata(
    projectId: string,
    payload: { clip_id?: string | null; episode_id?: string | null; platform_label: string },
  ): Promise<PostMetadataSuggestResponse> {
    return apiFetch<PostMetadataSuggestResponse>(
      `/projects/${encodeURIComponent(projectId)}/post-metadata/suggest`,
      { method: "POST", body: JSON.stringify(payload) },
    );
  },

  importSeriesFolder(
    projectId: string,
    folderPath: string,
  ): Promise<{ episodes: EpisodeSummary[]; imported_count: number }> {
    return apiFetch<{ episodes: EpisodeSummary[]; imported_count: number }>(
      `/projects/${encodeURIComponent(projectId)}/episodes/import-folder`,
      { method: "POST", body: JSON.stringify({ folder_path: folderPath }) },
    );
  },

  reorderEpisodes(projectId: string, episodeIds: string[]): Promise<EpisodeSummary[]> {
    return apiFetch<EpisodeSummary[]>(
      `/projects/${encodeURIComponent(projectId)}/episodes/reorder`,
      { method: "PATCH", body: JSON.stringify({ episode_ids: episodeIds }) },
    );
  },

  getSeriesStatus(projectId: string): Promise<SeriesStatusResponse> {
    return apiFetch<SeriesStatusResponse>(
      `/projects/${encodeURIComponent(projectId)}/series/status`,
    );
  },

  autoSplitProject(
    projectId: string,
    payload: {
      min_ms: number;
      target_ms: number;
      max_ms: number;
      padding_ms: number;
      detect_media_signals?: boolean;
    },
  ): Promise<AutoSplitResponse> {
    return apiFetch<AutoSplitResponse>(
      `/projects/${encodeURIComponent(projectId)}/auto-split`,
      { method: "POST", body: JSON.stringify(payload) },
    );
  },

  bulkReviewClips(
    projectId: string,
    clipIds: string[],
    reviewStatus: "approved" | "rejected" | "proposed",
  ): Promise<{ updated_count: number; clips: Clip[] }> {
    return apiFetch<{ updated_count: number; clips: Clip[] }>(
      `/projects/${encodeURIComponent(projectId)}/clips/bulk-review`,
      {
        method: "POST",
        body: JSON.stringify({ clip_ids: clipIds, review_status: reviewStatus }),
      },
    );
  },
};
