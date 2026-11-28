# Ghi chú bản vá v2 và v3 (dành cho bạn, không cần đưa agent)

## Cách dùng nhanh
1. Copy `AGENTS.md` và thư mục `docs/` vào gốc repo dự án.
2. Phiên đầu tiên: dán nội dung `docs/MASTER_PROMPT.md` cho agent. Các phiên sau chỉ cần: "Đọc AGENTS.md và docs/PROGRESS.md rồi tiếp tục phase hiện tại."
3. Trả lời các mục OPEN trong `docs/DECISIONS.md` khi agent hỏi.
4. Duyệt ở mỗi cổng phase rồi mới cho đi tiếp.

## Bạn cần tự quyết (agent sẽ hỏi)
| Mã | Việc | Gợi ý |
|---|---|---|
| D-005 | Nhà cung cấp dịch cloud mặc định | Chọn 1 nhà cung cấp bạn đã có API key |
| D-009 | Model dịch local và runtime | Chỉ cần nếu muốn dịch offline; 6GB VRAM nên chạy tuần tự với ASR |
| D-013 | Cách render MP4 hard-sub cho video rất dài | Quyết sau khi đo ở Phase 5/6 |
| D-014 | Bộ font tiếng Việt cho phụ đề | Chọn font có đủ dấu và giấy phép phù hợp |

## Đã vá so với bản gốc
| Nhóm | Thay đổi |
|---|---|
| Nền tảng | Thêm 5 spike Phase 0 (Celery trên Windows, CUDA/venv riêng, đường dẫn Unicode + FFmpeg, proxy + preview, benchmark VRAM) |
| Dữ liệu | Thời gian = mili-giây nguyên; thêm bảng ocr_observations, app_settings, idempotency_keys, installed_models; thêm version/flags/deleted_at; hoãn bảng users và translation_memories |
| API | Token mỗi lần chạy + kiểm tra Origin/Host; If-Match chống ghi đè; phân trang cursor; import phụ đề ngoài; bulk edit; proxy; preview render; ước tính chi phí; quản lý model |
| Chất lượng phụ đề | File `SUBTITLE_STYLE_RULES.md`: số dòng, ký tự/dòng, tốc độ đọc, thời lượng, cờ cảnh báo |
| ASR/OCR/dịch | VAD, lọc ảo giác, chuẩn hoá giản/phồn, chọn audio stream, quy ước tên Hán-Việt/pinyin, cảnh báo gửi text lên cloud |
| Export | soft_mux, preview render, NVENC, preflight dung lượng đĩa, escape đường dẫn FFmpeg trên Windows |
| Giao diện | Tiếng Việt mặc định + tiếng Anh, preview phụ đề khớp bản export, wireframe bắt buộc trước Phase 5 |
| Cho agent | AGENTS.md ngắn, PROGRESS.md, DECISIONS.md, checklist từng phase, công cụ lint/test cố định; bỏ bản MASTER_PROMPT trùng |

## Giá trị mặc định chưa kiểm chứng (đã đánh dấu VERIFY)
Model Whisper theo VRAM, giới hạn 42 ký tự/dòng, 17 CPS, thời lượng 1–7 giây. Đây là điểm xuất phát, agent phải đo và chỉnh.

---
# Bổ sung v3: hướng đăng mạng xã hội

## Điều bạn đã chốt
Video ra giữ **đúng hướng và tỉ lệ khung hình của video vào** (ngang vào ngang ra, dọc vào dọc ra), không cắt, không đổi khung, không thêm viền. Đã khoá thành quy tắc D-016.

## Đã thêm
| Nhóm | Nội dung |
|---|---|
| Mục đích | PRD đổi từ "xem cá nhân" sang "chuẩn bị video đăng mạng xã hội". Đầu ra chính là MP4 có phụ đề cứng và giữ âm thanh gốc |
| Clip | Chọn đoạn (vào/ra), xuất nhiều clip một lần, thời gian phụ đề tự tính lại theo từng clip |
| Preset | Preset xuất (codec, bitrate, giới hạn độ phân giải) và preset kiểu phụ đề dạng dữ liệu, người dùng sửa được. Thông số nền tảng agent phải tra nguồn chính thức rồi ghi nguồn và ngày, không dùng trí nhớ |
| Phụ đề dọc/ngang | Cỡ chữ và lề tính theo chiều cao khung hình; lề dưới mặc định lớn hơn cho video dọc; có lớp "vùng an toàn" tuỳ chỉnh để bạn tự kiểm tra |
| Video quay bằng điện thoại | Xử lý thẻ xoay (rotation) và tỉ lệ điểm ảnh để phụ đề không bị lệch trên video dọc |
| Che chữ Hán | Che đặc, làm mờ hoặc dải thương hiệu; nhiều vùng; theo khoảng thời gian |
| Cổng kiểm tra trước khi đăng | Phải xử lý hoặc xác nhận các cờ cảnh báo (dịch thiếu, quá dài, chồng lấn...) mới xuất bản cuối |
| Tiêu đề và hashtag | Gợi ý tiêu đề, mô tả, hashtag tiếng Việt (tuỳ chọn, bạn sửa, app không tự đăng) |
| Ghi chú nguồn và quyền | Mỗi project có trạng thái quyền sử dụng và ghi chú để bạn tự theo dõi. App không tải video từ URL, không tự xoá watermark |
| Phase | Thêm **Phase 5B** (`docs/phases/phase-5b.md`) sau Phase 5 |

## Mục OPEN mới
| Mã | Việc |
|---|---|
| D-017 | Bạn đăng lên những nền tảng nào? Khi có câu trả lời, agent mới tạo preset riêng cho từng nền tảng |

---
# Bổ sung v4: nhập cả bộ, xuất nhiều tập ngắn

## Điều bạn vừa chốt
Đầu vào có thể là một tập hoặc cả bộ. Đầu ra mặc định là **nhiều video ngắn**, vì người xem ngán video dài.

## Đã thêm
| Nhóm | Nội dung |
|---|---|
| Mô hình dữ liệu | Project có nhiều **tập (episode)**, mỗi tập có trục thời gian riêng bắt đầu từ 0. Từ điển thuật ngữ, tên nhân vật, kiểu dịch dùng chung cho cả bộ nên tên nhất quán. Các cấu trúc này nằm ngay trong Phase 1 để sau này không phải sửa cấu trúc dữ liệu |
| Nhập liệu | Nhập cả thư mục (tự sắp xếp theo số tập, kéo thả đổi thứ tự) hoặc một file dài |
| Chia clip tự động | App **đề xuất** điểm cắt, bạn chỉnh và duyệt. Không cắt giữa câu/giữa dòng phụ đề, ưu tiên chỗ ngừng nói và chuyển cảnh, tôn trọng đầu/cuối tập, cảnh báo clip nào không đạt giới hạn. Kết quả lặp lại được |
| Nhãn phần | Nhãn "Phần 3/12" và thẻ tiêu đề tuỳ chọn, mẫu đặt tên file, thư mục theo tập |
| Bảng kê đăng bài | File CSV/JSON liệt kê từng clip: tên file, tập, phần, thời điểm, độ dài, tiêu đề, hashtag, trạng thái duyệt. Dùng thẳng cho lịch đăng |
| Duyệt theo clip | Mỗi clip có trạng thái duyệt; chỉ clip đã duyệt mới xuất để đăng. Lọc clip có cờ cảnh báo để xem trước |
| Dịch cả bộ | Dùng chung glossary, bộ nhớ dịch, ngữ cảnh vài dòng cuối tập trước, ước tính chi phí cả bộ, đổi thuật ngữ thì hiện danh sách cần duyệt thay vì tự sửa |
| Quy mô | Hàng đợi theo tập, một tập lỗi không chặn tập khác, xuất hàng loạt có thể chạy tiếp mà không render lại clip đã xong |
| Phase | Thêm **Phase 5C** (`docs/phases/phase-5c.md`) |

## Mục OPEN mới
| Mã | Việc |
|---|---|
| D-020 | Độ dài clip tối thiểu / mục tiêu / tối đa và phần đệm đầu cuối |
| D-023 | Cách gọi nhãn (Phần hay Tập) và mẫu đặt tên file |
