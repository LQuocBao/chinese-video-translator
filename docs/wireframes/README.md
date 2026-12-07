# Wireframe Phác Thảo Giao Diện (Low-Fidelity) — Phase 5

> Tài liệu này phác thảo bố cục 4 màn hình cốt lõi theo `docs/UI_UX_SPECIFICATION.md` để bạn duyệt trước khi code giao diện Phase 5. Mọi màn hình đều hỗ trợ **Tiếng Việt (mặc định) / English**, **Theme Sáng & Tối**, và không bị tràn ngang trên màn hình laptop phổ thông.

---

## 1. Màn hình Không gian làm việc (Project Workspace)

### 1A. Nguồn video Ngang (Landscape 16:9)
```text
+---------------------------------------------------------------------------------------------------+
| [< Dự án]  Tên Dự Án (Tập 1 v)   | Trạng thái: Đã lưu   | [ASR] [OCR] [Dịch] | [Xuất Video] [VI] [☀/🌙] |
+------------------------------------+--------------------------------------------------------------+
|  TRÌNH PHÁT VIDEO PROXY + JASSUB   |  TRÌNH SỬA PHỤ ĐỀ (Danh sách ảo hóa - Virtualized)          |
|  +------------------------------+  |  Track: [x] Lời thoại (ASR)  [ ] Chữ trên hình (OCR)         |
|  |                              |  |  Tìm: [________________]  Lọc: [Tất cả v] [Cảnh báo QA v]   |
|  |        [ Video 16:9 ]        |  |  Công cụ: [Dịch chọn] [Dời giờ] [Tìm/Thay] [Hoàn tác] [Làm lại]|
|  |                              |  +--------------------------------------------------------------+
|  |   Xin chào! Phụ đề Việt      |  | #1 | 00:00.500 - 00:02.800 | ASR | [Cờ: Không]               |
|  +------------------------------+  |  | Trung: 你好，欢迎收看                                      |
|  [▶/⏸] 00:12.4 / 05:30.0  [1.0x v] |  | Việt : [Xin chào, chào mừng bạn đón xem________] [Tách][Gộp]|
|                                    +--------------------------------------------------------------+
|  TÙY CHỈNH KIỂU CHỮ (Cập nhật live)| #2 | 00:03.000 - 00:05.200 | ASR | [⚠ Quá dài (45 ký tự)]   |
|  Font: [Noto Sans v] Cỡ: [5%]      |  | Trung: 今天我们继续讲这个故事                              |
|  Màu: [#FFFFFF] Viền: [2] Vị trí   |  | Việt : [Hôm nay chúng ta tiếp tục kể câu chuyện này]       |
+------------------------------------+--------------------------------------------------------------+
|  TIMELINE (Con trỏ phát | Sóng âm Waveform | Làn Lời thoại (ASR) | Làn Chữ trên hình (OCR))       |
+---------------------------------------------------------------------------------------------------+
```

### 1B. Nguồn video Dọc (Portrait 9:16)
```text
+---------------------------------------------------------------------------------------------------+
| [< Dự án]  Tên Dự Án (Tập 1 v)   | Trạng thái: Đang lưu... | [ASR] [OCR] [Dịch] | [Xuất Video]      |
+-------------------------+-------------------------------------------------------------------------+
|   VIDEO DỌC (9:16)      |  TRÌNH SỬA PHỤ ĐỀ (Chiếm phần rộng hơn bên phải)                        |
|   +---------------+     |  Track: [x] Lời thoại (ASR)  [x] Chữ trên hình (OCR)                    |
|   |               |     |  Tìm: [________________]  Lọc: [Tất cả v]  [Hoàn tác] [Làm lại]          |
|   |   [ 9:16 ]    |     +-------------------------------------------------------------------------+
|   |               |     |  #1 | 00:01.000 - 00:03.200 | ASR |                                     |
|   |  Phụ đề Việt  |     |  | Trung: ...  | Việt: [...]                                            |
|   +---------------+     +-------------------------------------------------------------------------+
|   [▶/⏸] 00:02.0 / 01:15 |  KIỂU CHỮ LIVE: Font [Noto Sans v] | Cỡ [5%] | Lề dưới [12% cho video dọc]|
+-------------------------+-------------------------------------------------------------------------+
|  TIMELINE (Sóng âm + Làn ASR + Làn OCR)                                                           |
+---------------------------------------------------------------------------------------------------+
```

---

## 2. Hộp thoại Tạo Dự án & Nhập Video (New Project / Import Flow)
```text
+---------------------------------------------------------------+
| Tạo dự án mới & Nhập video                                [X] |
+---------------------------------------------------------------+
| 1. Tên dự án: [_____________________________________________] |
| 2. Loại:      (•) Video đơn lẻ    ( ) Bộ phim (Series)        |
| 3. Nguồn video: [Chọn tệp tải lên] hoặc [Đường dẫn cục bộ]   |
|    -> Metadata (sau khi đọc ffprobe):                         |
|       Kích thước hiển thị: 1080x1920 (Dọc) | Thời lượng: 02:15|
|       Luồng âm thanh: [Stream #1 - Tiếng Trung (aac) v]       |
|       Phụ đề nhúng:   [Phát hiện 1 luồng (mov_text)]          |
| 4. Tùy chọn nhận diện ban đầu:                                |
|    [x] Giọng nói (ASR)   [x] Chữ trên hình (OCR - Bottom Band)|
|                                      [ Hủy ]  [ Tạo & Phân tích ] |
+---------------------------------------------------------------+
```

---

## 3. Hộp thoại Xuất Video (Export Dialog)
```text
+-----------------------------------------------------------------------+
| Xuất phụ đề & Video                                               [X] |
+-----------------------------------------------------------------------+
| Định dạng:  ( ) SRT   ( ) ASS   (•) MP4                               |
| Chế độ MP4: (•) Đốt cứng phụ đề (Hard-sub)  ( ) Gắn luồng mềm (Soft)  |
| Bộ mã hóa:  (•) Tự động (NVENC GPU nếu có)  ( ) CPU (libx264)         |
| Track xuất: [x] Lời thoại (ASR)   [ ] Chữ trên hình (OCR)             |
| Kích thước đầu ra: Giữ nguyên tỷ lệ nguồn (chỉ đọc, không cắt/thêm viền)|
|                                                                       |
| Xử lý chữ Trung gốc:                                                  |
|   (•) Giữ nguyên (Keep) — [⚠ Lưu ý: chữ Trung gốc có thể hiện dưới phụ đề] |
|   ( ) Che vùng chọn (Cover region) — vẽ vùng che [x, y, w, h]         |
|   ( ) Tắt luồng phụ đề mềm nhúng (Disable embedded)                   |
|                                                                       |
| [ Xem trước 30 giây ]                  [ Hủy ]  [ Bắt đầu xuất file ] |
+-----------------------------------------------------------------------+
```

---

## 4. Màn hình Cài đặt & Kiểm tra hệ thống (Settings & First-run Diagnostics)
```text
+-----------------------------------------------------------------------+
| Cài đặt hệ thống & Kiểm tra máy                                       |
+-----------------------------------------------------------------------+
| 1. Kiểm tra công cụ:                                                  |
|    FFmpeg 9.1 [Đạt] | GPU RTX 4050 [Đạt] | Đĩa trống 59 GB [Đạt]      |
| 2. Dịch thuật (API Key cấu hình trong .env backend):                  |
|    Mặc định: [Google Gemini v]                                        |
|    - Gemini: [Sẵn sàng / Chưa điền key]                               |
|    - Groq  : [Sẵn sàng / Chưa điền key]                               |
|    - Local Ollama: [Chưa chạy / Sẵn sàng]                             |
| 3. Giao diện & Ngôn ngữ:                                              |
|    Ngôn ngữ: [Tiếng Việt v]   Theme: [Tối (Mặc định) / Sáng]          |
+-----------------------------------------------------------------------+
```
