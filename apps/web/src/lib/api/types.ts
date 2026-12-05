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
