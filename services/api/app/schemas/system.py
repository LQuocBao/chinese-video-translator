from __future__ import annotations

from pydantic import BaseModel


class WorkerHealthResponse(BaseModel):
    backend: str
    broker_reachable: bool
    workers_online: int
    worker_names: list[str]
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str
    api: str
    database: str
    worker: WorkerHealthResponse


class BinaryCapabilityResponse(BaseModel):
    available: bool
    version: str | None


class GpuCapabilityResponse(BaseModel):
    available: bool
    name: str | None
    driver_version: str | None
    vram_total_mib: int | None
    vram_free_mib: int | None


class DiskCapabilityResponse(BaseModel):
    free_mb: int | None
    total_mb: int | None
    meets_minimum: bool


class CapabilitiesResponse(BaseModel):
    ffmpeg: BinaryCapabilityResponse
    ffprobe: BinaryCapabilityResponse
    gpu: GpuCapabilityResponse
    disk: DiskCapabilityResponse
    asr_provider: str
    ocr_provider: str
    translation_providers_configured: list[str]
    offline_mode: bool
