# Hướng dẫn dùng blueprint với Antigravity IDE (dành cho bạn, không cần đưa agent)

Nội dung dưới đây dựa trên tài liệu chính thức của Antigravity mà tôi đọc ngày 28/11/2026. Tôi chưa chạy thử bộ rule/skill này trong IDE của bạn, nên bước 4 bên dưới là bước kiểm tra bắt buộc.

## 1. Cài đặt vào repo
| Bước | Việc |
|---|---|
| 1 | Tạo repo mới (git init). Mở thư mục đó làm workspace trong Antigravity |
| 2 | Giải nén zip, copy vào **gốc repo**: `AGENTS.md`, thư mục `.agents/` (thư mục ẩn), thư mục `docs/` |
| 3 | Đặt video và dữ liệu chạy thử **ngoài** repo (thư mục dữ liệu riêng), đừng commit video |
| 4 | Mở menu "…" ở panel agent, chọn Customizations, kiểm tra tab Rules và Skills có hiện đủ 8 rule và 6 skill. Nếu thiếu rule nào, kiểm tra phần đầu file có khối `---` và `trigger` hợp lệ: tài liệu nói rule sai định dạng sẽ bị bỏ qua âm thầm |
| 5 | Commit bản đầu tiên trước khi cho agent làm gì |

## 2. Những gì đã có trong `.agents/`
| Loại | Tên | Khi nào chạy |
|---|---|---|
| Rule | python-backend | Tự bật khi agent đụng file `.py` |
| Rule | typescript-frontend | Tự bật khi đụng file `.ts`, `.tsx` |
| Rule | database-migrations, ffmpeg-and-media, ai-workers-and-gpu, subtitle-quality, local-api-security | Agent tự quyết định đọc khi việc liên quan |
| Rule | phase-gate-review | Chỉ chạy khi bạn gõ `@` rồi chọn nó (checklist trước khi chốt phase) |
| Skill | phase-kickoff, phase-gate-report | Bắt đầu và kết thúc mỗi phase |
| Skill | run-platform-spikes | Phase 0 (5 spike nền tảng) |
| Skill | add-alembic-migration, verify-export-output, generate-test-fixtures | Khi việc tương ứng xuất hiện |

Quy tắc luôn bật nằm trong `AGENTS.md` (ngắn, khoảng 3,6 KB). Antigravity có giới hạn kích thước cho rule nên đừng nhét thêm quá nhiều vào đó.

## 3. Thiết lập quyền (quan trọng)
| Chế độ | Ý nghĩa theo tài liệu | Khuyến nghị cho dự án này |
|---|---|---|
| Request Review | Mọi lệnh terminal đều hỏi bạn | Dùng ở Phase 0 và 1, khi agent cài đặt môi trường |
| Default | Chạy trong sandbox không hỏi, ra ngoài sandbox thì hỏi | Dùng làm mặc định sau đó |
| Auto | Tự đánh giá lệnh nào an toàn | Chỉ dùng nếu sandbox có sẵn trên Windows của bạn; vẫn đọc kỹ các lần nó dừng hỏi |
| Turbo | Chạy mọi lệnh, không giới hạn, đọc ghi toàn bộ ổ đĩa | **Đừng dùng.** Dự án này đụng nhiều file video lớn, driver, môi trường Python |

Giữ mặc định là agent chỉ truy cập thư mục dự án. Đừng bật quyền truy cập ngoài workspace nếu không có lý do rõ ràng.

## 4. Tin nhắn đầu tiên cho agent
Dán nguyên văn (bạn có thể giữ tiếng Anh vì tài liệu viết bằng tiếng Anh):

```
Read AGENTS.md, docs/MASTER_PROMPT.md, docs/PROGRESS.md and docs/DECISIONS.md.
Start Phase 0 only, using the phase-kickoff skill.
Produce the Implementation Plan artifact and STOP for my approval before installing anything or running spikes.
List every OPEN decision that blocks you and ask me about them. Reply to me in Vietnamese with tables.
```

## 5. Nhịp làm việc mỗi phase
| Bước | Bạn làm |
|---|---|
| 1 | Đọc Implementation Plan của agent, sửa hoặc duyệt |
| 2 | Cho chạy. Giữa chừng, nếu agent hỏi quyết định (mục OPEN), trả lời rõ ràng |
| 3 | Cuối phase, agent dùng skill `phase-gate-report` để báo cáo bằng bảng tiếng Việt |
| 4 | Bạn **tự chạy lại** lệnh test chính một lần trên máy, không chỉ tin báo cáo |
| 5 | Gõ `@phase-gate-review` để agent tự soi lại checklist cổng phase |
| 6 | Commit, tạo nhánh hoặc tag cho phase, rồi mới nói "tiếp tục phase sau" |

## 6. Lệnh hữu ích trong tài liệu Antigravity
Tôi chỉ xác nhận tên lệnh có trong tài liệu, chưa thử từng lệnh, hãy đọc mô tả trong docs trước khi dùng:
| Lệnh | Gợi ý dùng |
|---|---|
| `/plan` | Bắt agent lập kế hoạch trước khi sửa code |
| `/grill-me` | Kiểu "phỏng vấn thiết kế", có thể hợp để chốt các mục OPEN (D-005, D-009, D-013, D-014, D-017, D-020, D-023) |
| `/learn` | Biến chỗ agent làm sai và được bạn sửa thành rule hoặc skill lâu dài |
| `/compact` | Khi phiên làm việc dài làm ngữ cảnh đầy |

Giai đoạn đầu (Phase 0 đến 2) nên chạy **một agent**, không dùng chế độ nhiều agent song song: nền móng, cấu trúc monorepo và schema dễ xung đột khi nhiều agent cùng sửa.

## 7. Những chỗ dễ vấp
| Vấn đề | Cách tránh |
|---|---|
| Agent báo "đã chạy test" nhưng không có bằng chứng | Luôn yêu cầu lệnh và kết quả nguyên văn; tự chạy lại |
| Rule không áp dụng | Kiểm tra Customizations. Rule đặt trong thư mục con của `.agents/rules/` sẽ bị bỏ qua, chỉ đọc file trực tiếp |
| Rule nằm trong thư mục con của dự án (ví dụ `services/api/.agents`) | Tài liệu nói không nạp rule từ thư mục con bên dưới workspace; chỉ đặt ở gốc repo |
| Agent chọn bừa nhà cung cấp dịch, model, font | Các mục này nằm ở `docs/DECISIONS.md` trạng thái OPEN; bắt nó hỏi bạn |
| Khoá API lọt vào code | Chỉ để trong biến môi trường (`.env`, đã bị gitignore); kiểm tra `git status` trước khi commit |
| Lệnh cài đặt CUDA/driver | Agent phải hỏi bạn trước (đã ghi trong rule và skill) |
| Phiên bản thư viện bịa | Rule yêu cầu kiểm chứng từ môi trường thật; nếu thấy agent ghi version mà không có lệnh kiểm tra, hỏi lại |

## 8. Cập nhật file khi thực tế khác kế hoạch
Khi spike hoặc benchmark cho kết quả khác dự đoán (ví dụ Celery không chạy ổn trên Windows), agent phải cập nhật `docs/DECISIONS.md` và `docs/PROGRESS.md`. Bạn xem lại hai file này sau mỗi phiên: đó là bộ nhớ chung giữa các phiên làm việc của agent.
