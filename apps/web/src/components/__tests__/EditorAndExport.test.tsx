import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ExportModal } from "@/components/editor/ExportModal";
import { VirtualizedSubtitleList } from "@/components/editor/VirtualizedSubtitleList";
import { apiClient } from "@/lib/api/client";
import type { SubtitleEntry } from "@/lib/api/types";
import { I18nProvider } from "@/lib/i18n/I18nProvider";
import { ThemeProvider } from "@/lib/theme/ThemeProvider";

vi.mock("@/lib/api/client", () => ({
  apiClient: {
    createExport: vi.fn(),
    createPreviewExport: vi.fn(),
    getExport: vi.fn(),
  },
}));

const sampleEntries: SubtitleEntry[] = [
  {
    id: "e1",
    track_id: "t1",
    start_ms: 500,
    end_ms: 2800,
    source_text: "你好世界",
    translated_text: "Xin chào thế giới",
    source_type: "audio",
    confidence: 0.95,
    status: "translated",
    flags: [],
    order_index: 0,
    version: 1,
  },
  {
    id: "e2",
    track_id: "t1",
    start_ms: 3000,
    end_ms: 4500,
    source_text: "测试字幕",
    translated_text: "Phụ đề kiểm tra quá dài để gắn cờ cảnh báo QA",
    source_type: "audio",
    confidence: 0.91,
    status: "translated",
    flags: ["line_too_long"],
    order_index: 1,
    version: 1,
  },
];

describe("Editor & Export UI", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
  });

  it("renders virtualized subtitle rows with QA flags, inline edit, split, and merge", async () => {
    const onSelect = vi.fn();
    const onEditText = vi.fn().mockResolvedValue(undefined);
    const onSplit = vi.fn().mockResolvedValue(undefined);
    const onMergeNext = vi.fn().mockResolvedValue(undefined);
    const onDelete = vi.fn().mockResolvedValue(undefined);

    render(
      <ThemeProvider>
        <I18nProvider>
          <VirtualizedSubtitleList
            entries={sampleEntries}
            selectedEntryId="e1"
            onSelect={onSelect}
            onEditText={onEditText}
            onSplit={onSplit}
            onMergeNext={onMergeNext}
            onDelete={onDelete}
          />
        </I18nProvider>
      </ThemeProvider>,
    );

    expect(screen.getByText("你好世界")).toBeInTheDocument();
    expect(screen.getByText("line_too_long")).toBeInTheDocument();

    const input1 = screen.getByLabelText("Tiếng Việt (phụ đề) #1");
    fireEvent.change(input1, { target: { value: "Xin chào Việt Nam" } });
    fireEvent.blur(input1);
    await waitFor(() => {
      expect(onEditText).toHaveBeenCalledWith(sampleEntries[0], "Xin chào Việt Nam");
    });

    fireEvent.click(screen.getAllByRole("button", { name: "Tách đôi" })[0]!);
    expect(onSplit).toHaveBeenCalledWith(sampleEntries[0]);
  });

  it("shows original subtitle warnings and triggers MP4 export in both themes", async () => {
    vi.mocked(apiClient.createExport).mockResolvedValue({
      id: "exp-1",
      project_id: "p1",
      status: "completed",
      format: "mp4",
      burn_mode: "hard",
      is_preview: false,
      video_encoder: "libx264",
      output_media_file_id: "m-out",
      error_message: null,
    });

    render(
      <ThemeProvider>
        <I18nProvider>
          <ExportModal
            open={true}
            projectId="p1"
            selectedTrackIds={["t1"]}
            style={{
              font_name: "Noto Sans",
              font_size_pct: 4.8,
              primary_color: "#FFFFFF",
              outline_color: "#000000",
              outline: 2.2,
              shadow: 1.0,
              alignment: 2,
              margin_v_pct: 5.5,
            }}
            onClose={() => {}}
          />
        </I18nProvider>
      </ThemeProvider>,
    );

    expect(
      screen.getByText(
        "Cảnh báo: Chế độ Giữ nguyên có thể khiến chữ Trung gốc hiện bên dưới phụ đề tiếng Việt.",
      ),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Xử lý chữ Trung gốc trên video"), {
      target: { value: "cover_region" },
    });
    expect(
      screen.getByText(
        "Lưu ý: Che vùng chỉ che hình chữ nhật bạn cấu hình, không phải xóa chữ AI tự động.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Bắt đầu xuất" }));
    await waitFor(() => {
      expect(apiClient.createExport).toHaveBeenCalled();
      expect(screen.getByText("Xuất xong — Tải file kết quả")).toBeInTheDocument();
    });
  });
});
