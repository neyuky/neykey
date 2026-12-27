# NeyKey

Ứng dụng Windows tìm bộ từ khóa YouTube đang lên, chấm điểm cơ hội cho kênh nhỏ và theo dõi từ khóa theo thời gian.

*A Windows desktop app that finds rising YouTube keywords, scores the opportunity for small channels, and tracks keywords over time.*

**Phiên bản:** v1.2.0 · **Nền tảng:** Windows 10/11 · **Stack:** Python + CustomTkinter + SQLite · Chạy hoàn toàn trên máy của bạn, không có máy chủ NeyKey.

[Tải NeyKey cho Windows](https://github.com/neyuky/neykey/releases/download/v1.2.0/NeyKey-1.2.0.zip) · [Xem giao diện và hướng dẫn](https://neyukydey.cv/projects/neykey/)

Giải nén toàn bộ ZIP rồi mở `NeyKey.exe`. Khi nâng cấp, hãy thoát app và sao lưu thư mục `data` cùng tệp `config.local.json` nếu có. Giữ hai mục này bên cạnh `NeyKey.exe` để tiếp tục dùng hồ sơ cũ.

## NeyKey làm gì

Nhập một từ khóa gốc (seed), NeyKey sẽ:

1. **Nở bộ từ khóa** từ YouTube Autocomplete (a–z + từ hỏi), Google Autocomplete và Google Trends related/rising.
2. **Chấm điểm NeyKey 0–100** = Demand 40 + Momentum 30 + Dễ chen 20 + Độ mới 10, hiện rõ từng thành phần, nguồn và ngày lấy số. Ngưỡng tham khảo cho kênh nhỏ: **≥60 mới đáng làm**.
3. **Tìm content gap** — từ có nhu cầu thật nhưng video top ít hoặc yếu, nơi kênh nhỏ chen vào được.
4. **Dự báo 30 ngày** kèm khoảng và độ tin cậy (Cao / Trung bình / Thấp). NeyKey không hứa số view.
5. **Tách theo kênh/niche:** mỗi hồ sơ có ngôn ngữ, quốc gia, seed và thư viện riêng, không lẫn dữ liệu giữa các kênh.
6. **Theo dõi lâu dài:** lưu snapshot mỗi ngày, watchlist cập nhật khi mở app (hoặc chạy nền bằng Windows Task Scheduler nếu bạn bật), báo khi từ đổi giai đoạn hoặc có đối thủ mới vào top 10.
7. **Kiểm chứng dự báo:** đánh dấu từ đã làm video, sau 7/30 ngày app đối chiếu kết quả thật với dự báo lúc đầu.
8. **Xem số liệu kênh của chính bạn** (tùy chọn, đăng nhập YouTube Analytics chỉ-đọc) và **export CSV / copy tags** (giới hạn 500 ký tự của YouTube).

NeyKey tập trung vào phần lõi tìm từ khóa. App không viết tiêu đề, mô tả, kịch bản hay thumbnail bằng AI, không đăng video và không quản lý kênh.

## Luật chính xác

- YouTube không công bố lượt tìm kiếm, nên NeyKey **không hiện số lượt tìm/tháng giả**. Google Trends chỉ là thang tương đối 0–100.
- Từ quá ít dữ liệu sẽ hiện **“Không đủ dữ liệu”**, không bịa điểm.
- Mất mạng, hết quota hoặc Google Trends giới hạn (429) đều được báo rõ kèm thời gian thử lại, không hiện điểm 0 giả.

## Cài và chạy từ mã nguồn

Yêu cầu: Windows, Python 3.11+.

```bat
git clone https://github.com/neyuky/neykey.git
cd neykey
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Lần đầu mở app, màn hình chào sẽ hướng dẫn bạn lấy **YouTube Data API key** của riêng bạn (miễn phí, 10.000 quota/ngày) và nhập vào app. Key được mã hoá bằng Windows DPAPI và chỉ lưu trên máy của bạn. App hiện quota còn lại để bạn canh mức dùng: mỗi lượt `search.list` tốn 100 quota.

Đóng gói thành file `.exe`:

```bat
python scripts\build_exe.py
```

## Quyền riêng tư

- Mọi dữ liệu, API key và phiên đăng nhập chỉ lưu trên máy của bạn. Không có máy chủ NeyKey, không quảng cáo, không bán dữ liệu.
- Nếu bạn đăng nhập kênh, NeyKey chỉ xin quyền **đọc**: `youtube.readonly` và `yt-analytics.readonly`. App không đăng, sửa hay xoá bất cứ thứ gì trên kênh.
- [Chính sách quyền riêng tư và điều khoản](https://neyukydey.cv/neykey/#privacy)

## Cấu trúc dự án

```text
app/
  providers/   Autocomplete, Google Trends, YouTube Data API, YouTube Analytics, cập nhật
  scoring/     Điểm NeyKey, xu hướng, dự báo 30 ngày
  tracking/    Snapshot theo ngày, vòng đời từ khóa, kiểm chứng, số liệu kênh
  ui/          Giao diện CustomTkinter
  utils/       Mã hoá DPAPI, lỗi dùng chung
tests/         Test tự động (pytest)
docs/          Hướng dẫn, báo cáo QC, nghiên cứu nguồn, schema dữ liệu
```

Chạy test:

```bat
python -m pytest -q tests
```

Lưu ý: một số test OAuth/DPAPI chỉ chạy trên Windows.

## Tài liệu thêm

- `docs/HuongDan.html` — hướng dẫn sử dụng
- `SCOPE_NEYKEY_V1.md` — phạm vi bản v1.0
- `RESEARCH_SOURCES_SCORING.md` — nguồn dữ liệu và thang điểm
- `docs/QC_REPORT.md` — báo cáo kiểm thử độc lập

## Tác giả

Neyuky — Developer · Designer · Editor · https://github.com/neyuky
