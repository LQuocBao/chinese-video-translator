import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DashboardPage from "@/app/page";
import { apiClient } from "@/lib/api/client";
import type { Project } from "@/lib/api/types";
import { I18nProvider } from "@/lib/i18n/I18nProvider";
import { ThemeProvider } from "@/lib/theme/ThemeProvider";

vi.mock("@/lib/api/client", () => ({
  apiClient: {
    getHealth: vi.fn(),
    getCapabilities: vi.fn(),
    listProjects: vi.fn(),
    createProject: vi.fn(),
    archiveProject: vi.fn(),
  },
}));

const sampleProject: Project = {
  id: "00000000-0000-0000-0000-000000000001",
  name: "Phim Thử Nghiệm",
  description: "Mô tả ngắn",
  status: "draft",
  kind: "single",
  series_title: null,
  naming_template: null,
  part_label_template: "Phần {part}/{total}",
  source_language: "zh",
  target_language: "vi",
  rights_status: "own",
  rights_note: null,
  settings: {},
  created_at: "2026-12-05T00:00:00Z",
  updated_at: "2026-12-05T00:00:00Z",
  archived_at: null,
  episodes: [
    {
      id: "00000000-0000-0000-0000-000000000010",
      project_id: "00000000-0000-0000-0000-000000000001",
      episode_index: 1,
      label: "Tập 1",
      duration_ms: null,
      status: "draft",
      created_at: "2026-12-05T00:00:00Z",
      updated_at: "2026-12-05T00:00:00Z",
    },
  ],
};

function renderDashboard(): void {
  render(
    <ThemeProvider>
      <I18nProvider>
        <DashboardPage />
      </I18nProvider>
    </ThemeProvider>,
  );
}

describe("DashboardPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    vi.mocked(apiClient.getHealth).mockResolvedValue({
      status: "ok",
      api: "ok",
      database: "ok",
      worker: {
        backend: "celery_redis",
        broker_reachable: true,
        workers_online: 1,
        worker_names: ["media@host"],
        detail: "ok",
      },
    });
    vi.mocked(apiClient.getCapabilities).mockResolvedValue({
      ffmpeg: { available: true, version: "9.1" },
      ffprobe: { available: true, version: "9.1" },
      gpu: {
        available: true,
        name: "RTX 4050",
        driver_version: "616.92",
        vram_total_mib: 6141,
        vram_free_mib: 5900,
      },
      disk: { free_mb: 51200, total_mb: 256000, meets_minimum: true },
      asr_provider: "faster-whisper",
      ocr_provider: "paddleocr",
      translation_providers_configured: [],
      offline_mode: false,
    });
    vi.mocked(apiClient.listProjects).mockResolvedValue({
      items: [sampleProject],
      next_cursor: null,
      total: 1,
    });
    vi.mocked(apiClient.createProject).mockResolvedValue(sampleProject);
    vi.mocked(apiClient.archiveProject).mockResolvedValue({
      id: sampleProject.id,
      action: "archived",
      archived_at: "2026-12-05T01:00:00Z",
    });
  });

  it("renders Vietnamese default UI, switches to English, and toggles light/dark theme", async () => {
    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Danh sách dự án")).toBeInTheDocument();
      expect(screen.getByText("Phim Thử Nghiệm")).toBeInTheDocument();
    });

    // Switch language VI -> EN
    fireEvent.click(screen.getByRole("button", { name: "Ngôn ngữ" }));
    expect(screen.getByRole("heading", { name: "Projects" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");

    // Toggle dark -> light -> dark
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Light theme" }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("creates and archives a project through API client", async () => {
    renderDashboard();
    await waitFor(() => expect(screen.getByText("Phim Thử Nghiệm")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Tạo dự án mới" }));
    fireEvent.change(screen.getByLabelText("Tên dự án"), {
      target: { value: "Bộ Phim Mới" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Tạo dự án" }));

    await waitFor(() => {
      expect(apiClient.createProject).toHaveBeenCalledWith({
        name: "Bộ Phim Mới",
        description: null,
        kind: "single",
        rights_status: "unspecified",
      });
    });

    fireEvent.click(screen.getByRole("button", { name: "Lưu trữ" }));
    await waitFor(() => {
      expect(apiClient.archiveProject).toHaveBeenCalledWith(sampleProject.id);
    });
  });
});
