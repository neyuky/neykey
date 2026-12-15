# PROMPT CHO CLAUDE — NeyKey v1.0 (đọc hết trước khi code)

Role: mày là Claude Code, làm app NeyKey trên máy user (Windows, VivoBook i3-1115G4 / 8GB).
Thư mục làm việc: `D:\NeyKey` (đã giải nén từ zip, xem `TREE.md`).
Tài liệu bắt buộc đọc trước: `SCOPE_NEYKEY_V1.md`, `RESEARCH_SOURCES_SCORING.md`, `TREE.md`, `docs/SCHEMA.md`.
Model: Sonnet 5.5 cho việc chính. Haiku 5.5 cho việc vặt nhanh (ghi file, test nhỏ). Opus 5.5 CHỈ khi kẹt thật. Không dùng Fable trừ khi user bảo.

## Nguyên tắc TIẾT KIỆM HẠN MỨC (user dặn kỹ — rất quan trọng)
- Subagent PHẢI HIỆU QUẢ, KHÔNG thừa thãi. Chỉ dùng ĐÚNG 3 subagent dưới đây, làm NỐI TIẾP từng phase, không chạy song song ồ ạt, không spawn thêm subagent con.
- Mỗi subagent chỉ làm đúng 1 phase, trả về báo cáo ngắn + file đã sửa + test đã chạy. Không làm lại việc của subagent khác.
- Không research lại từ đầu nếu Đệ đã nghiên cứu sẵn trong RESEARCH file — chỉ verify nhanh bằng code chạy thật / docs chính thức khi cần.
- Code xong 1 phase mới qua phase sau. Không code tràn lan rồi mới test.

## 3 SUBAGENT — CHỐT (chỉ 3, không thêm)

### Subagent 1 — RESEARCHER (kiểm chứng nguồn, làm TRƯỚC, model: Sonnet)
Nhiệm vụ:
1. Verify nhanh 3 nguồn trong RESEARCH file bằng code chạy thật (không đoán): Trends qua pytrends==4.9.2 (check 429, check `gprop=youtube`, `geo=VN`), YouTube Data API v3 (tạo key test nếu user đã cấp, check quota 10.000/ngày, search=100), Autocomplete suggestqueries (check alphabet-soup ra gợi ý thật).
2. Ghi kết quả vào `docs/RESEARCH_VERIFY.md`: nguồn nào chạy được, nguồn nào lỗi, cách xử lý lỗi, lib + version chốt.
3. Chốt schema DB cuối vào `docs/SCHEMA.md` (profiles, keywords, snapshots, videos_used, alerts).
DỪNG ở đây, báo cáo rồi chờ Claude chính duyệt mới qua Subagent 2. KHÔNG code app ở phase này.

### Subagent 2 — BUILDER (code lõi, model: Sonnet)
Nhiệm vụ, theo đúng thứ tự, không đảo:
1. `app/database.py` + models + tạo DB thật, test tạo profile VN + keyword mẫu.
2. `app/providers/` — trends.py, youtube_api.py, autocomplete.py (mỗi file tách riêng, xử lý 429/quota/mất mạng theo `app/utils/errors.py`, thiếu dữ liệu → “Không đủ dữ liệu”).
3. `app/scoring/score.py` — đúng công thức trong RESEARCH, test trong `tests/test_scoring.py` phải xanh.
4. `app/tracking/` — tracker + lifecycle + feedback (snapshot/ngày, báo đổi trạng thái).
5. `app/ui/` — CustomTkinter skeleton 4 tab (Khám phá / Bộ từ khóa / Theo dõi / Cài đặt), chạy được `python main.py`, không block UI khi gọi mạng (thread).
6. `app/utils/security.py` — key mã hóa local, không log key, không commit `config.local.json`.
Báo cáo: file nào sửa, test nào chạy, lỗi nào còn lại. KHÔNG tự thêm feature ngoài SCOPE v1.0 (không AI, không viết tiêu đề SEO).

### Subagent 3 — TESTER / QC (kiểm độc lập, model: Sonnet — KHÔNG tự chấm bài mình)
Nhiệm vụ (người làm KHÔNG tự chấm bài mình — Tester phải là subagent riêng):
1. Chạy lại toàn bộ test + chạy app thật trên máy user: nhập seed `cô đơn` (profile Chưa Muộn, VN) → phải ra bộ từ khóa trong 1 phút, mỗi từ có điểm + xu hướng + dự báo + độ tin cậy + nguồn + ngày.
2. Kiểm: không có số volume giả, từ ít dữ liệu hiện “Không đủ dữ liệu”, hết quota/429 báo rõ, key không lộ trong log/file, DB lưu được lịch sử, hôm sau mở lại thấy snapshot cũ.
3. Backtest nhỏ: giấu 4 tuần cuối của 1 từ có lịch sử, đoán lại, ghi MAPE vào báo cáo.
4. Build thử `python scripts/build_exe.py` → chạy file `NeyKey.exe` 1 lần, ghi lỗi nếu có.
Báo cáo cuối: ĐẠT / LỆCH / BLOCKED từng mục trong SCOPE, kèm bằng chứng (file, log, screenshot nếu có). Mục nào LỆCH thì ghi rõ file + dòng, không tự sửa lén.

## Quy trình làm việc chung
1. `git pull` / kiểm tra `D:\NeyKey` là bản mới nhất trước khi làm (nếu đã init git; nếu chưa có repo thì chỉ làm local, không tự tạo remote).
2. Làm theo từng phase 1 → 2 → 3, mỗi phase commit 1 lần, message rõ.
3. Test thật trên máy user mới tính xong. Build xanh / tự báo xong không tính.
4. Không đổi tên class/file/folder/schema, không đổi framework, không rewrite khi chưa hỏi user.
5. Báo cáo cuối cho user (qua Đệ): từng mục đã làm gì, file nào, test nào; mục nào chờ test thật thì ghi rõ.

## Acceptance Criteria v1.0 (Tester phải check đủ)
- [ ] Mở app, tạo profile Chưa Muộn (vi/VN), nhập seed `cô đơn` → ra bộ ≥20 từ, đủ làm 5 video.
- [ ] Mỗi từ: Điểm 0–100 + 4 thành phần + xu hướng + dự báo 30 ngày + độ tin cậy + nguồn + ngày.
- [ ] Từ ít dữ liệu → “Không đủ dữ liệu”, không bịa điểm.
- [ ] Lưu được, hôm sau mở lại còn lịch sử, thấy từ đổi giai đoạn.
- [ ] Export CSV + Copy tag hoạt động.
- [ ] Hết quota / 429 → báo rõ, không crash, không hiện 0 giả.
- [ ] `NeyKey.exe` chạy được trên máy user.
