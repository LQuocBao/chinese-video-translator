export type ProjectKind = "single" | "series";
export type RightsStatus = "own" | "licensed" | "other" | "unspecified";

export interface EpisodeSummary {
  id: string;
  project_id: string;
  episode_index: number;
  label: string;
  duration_ms: number | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface Project {
  id: string;
  name: string;
  description: string | null;
  status: string;
  kind: ProjectKind;
  series_title: string | null;
  naming_template: string | null;
  part_label_template: string | null;
  source_language: string;
  target_language: string;
  rights_status: RightsStatus;
  rights_note: string | null;
  settings: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
  episodes: EpisodeSummary[];
}

export interface ProjectCreateInput {
  name: string;
  description?: string | null;
  kind: ProjectKind;
  rights_status: RightsStatus;
}

export interface ProjectListResponse {
  items: Project[];
  next_cursor: string | null;
  total: number;
}

export interface ProjectDeleteResponse {
  id: string;
  action: "archived" | "deleted";
  archived_at: string | null;
}

export interface MediaFile {
  id: string;
  project_id: string;
  episode_id: string | null;
  role: string;
  original_name: string;
  storage_key: string;
  mime_type: string | null;
  size_bytes: number;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  video_codec: string | null;
  audio_codec: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface MediaListResponse {
  items: MediaFile[];
  total: number;
}

export interface ProcessingJob {
  id: string;
  project_id: string;
  episode_id: string | null;
  job_type: string;
  status: string;
  progress_percent: number | null;
  current_stage: string | null;
  error_message: string | null;
}

export interface JobFanoutResponse {
  jobs: ProcessingJob[];
  total: number;
}

export interface SubtitleTrack {
  id: string;
  project_id: string;
  episode_id: string | null;
  track_type: string;
  language: string;
  label: string;
  is_visible_default: boolean;
  source_kind: string;
}

export interface SubtitleTrackListResponse {
  items: SubtitleTrack[];
  total: number;
}

export interface SubtitleEntry {
  id: string;
  track_id: string;
  start_ms: number;
  end_ms: number;
  source_text: string | null;
  translated_text: string | null;
  source_type: string;
  confidence: number | null;
  status: string;
  flags: string[];
  order_index: number;
  version: number;
}

export interface SubtitleEntryListResponse {
  items: SubtitleEntry[];
  next_cursor: string | null;
  total: number;
}

export interface SubtitleStyleSettings {
  font_name: string;
  font_size_pct: number;
  primary_color: string;
  outline_color: string;
  outline: number;
  shadow: number;
  alignment: number;
  margin_v_pct: number;
}

export interface ExportJob {
  id: string;
  project_id: string;
  status: string;
  format: "srt" | "ass" | "mp4";
  burn_mode: "hard" | "soft_mux";
  is_preview: boolean;
  video_encoder: string | null;
  output_media_file_id: string | null;
  error_message: string | null;
}

export interface ProviderHealthItem {
  provider_name: string;
  is_cloud: boolean;
  configured: boolean;
  available: boolean;
  status: string;
  model_name: string | null;
  detail: string | null;
}

export interface TranslationSettingsResponse {
  default_provider: string;
  providers: ProviderHealthItem[];
}

export interface WorkerHealth {
  backend: string;
  broker_reachable: boolean;
  workers_online: number;
  worker_names: string[];
  detail: string | null;
}

export interface HealthResponse {
  status: string;
  api: string;
  database: string;
  worker: WorkerHealth;
}

export interface BinaryCapability {
  available: boolean;
  version: string | null;
}

export interface GpuCapability {
  available: boolean;
  name: string | null;
  driver_version: string | null;
  vram_total_mib: number | null;
  vram_free_mib: number | null;
}

export interface DiskCapability {
  free_mb: number | null;
  total_mb: number | null;
  meets_minimum: boolean;
}

export interface CapabilitiesResponse {
  ffmpeg: BinaryCapability;
  ffprobe: BinaryCapability;
  gpu: GpuCapability;
  disk: DiskCapability;
  asr_provider: string;
  ocr_provider: string;
  translation_providers_configured: string[];
  offline_mode: boolean;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  };
}
