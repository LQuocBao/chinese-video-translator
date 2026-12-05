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

*(Các mục UAT của Phase 4, 5 sẽ được tự động bổ sung vào đây sau khi hoàn thành từng phase.)*

---

## Mốc 2 — Kiểm tra Series & Xuất bản hàng loạt (Sau Phase 5B / 5C / 6)

*(Sẽ được tự động bổ sung khi hoàn thành Phase 5B, 5C và Phase 6.)*
