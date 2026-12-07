# Bảng Testcase Nghiệm Thu Người Dùng (User Acceptance Test)

> **Cách dùng cho bạn:** Mình tự động chạy toàn bộ kiểm thử kỹ thuật (`pytest`, `mypy`, `ruff`, `vitest`, `tsc`, `ffprobe`) ở mỗi phase. Bạn **không cần test tay từng phase** — chỉ cần mở file này và kiểm tra nhanh ở **2 mốc chính**:
> - **Mốc 1 (Cuối Phase 5):** Giao diện, theme sáng/tối, nhập video, ASR/OCR/dịch, trình sửa phụ đề, xuất MP4 lần đầu (~10–15 phút).
> - **Mốc 2 (Cuối Phase 5C / Phase 6):** Nhập cả bộ (series), tự động tách clip ngắn, duyệt clip, xuất hàng loạt & manifest (~15 phút).

---

## Mốc 1 — Kiểm tra tổng thể sau Phase 5 (Tích lũy từ Phase 1 → 5)

### Từ Phase 1 — Nền tảng & Giao diện
| Mã | Kịch bản kiểm tra | Kết quả mong đợi | Trạng thái (Bạn tích khi test) |
|---|---|---|---|
| UAT-1.1 | Mở `http://localhost:3000` sau khi khởi động Docker + API + Worker + Web | Trang Dashboard mở sạch, hiển thị mặc định **tiếng Việt**, trạng thái API / DB / Redis / Worker / FFmpeg / GPU đều xanh. | [ ] |
| UAT-1.2 | Bấm nút chuyển ngôn ngữ (`VI` ↔ `EN`) và chuyển giao diện (**Sáng** ↔ **Tối**) | Toàn bộ chữ đổi đúng ngôn ngữ; cả 2 theme sáng/tối dễ đọc, không lỗi chữ hay tràn bố cục; tải lại trang vẫn giữ lựa chọn. | [ ] |
| UAT-1.3 | Tạo mới 1 dự án (tên có dấu tiếng Việt + chữ Trung, chọn loại `Đơn lẻ` hoặc `Bộ phim`), tải lại trang rồi bấm **Lưu trữ (Archive)** | Dự án mới xuất hiện ngay trong danh sách, tải lại trang vẫn còn; bấm Lưu trữ sẽ ẩn khỏi danh sách đang hoạt động (không xóa cứng dữ liệu). | [ ] |

### Từ Phase 2 — Media & Nhận diện giọng nói (ASR)
| Mã | Kịch bản kiểm tra | Kết quả mong đợi | Trạng thái (Bạn tích khi test) |
|---|---|---|---|
| UAT-2.1 | Nhập 1 video tiếng Trung (đường dẫn có dấu tiếng Việt/Trung và dấu cách) | Hệ thống phân tích đúng thời lượng, kích thước hiển thị (kể cả video quay dọc bị xoay metadata), không làm thay đổi tệp gốc. | [ ] |
| UAT-2.2 | Chạy tạo Proxy & chạy nhận diện giọng nói ASR trên RTX 4050 | Tiến độ hiển thị thật theo từng đoạn, tạo track `Lời thoại (ASR)` tách biệt với các dòng tiếng Trung đúng mốc thời gian; không sinh ảo giác khi im lặng. | [ ] |

### Từ Phase 3 — OCR & Đối chiếu (Fusion)
| Mã | Kịch bản kiểm tra | Kết quả mong đợi | Trạng thái (Bạn tích khi test) |
|---|---|---|---|
| UAT-3.1 | Chạy OCR trên video có chữ tiếng Trung trên hình (chọn ROI `bottom_band` hoặc `full_frame`) | Tạo track `Chữ trên màn hình (OCR)` tách biệt với `Lời thoại (ASR)`; chữ lặp nhiều khung hình được gom thành 1 dòng hiển thị; watermark/logo tĩnh bị gắn cờ riêng. | [ ] |
| UAT-3.2 | Chạy đối chiếu Fusion giữa ASR & OCR, sau đó duyệt xác nhận 1 cặp trùng lặp | Gợi ý cặp `likely_duplicate` rõ ràng; **không** xóa bản ghi gốc ở cả 2 track ASR và OCR. | [ ] |
| UAT-3.3 | Nhập 1 tệp phụ đề ngoài `.srt`/`.ass` (UTF-8 hoặc GBK) hoặc trích xuất phụ đề mềm nhúng trong video | Tạo track phụ đề nguồn riêng (`imported` / `embedded`) hiển thị đúng chữ tiếng Trung và mốc thời gian. | [ ] |

### Từ Phase 4 — Dịch thuật (Translation)
| Mã | Kịch bản kiểm tra | Kết quả mong đợi | Trạng thái (Bạn tích khi test) |
|---|---|---|---|
| UAT-4.1 | Mở Cài đặt dịch thuật & thêm từ điển thuật ngữ / nhân vật (quy ước Hán-Việt) | Thấy rõ trạng thái cấu hình của Gemini / Groq / Ollama local; không lộ API key; tên nhân vật dịch nhất quán theo từ điển. | [ ] |
| UAT-4.2 | Chạy ước tính chi phí, xác nhận quyền riêng tư cloud và dịch 1 track phụ đề | Hệ thống hiện thông báo gửi văn bản qua cloud trước khi chạy; toàn bộ dòng được dịch sang tiếng Việt tự nhiên, gắn cờ rõ các dòng quá dài/nhanh (`line_too_long`, `cps_high`). | [ ] |
| UAT-4.3 | Sửa tay 1 câu dịch, sau đó bấm dịch lại toàn track (không bật ghi đè) | Câu đã sửa tay vẫn được giữ nguyên 100%, không bị ghi đè âm thầm; lịch sử phiên bản ghi nhận đầy đủ. | [ ] |

### Từ Phase 5 — Trình sửa phụ đề & Xuất video (Hoàn tất Mốc 1)
| Mã | Kịch bản kiểm tra | Kết quả mong đợi | Trạng thái (Bạn tích khi test) |
|---|---|---|---|
| UAT-5.1 | Mở 1 dự án (`/projects/[id]`), bấm vào 1 dòng phụ đề rồi chỉnh sửa chữ tiếng Việt | Video tự tua tới đúng đầu câu; phụ đề xem trước **JASSUB** cập nhật khớp; trạng thái chuyển *Đang lưu... → Đã lưu*; bấm Hoàn tác / Làm lại hoạt động đúng. | [ ] |
| UAT-5.2 | Thử Tách đôi, Gộp dòng sau, Dời giờ (`+500ms`), Tìm kiếm / Lọc cảnh báo QA | Tách/gộp/dời giờ mượt; danh sách cuộn mượt; cả **Theme Sáng & Tối** hiển thị rõ ràng, không tràn bố cục. | [ ] |
| UAT-5.3 | Bấm **Xuất phụ đề / Video**: xuất SRT, ASS, và MP4 (thử cả `Hard-sub` + `Che vùng chữ Trung` + `Xuất thử 30 giây`) | Video MP4 xuất ra giữ nguyên âm thanh gốc và tỷ lệ khung hình nguồn (ngang ra ngang, dọc ra dọc); font `Noto Sans` / `Be Vietnam Pro` hiển thị đầy đủ dấu tiếng Việt. | [ ] |
| UAT-5.4 | Mở trang **Cài đặt** (`/settings`) kiểm tra hệ thống | Hiển thị rõ tình trạng FFmpeg, GPU RTX 4050, dung lượng đĩa và các provider dịch thuật (không lộ API key). | [ ] |

---

## Mốc 2 — Kiểm tra Series & Xuất bản hàng loạt (Sau Phase 5B / 5C / 6)

*(Sẽ được tự động bổ sung khi hoàn thành Phase 5B, 5C và Phase 6.)*
