# NeyKey — Scope v1.0 (KHÓA 11/12/2026)

Tên: **NeyKey**. App PC Windows, chạy local, không server, không tài khoản.
Người dùng: creator YouTube, đầu tiên là Neyuky (Chưa Muộn VN, Momento Fail ES, Compare Vault EN), sau đó creator khác.
Quy mô: **50% VidIQ — chỉ phần lõi**. Không AI, không viết tiêu đề/mô tả/kịch bản/thumbnail SEO.

## Vai trò (chốt)
- Đệ (Muse): CHỈ tìm hiểu / nghiên cứu, hướng dẫn từng bước. Không code.
- Claude (máy user, D:\NeyKey): vừa nghiên cứu vừa làm app, dùng subagent TIẾT KIỆM hạn mức (xem PROMPT_CLAUDE_NEYKEY_V1.md — chỉ 3 subagent, làm nối tiếp, không song song ồ ạt).

## LÀM (lõi)
1. Nhập seed → nở bộ từ khóa: YouTube Autocomplete alphabet-soup a–z + từ hỏi VN (`làm sao, tại sao, cách, có nên...`), Google Autocomplete, Trends related rising.
2. Độ hot: Google Trends chế độ YouTube Search, 5 năm để thấy mùa vụ, trung bình 7 ngày (không lấy 1 ngày).
3. Độ khó / cơ hội: YouTube Data API v3 top 10 video — view TB, tuổi video, kênh to/nhỏ, số video mới/tuần, Content Gap (nhu cầu cao nhưng video top ít/dở).
4. Điểm NeyKey 0–100 = Demand 40 + Momentum 30 + Dễ chen 20 + Độ mới 10. Hiện từng thành phần + nguồn + ngày lấy số. Ngưỡng tham khảo: ≥60 mới đáng làm (theo rule VidIQ cho kênh nhỏ).
5. Dự báo 30 ngày theo 3 loại: Spike (Breakout >5000%, chỉ làm Short/nhanh), Đang leo (tăng đều 4–12 tuần, ngon nhất), Theo mùa (lặp hàng năm, báo trước 2–3 tuần). Luôn kèm khoảng + độ tin cậy (Cao/TB/Thấp), không hứa số view.
6. Tách theo kênh/niche: mỗi Profile riêng — ngôn ngữ + quốc gia + seed + thư viện riêng. Không lẫn VN/US/ES.
7. Theo dõi lâu dài: snapshot mỗi từ khóa mỗi ngày (Trends, VPH TB top 10, video mới 7d, điểm, version điểm). Watchlist cập nhật hàng ngày khi mở app, breakout check lại 6–12h, toàn thư viện quét hàng tuần. Báo khi: từ mới xuất hiện, đổi giai đoạn, đối thủ mới vào top 10, sắp tới mùa.
8. Vòng kiểm chứng: user đánh dấu từ đã làm video + video_id; sau 7/30 ngày đối chiếu view thật vs dự báo, hiện tỉ lệ đúng. Đây là cách duy nhất để dự báo chính xác dần lên.
9. Onboarding creator khác: màn đầu hướng dẫn lấy YouTube API key từng bước, nhập key (che, mã hóa local), hiện quota còn lại.
10. Export CSV + Copy tag (giới hạn 500 ký tự YouTube).

## KHÔNG LÀM ở v1.0
- AI viết tiêu đề/mô tả/kịch bản/thumbnail, Daily Ideas AI, gợi ý video AI.
- Audit kênh sâu, đoán thu nhập, coaching.
- Đăng video / quản lý kênh, TikTok, đồng bộ cloud, bán hàng / thanh toán.

## Luật CHÍNH XÁC (bắt buộc)
- YouTube KHÔNG công bố search volume → không được hiện số lượt tìm/tháng giả. Trends chỉ là thang 0–100 tương đối.
- VidIQ không có API public, số của nó là ước tính → không scrape VidIQ, không copy số VidIQ.
- Google Trends API chính thức vẫn alpha giới hạn; pytrends đã archive 17/04/2025 → dùng `pytrends==4.9.2` chạy local (user chốt 11/12/2026; pytrends-alt bị loại vì cần Apify token), tách module riêng để đổi nguồn không đập app.
- Từ ít dữ liệu → hiện “Không đủ dữ liệu”, không bịa điểm.
- Lỗi phải báo rõ: mất mạng / hết quota / Trends 429 + thời gian thử lại. Không hiện 0 giả, không crash.
- Backtest: giấu 4 tuần cuối, đoán lại, đo sai bao nhiêu % rồi mới tin. 3 nguồn không đồng ý nhau → hạ độ tin cậy.
- Vòng đời từ khóa: mới → đang lên → đỉnh → bão hòa/xuống → ngủ/theo mùa. Chuyển giai đoạn chỉ dựa trên trung bình 7 ngày + bằng chứng nhiều kênh (5 kênh khác nhau cùng outlier), không dựa spike 1 ngày.

## Chế độ cập nhật
- Mặc định: cập nhật khi mở app + nút Refresh tay.
- Tùy chọn: bật chạy nền bằng Windows Task Scheduler để check hàng ngày. Không chạy ngầm mặc định (nhẹ máy i3/8GB).
- Ưu tiên quota: Trends + Autocomplete trước, chỉ từ qua vòng đó mới tốn YouTube API (search.list = 100 quota/lần, tổng 10.000/ngày).

## Stack chốt
Python + CustomTkinter, SQLite 1 file `data/neykey.db`, PyInstaller đóng 1 file `NeyKey.exe`. Chạy được trên VivoBook i3-1115G4 / 8GB / Windows 10.
Cấu trúc thư mục xem `TREE.md`. Không đổi tên file/folder đã chốt khi chưa hỏi user.

## Định nghĩa XONG (v1.0)
Nhập `cô đơn` (profile Chưa Muộn, VN) → trong 1 phút ra 1 bộ từ khóa đủ làm 5 video, mỗi từ có điểm + xu hướng + dự báo 30 ngày + độ tin cậy + bằng chứng, lưu được, hôm sau mở lại thấy từ mới / từ đổi giai đoạn, export được CSV.
