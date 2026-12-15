# NeyKey v1.0 — Báo cáo QC (Vòng 2, 12/12/2026) + Vòng 1 ở cuối file

Tester độc lập, không sửa code app. Windows 10, Python 3.14.5. Mọi script/DB/dist của tester nằm ngoài repo (scratchpad `qc2\`). Key YouTube chỉ nạp qua biến môi trường, không ghi ra file/log/báo cáo (quét 232 file gồm D:\NeyKey, scratchpad, output tool bằng byte của key thật: 0 hit).

## 0. Kết luận ngắn (Vòng 2)
**Tiến bộ rõ, nhưng chưa đạt Definition of Done.** Các lỗi chặn của vòng 1 (L0 UI treo, L8 exe mất DB, L12 không có script build, L1 điểm bơm, L2/L3/L4/L6) đã sửa thật và kiểm lại bằng chạy. Còn lại:
1. **Acceptance "≥20 từ đủ làm 5 video" vẫn không đạt**: luồng thật `cô đơn` ra 26 từ phân tích, 24 có điểm nhưng chỉ **10 đủ cả Trends + YouTube** và chỉ **2 từ ≥60** (cả hai Tin cậy "Thấp"); 14 từ còn lại điểm bị chặn ≤59.9 (dấu `*`).
2. **Không đạt "trong 1 phút"**: tổng **173,6s** (Autocomplete 34,4s + related 5,5s + phân tích 133,7s).
3. Lỗi mới do bản sửa: lỗi nguồn bị che trong UI (N1), vòng `_poll` vẫn chết nếu callback ném lỗi (N3), Autocomplete bị lãng phí (N4).
4. Backtest: **BLOCKED cho `cô đơn`/`nhạc buồn`/`nhạc trẻ`** (Trends 429 ngay call đầu, thử 3 lần cách nhau vài phút). Thay bằng backtest trên 24 chuỗi thật lấy từ luồng chính (xem mục 6): MAPE 33,5%, đúng hướng 9/24.

## 1. Kết quả theo mục

| # | Mục | Kết luận | Bằng chứng |
|---|---|---|---|
| 1 | `pytest -q tests` | **ĐẠT** 21 passed (4,6s) | Không có test luôn-pass: tự đột biến code rồi chạy lại. Hoàn tác tuple 3 phần tử ở `main_window.py:71` → `test_ui` FAIL (`expected 3, got 2`); bỏ `min(score,59.9)` → `test_score_partial_...` FAIL; bỏ điều kiện bỏ-ghi ở `tracker.py:91` → 2 test tracking FAIL. `test_ui.py` skip nếu máy không có display. Vẫn chưa có test cho `DiscoverTab.go`, `row_values`, providers, `security.py`, `_poll` khi callback lỗi |
| 2 | L0 độc lập (UI thật) | **ĐẠT** | `qc2\ui2.py`: `App()` thật, DB tạm. Tạo profile, `DiscoverTab.go()` seed `cô đơn` (autocomplete/Trends/YouTube giả có sleep): 4,0s, 186 tick `update`, độ trễ `update` lớn nhất 13ms, 67 thông điệp trạng thái khác nhau (`Autocomplete i/33`, `Phân tích i/29: từ`), bảng 29 hàng, 0 trùng, nút bật lại, trạng thái cuối "Xong: 29 từ đã phân tích / 39 gợi ý". Bộ từ khóa 38 hàng. Thêm watchlist 3 từ, `refresh_remote` xong 1,7s "Đã cập nhật 3 từ trong watchlist". "Đánh dấu đã làm video" (thay hộp thoại bằng giả): lưu `made_video_id=VID12345`, `forecast_json` chụp dự báo lúc đó. `SettingsTab.save_key` (key giả, `CONFIG_LOCAL` trỏ scratchpad): file chỉ có `youtube_api_key_enc`, không chứa plaintext, đọc lại giải mã đúng, UI hiện `Key: FAKE…ef` |
| 3 | Luồng thật `cô đơn` (vi/VN) | **LỆCH** (không đạt) | Xem mục 2 |
| 4 | L1, L2/L3, L4/L6, L7 | **ĐẠT** (kèm lỗi mới) | Xem mục 3 và 4 |
| 5 | Luật chính xác | **ĐẠT** (kèm N1) | Không có search volume giả; không 0 giả (từ không dữ liệu = NULL, "Không đủ dữ liệu"); 429/mất mạng/lỗi 500 báo `rate_limited`/`error` trong `sources_json`, không crash; key không lộ (quét 0 hit); `config.local.json` mã hoá DPAPI (kiểm bằng key giả) và có trong `.gitignore` (chưa có git repo để xác nhận ignore thực). `security.mask` vẫn hiện 4 ký tự đầu + 2 cuối của key thật (thấp) |
| 6 | Backtest | **BLOCKED** (từ yêu cầu) / số liệu thay thế mục 6 | 3 lần chạy `qc2\bt.py` (1 call/từ, backoff 30s) đều `TrendsRateLimited` ở từ đầu |
| 7 | Build exe | **ĐẠT** | Xem mục 7 |
| 8 | Review diff | Có lỗi mới N1–N10 | Mục 8 |

## 2. Luồng thật `cô đơn` (copy đúng logic `DiscoverTab.go`; `qc2\flow.py`, DB tạm)
Đo bằng chạy thật, 1 lần duy nhất.

| Pha | Thời gian | Ghi chú |
|---|---|---|
| Autocomplete (33 query) | 34,4s | 385 gợi ý |
| Trends related (top 25 + rising 6) | 5,5s | |
| Phân tích 26 từ | 133,7s | Trends 6 batch = 57,1s; YouTube 10 từ = 76,5s |
| **Tổng** | **173,6s** | Mục tiêu ≤60s: **KHÔNG ĐẠT** (kể cả bỏ Autocomplete vẫn 139s) |

- Số từ phân tích **26** (`MAX_ANALYZE=30`, sau khi bỏ trùng). 24 có điểm; 2 "Không đủ dữ liệu" (`chuyện chàng cô đơn`, `vầng trăng cô đơn ngọc sơn`, đều `trends:no_data`).
- Đủ cả 2 nguồn (Demand+Momentum+Dễ chen+Độ mới+xu hướng+dự báo+tin cậy): **10**. Chỉ Trends (YouTube `skipped` vì ngoài top 10): **14**, tất cả có dấu `*`. Chỉ YouTube: 0.
- Số từ ≥60: **2** (`vầng trăng cô đơn` 63,1; `karaoke vầng trăng cô đơn` 61,1), cả hai Tin cậy "Thấp", nhãn xu hướng "Đang xuống" nhưng dự báo "Tăng". Số từ có `*`: **14** (điểm 20–36).
- Cột Nguồn·ngày có ở cả 26 hàng. Giai đoạn: 26/26 "Mới" (chỉ 3 từ được tính outlier nên không từ nào đủ 5 kênh để lên "Đang lên").
- Related thực sự là thứ vào phân tích: 31 từ related lấp đầy 30 suất `MAX_ANALYZE`, **0 từ Autocomplete được phân tích** (N4). Nghĩa là 22/25 no_data của vòng 1 được giải quyết (từ 2/26 no_data bây giờ), nhưng vì đổi nguồn ứng viên chứ không phải Autocomplete được cải thiện.
- Acceptance "≥20 từ đủ làm 5 video": nếu hiểu là ≥20 từ có điểm thì 24 (nhưng 14 điểm một phần); nếu hiểu là có ít nhất 5 từ ≥60 để làm video thì **2/5, không đạt**; nếu chỉ tính từ đủ bằng chứng thì 10. Kết luận: **KHÔNG ĐẠT** theo cách hiểu nghiêm ngặt, đạt một phần theo cách hiểu rộng.
- So với tuyên bố Builder (27 từ, 20 có điểm, 10 đủ, 2 ≥60, ~150s, ~1478 quota): đo của tester 26 / 24 / 10 / 2 / 174s / **1076 quota**. Khớp ở 10 đủ và 2 ≥60; thời gian dài hơn (174s vs 150s); quota ít hơn (86 request YouTube: 10 search + videos/channels + outlier cho 3 từ).
- Thông số Trends: 7 call trong luồng (1 related + 6 batch), không bị 429 trong luồng, nhưng **các call ngay sau đó (backtest) bị 429** (xem mục 6).

## 3. Kiểm lại các lỗi đã báo sửa (mô phỏng, `qc2\sim.py`)
- **L1 ĐÃ SỬA**: `score.py:99-105` không chuẩn hoá lại trọng số, thiếu thành phần thì `min(score, 59.9)`; test `test_score_partial_is_lower_bound_not_inflated` kiểm đúng (59.9, Tin cậy "Thấp") và FAIL khi bỏ cap. UI hiện `*` (`tabs_discover.py:22`). Luồng thật: 14 hàng `*` đều ≤36. Hạn chế: `*` chỉ hiện khi thiếu Demand hoặc Easy, còn thiếu Momentum/Độ mới thì điểm vẫn bị cap mà không có `*` (N8, thấp).
- **L2 ĐÃ SỬA**: chạy tốt (score 91) rồi chạy lại cùng ngày khi offline → hàng cũ giữ nguyên, 1 snapshot, không ghi NULL. Chạy offline lần đầu → 0 snapshot (không ghi NULL). Nhưng xem N1, N7.
- **L3 ĐÃ SỬA**: ngày 1 chạy, ngày 2 chạy 3 lần → đúng 1 `stage_change` và 1 `new_competitor` (không nhân đôi).
- **L4 ĐÃ SỬA**: `TrendReq` giả ném `ResponseError` 500 ở batch 2 → không crash; `trends.py:21-22` đổi thành `NeyKeyError`, tracker lưu các từ batch 1 đủ dữ liệu (demand 51,8, `trends:ok`), từ batch 2 `trends:error`.
- **L6 ĐÃ SỬA**: 429 ở batch 2 → `e.partial` (`trends.py:43`) giữ 5 từ batch 1, `tracker.py:32` dùng đúng; từ batch 2 `rate_limited`. Có test `test_trends_partial_batches_survive_429`. Sau đó YouTube vẫn chạy cho các từ đầu.
- **L7 SỬA MỘT PHẦN**: cột Giai đoạn và Xu hướng dùng tiếng Việt (`Mới`, `Đang lên`, `Đang xuống`...). Nhưng nhãn "Đỉnh/ổn định" vẫn gán cho mọi chuỗi phẳng (10/24 từ thật).
- Lỗi mới do bản sửa, tìm thấy:
  - **N1 (Trung bình)** `tracker.py:91-94` + `tabs_discover.py:88`: khi `failed and n_new == 0` (offline/429/lỗi 500) và chưa có snapshot cũ, không ghi gì nên UI hiện hàng "Không đủ dữ liệu · – · –" (không có nguồn, không có ngày), thanh trạng thái vẫn "Xong: N từ đã phân tích". Lý do lỗi nằm trong `result["sources"]` mà UI bỏ qua. Mô phỏng A, A2, D (từ batch 2 bị 429/500 trông như từ quá thưa). Vòng 1 ít nhất còn cột Nguồn ghi `error/rate_limited`.
  - **N2 (Trung bình)** `tracker.py:58`: `agree` coi `outlier_channels is None` như 0 kênh, nên mọi từ "Đang leo" nằm ngoài top 3 (không tính outlier) bị `agree=False` → dự báo và Tin cậy bị hạ "Thấp". Mô phỏng E: 3 từ đầu "Trung bình", 3 từ sau "Thấp" dù dữ liệu y hệt. Luồng thật không có từ "Đang leo" nên chưa biểu hiện.
  - **N7 (Thấp)** `tracker.py:91`: so sánh theo số thành phần có số, không theo nguồn. Mô phỏng B2: chạy Trends-only (60*) rồi chạy lại khi Trends 429 + YouTube OK → ghi đè thành 54* và mất Demand/xu hướng/dự báo đã có cùng ngày.
  - `outlier_channels=None` đi tới: lifecycle (`or 0`, ổn), tracker evidence `?`, `agree` (N2), snapshot NULL; không lỗi khác. `series.get(t)` với `series={}` hoặc `[]`: ổn (mô phỏng F). Trùng related+autocomplete: `dict.fromkeys` (`tabs_discover.py:74`) + `INSERT OR IGNORE` đúng, 0 hàng trùng; chỉ con số "N gợi ý" đếm trùng (39 vs 38).

## 4. Luật chính xác
Xem bảng mục 1 hàng 5. Các tình huống đã chạy: Trends 429, 429 ở batch 2, lỗi 500, offline cả hai nguồn, YouTube offline: không crash, không điền 0, snapshot ghi `rate_limited/error` khi có dữ liệu khác để lưu; N1 là chỗ trạng thái lỗi không tới được UI.

## 5. Export / Copy tag
Không kiểm lại ở vòng này (không đổi). L10 (đếm ký tự tag `len+1`, `tabs_discover.py:109-110`) **CHƯA SỬA**.

## 6. Backtest (mẫu nhỏ, đọc thận trọng)
- **`cô đơn`, `nhạc buồn`, `nhạc trẻ`: BLOCKED.** `qc2\bt.py` (1 từ/call, giãn 12s, backoff 30s) bị `TrendsRateLimited` ở call đầu, 3 lần, cách nhau vài phút, ngay sau luồng chính 7 call. Không có số nào được bịa.
- **Số liệu thay thế**, không tốn call mới: 24 chuỗi `today 3-m` thật đã lấy trong luồng mục 2 (92 điểm/ngày, **đã chuẩn hoá theo batch 5 từ**, đây là hạn chế). Cách tính (`qc2\bt2.py`): giấu 28 ngày cuối, `trend_metrics` + `classify_trend` + `forecast_30d` trên 64 ngày còn lại; MAPE = |trung điểm khoảng dự báo − TB 7 ngày cuối thật| / TB thật; đúng hướng = hướng dự báo so với TB 7 ngày cuối của phần train, biên ±10%. Lưu ý dự báo nhắm 30 ngày nhưng phần giấu chỉ 28 ngày (lệch ~4 ngày).
  - n=24: **MAPE 33,5%** (trung vị 31,0%); **đúng hướng 9/24 (37,5%)**, ngang ngẫu nhiên giữa 3 lớp; khoảng dự báo chứa giá trị thật 18/24. Không so với baseline "giữ nguyên".
  - Rolling origin (78 điểm chồng lấn, tự tương quan, chỉ để tham khảo): MAPE 42,9%, đúng hướng 24%.
  - Mẫu nhỏ, cùng chủ đề, một thời điểm: không đủ để kết luận độ chính xác của mô hình; chỉ đủ để nói hướng dự báo chưa đáng tin hơn đoán.
- **Mâu thuẫn nhãn vs dự báo (chuỗi thật đầy đủ, 24 từ)**: 14 từ nhãn "Đang xuống"; trong đó **5 (36%) dự báo "Tăng"**. 6/10 từ "Đỉnh/ổn định" dự báo "Tăng", 3/10 "Giảm". Không có từ "Đang leo". Nguyên nhân: `classify_trend` dùng 7 ngày gần nhất so 7 ngày trước, `forecast_30d` dùng hồi quy tuyến tính 28 ngày. UI hiển thị cả hai mà không giải thích.

## 7. Build exe
- `python scripts/build_exe.py --distpath ...\qc2\dist --workpath ...\qc2\work` exit 0, 123s, `NeyKey.exe` 43,5 MB.
- Chạy exe 14s: `data\neykey.db(+shm,wal)` tạo **cạnh exe** (`dist\data`), không có `data` trong `%TEMP%\_MEI*`. Ghi thẳng 1 profile "Chưa Muộn" vào `dist\data\neykey.db`, chạy lại exe 12s: tiến trình sống, profile còn trong DB cạnh exe, không có DB thứ hai. Tester chưa nhìn trực tiếp cửa sổ để xác nhận UI hiện profile đó (chỉ xác nhận file và không crash).
- **`D:\NeyKey\build\NeyKey.spec` đã được tạo** (do `--specpath root/build` ở `scripts/build_exe.py:7`, kể cả khi truyền `--workpath`). Để nguyên theo yêu cầu; thư mục đã nằm trong `.gitignore`. Không có `dist` trong D:\NeyKey.
- Đã dọn: kill `NeyKey.exe` do tester bật (cả bootloader và tiến trình con) và xoá 2 thư mục `_MEI` do tester tạo (do kill cưỡng bức nên không tự xoá). Còn 1 `_MEI000027c02` tạo từ 10:03, không phải của tester, để nguyên.
- Chưa thử Windows sạch, SmartScreen, chữ ký.

## 8. Danh sách lỗi Vòng 2 (L0–L12 đối chiếu + lỗi mới)

| ID | Trạng thái | Mức (còn lại) | File:dòng | Bằng chứng |
|---|---|---|---|---|
| L0 | **ĐÃ SỬA** | – | `main_window.py:71,81` | Mục 1 hàng 2; test_ui FAIL khi hoàn tác |
| L1 | **ĐÃ SỬA** | – (N8 thấp) | `score.py:99-105` | Test + 14 hàng `*` ≤36 |
| L2 | **ĐÃ SỬA** | – (N1, N7) | `tracker.py:87-94` | Mô phỏng B |
| L3 | **ĐÃ SỬA** | – | `tracker.py:17-22` | Mô phỏng C: 1 + 1 alert sau 3 lần chạy |
| L4 | **ĐÃ SỬA** | – | `trends.py:21-22` | Mô phỏng D (500) |
| L5 | **CHƯA SỬA** (một phần: `get_related_rising` đã được gọi ở `tabs_discover.py:66`) | Trung bình | `tracker.py:57` (`classify_trend(...,False)`), `rising_pct` không được điền; không có `new_keyword`/`season_soon` | grep trong `app/`; không có Trends 5 năm, không có nhãn "Theo mùa", không có Breakout từ rising value |
| L6 | **ĐÃ SỬA** | – | `trends.py:42-44`, `tracker.py:32` | Mô phỏng D (429) + test |
| L7 | **SỬA MỘT PHẦN** | Thấp | `tabs_discover.py:11-12` | "Đỉnh/ổn định" vẫn nhãn mặc định cho chuỗi phẳng |
| L8 | **ĐÃ SỬA** | – | `config.py:5` | Mục 7 |
| L9 | **CHƯA SỬA** | Thấp | `autocomplete.py:30-34` | Không đổi |
| L10 | **CHƯA SỬA** | Thấp | `tabs_discover.py:109-110` | Không đổi |
| L11 | **SỬA MỘT PHẦN** | Trung bình | `tracker.py:40,49`, `youtube_api.py` | Outlier chỉ top 3: quota 1076 cho 10 từ (≈108/từ, trước 117), YouTube 76s (trước 117s); tổng vẫn 174s vì Autocomplete 34s + Trends 57s + YouTube 76s |
| L12 | **ĐÃ SỬA** | Thấp (N9) | `scripts/build_exe.py` | Mục 7 |
| N1 | MỚI | **Trung bình** | `tracker.py:91-94`, `tabs_discover.py:88` | Lỗi nguồn bị che trong UI, xem mục 3 |
| N2 | MỚI | Trung bình | `tracker.py:58` | Từ "Đang leo" ngoài top 3 bị hạ Tin cậy "Thấp" |
| N3 | MỚI/CŨ | Trung bình (tiềm ẩn) | `main_window.py:78-85` | `_poll` không bắt lỗi trong callback: `on_ok` ném `KeyError` thì vòng poll chết và job sau không bao giờ trả kết quả (`qc2\poll.py`: job thứ hai không được giao). Cùng nhóm với L0, chưa có trigger đã biết |
| N4 | MỚI | Trung bình | `tabs_discover.py:70-76` | 31 từ related chiếm hết `MAX_ANALYZE=30`: Autocomplete (34s, 20% thời gian) không đóng góp từ nào vào phân tích, chỉ lưu thư viện |
| N5 | MỚI | Trung bình | `tabs_discover.py:66`, `trends.py:38` | Call related rồi batch 1 không giãn 8s (chỉ `if i: sleep(gap)`); nếu related bị 429 thì `_call` chờ 30+60+120s mà UI không có tiến độ. Chỉ đọc code, chưa tái hiện 429 |
| N6 | MỚI/CŨ | Thấp | `tabs_discover.py:19-21`, `snapshot.py:61` | Tab Bộ từ khóa: 383/409 từ chưa từng phân tích hiện "Không đủ dữ liệu" (nên là "Chưa phân tích") |
| N7 | MỚI | Thấp | `tracker.py:91` | Mô phỏng B2 |
| N8 | MỚI | Thấp | `tabs_discover.py:22` vs `score.py:104` | `*` chỉ cho thiếu Demand/Easy |
| N9 | MỚI | Thấp | `scripts/build_exe.py:7` | Tạo `D:\NeyKey\build\NeyKey.spec` |
| N10 | CŨ | Thấp | `security.py:mask` | Hiện 4+2 ký tự của key thật |

Các điểm thấp khác chưa kiểm sâu: `_spend` đọc-ghi `quota.json` không khoá giữa 2 luồng (auto-refresh khi mở app và Khám phá cùng lúc); `ranked` dùng `demand or -1` nên demand 0.0 xếp ngang None; `_alert` dùng ngày UTC còn snapshot dùng ngày local.

## 9. Quota và tài nguyên đã dùng
- YouTube quota thật do tester dùng: **1076** (`data\quota.json` 1580 → 2656; 86 request HTTP). Dưới mức 1800 được phép. Ghi chú: file này lúc bắt đầu là 1580, không phải ~3000 như tin nhắn giao việc, tester không biết lý do chênh. Mọi thử nghiệm khác dùng dữ liệu giả.
- Google Trends: 7 call thật trong luồng chính (OK) + 3 lần backtest bị 429 (mỗi lần 1 call + 1 retry). IP vẫn bị 429 lúc kết thúc.
- Không đụng `data\neykey.db` thật. `data\quota.json` bị app cập nhật (đúng chức năng). `config.local.json` thật không được tạo/ghi.

## 10. Ma trận Acceptance (Vòng 2)
| Tiêu chí | Kết quả |
|---|---|
| Tạo profile, nhập `cô đơn` → ≥20 từ đủ làm 5 video | **LỆCH**: 26 phân tích, 24 có điểm, 10 đủ bằng chứng, 2 ≥60 |
| ≤1 phút | **LỆCH**: 173,6s |
| Mỗi từ: điểm + 4 thành phần + xu hướng + dự báo + tin cậy + nguồn + ngày | **LỆCH**: 10/26 đủ; 14 thiếu Dễ chen/Độ mới (YouTube chỉ top 10); 2 không dữ liệu |
| Từ ít dữ liệu → "Không đủ dữ liệu", không bịa điểm | **ĐẠT** (L1 sửa) |
| Lưu, hôm sau còn lịch sử, thấy đổi giai đoạn | **ĐẠT** (mô phỏng); L5 còn |
| Export CSV + Copy tag | Không kiểm lại (không đổi từ vòng 1: ĐẠT) |
| Hết quota / 429 / mất mạng → báo rõ, không crash, không 0 giả | **ĐẠT** về crash/0 giả; **LỆCH** về báo rõ trong UI (N1) |
| `NeyKey.exe` chạy được, dữ liệu còn | **ĐẠT** |
| Backtest MAPE | **BLOCKED** cho từ yêu cầu; mẫu thay thế 24 chuỗi: MAPE 33,5%, đúng hướng 9/24 |

---

# Vòng 1: NeyKey v1.0 — Báo cáo QC độc lập (Subagent 3, 11/12/2026)

Tester không sửa code app. Chạy trên máy user (Windows 10, Python 3.14.5, pytrends 4.9.2). Script thử nằm ngoài repo (scratchpad `qc\`). Key YouTube chỉ nạp qua biến môi trường, không ghi ra file/log/báo cáo.

## 0. Kết luận ngắn
**Chưa đạt Definition of Done v1.0.** 3 vấn đề chặn:
1. **UI treo sau khi bấm "Khám phá"** (`main_window.py:71` vs `:81`): luồng chính của app không bao giờ ra kết quả trên UI. Test tay đã chạy lại với bản vá ở phía test để đi tiếp, xem mục 7.
2. **Không ra ≥20 từ đủ làm 5 video**: 25 từ phân tích → chỉ 10 từ có điểm (3 từ có đủ Trends + YouTube, 7 từ chỉ có YouTube), 15 từ "Không đủ dữ liệu". Tổng thời gian 180 giây, quá mục tiêu 1 phút.
3. **Exe lưu DB vào thư mục tạm `_MEI…`** (`config.py:3-6`): dữ liệu mất khi đóng app. Chưa có script build.

## 1. Bảng kết quả theo mục

| # | Mục | Kết luận | Bằng chứng ngắn |
|---|---|---|---|
| 1 | `pytest -q tests` | **ĐẠT** (15 passed, 0.44s) | Xem mục 1.1 |
| 2 | Luồng thật `cô đơn` (VN) → ≥20 từ, ≤1 phút | **LỆCH** | 180,4s; 10/25 từ có điểm; 3/25 có điểm đủ cả Trends + YouTube |
| 2b | Mỗi từ có đủ score + 4 thành phần + xu hướng + dự báo + tin cậy + nguồn + ngày | **LỆCH** | Chỉ 3/25 từ đủ; 7 từ có điểm nhưng thiếu Demand, Xu hướng, Dự báo |
| 3a | Không có số search volume giả | **ĐẠT** | grep `volume|lượt tìm|searches` trong `app/`: chỉ 1 dòng chú thích tại `youtube_api.py:2` và câu ghi chú UI `tabs_discover.py:46` ("không phải lượt tìm/tháng") |
| 3b | Từ ít dữ liệu → "Không đủ dữ liệu" (NULL, không 0) | **ĐẠT** có kèm lỗi thiết kế ở 3b' | 15/25 từ score NULL, `insufficient=1`; DB lưu NULL |
| 3b' | Không bịa điểm | **LỆCH** | Từ không có Trends vẫn ra điểm cao (xem L1) |
| 3c | Trends 429 → báo rõ, không crash, không 0 giả | **ĐẠT** (429); **LỆCH** (lỗi HTTP khác 429) | 429: `sources_json` ghi `rate_limited` + "thử lại sau 21:54 11/12", demand NULL, tin cậy "Thấp". Lỗi 500 → crash (xem L4) |
| 3d | Hết quota YouTube → báo rõ | **ĐẠT** | Giả lập 403 `quotaExceeded` và quota cục bộ 9950/10000: không gọi mạng, `youtube_api: rate_limited` + thông báo, easy/freshness NULL |
| 3e | Mất mạng | **ĐẠT** | Trends/YouTube offline: `status=error` + "mất mạng"; cả hai offline → `insufficient=1`, score NULL; Autocomplete offline → `NoNetwork`. (Autocomplete rớt giữa chừng thì im lặng, xem L9) |
| 3f | Key không lộ | **ĐẠT** | Quét 74 file (D:\NeyKey gồm DB và WAL, `data/*.json`, thư mục qc, output tool) bằng byte của key thật: 0 hit. `app/` không có `print`/`logging` |
| 3g | `config.local.json` mã hóa + gitignore | **ĐẠT** (kiểm bằng key giả) | DPAPI round-trip OK, file chỉ có `youtube_api_key_enc`, không chứa plaintext. `.gitignore` có `config.local.json`, `data/quota.json`, `data/settings.json`, `neykey.db`. File thật chưa tồn tại (app đang dùng env var). Chưa có git repo để xác nhận ignore thực tế |
| 4 | Lưu lịch sử, hôm sau mở lại | **ĐẠT** có lỗi L3 | Mô phỏng ngày 2 bằng fake `date`: mở lại connection thấy 2 snapshot/từ, alert `stage_change new → rising` và `new_competitor`; UNIQUE(keyword_id,date) không nhân đôi (chạy 2 lần/ngày = 4 snapshot cho 2 từ × 2 ngày; `INSERT` thô bị `IntegrityError`) |
| 4b | Alert "từ mới" và "sắp tới mùa" | **LỆCH** | `new_keyword` và `season_soon` có trong SCHEMA nhưng không có dòng code nào tạo ra (grep). Chỉ có `stage_change` và `new_competitor` |
| 5 | Export CSV + Copy tag | **ĐẠT** (kiểm bằng UI thật) | CSV có BOM `EF BB BF`, đọc lại bằng `utf-8-sig` đúng tiếng Việt, 26 dòng × 11 cột. Tag 398 ký tự, 17 tag, không có "Không đủ dữ liệu", đều là từ có điểm. Rủi ro đếm ký tự: L10 |
| 6 | Backtest MAPE | **BLOCKED** | Google Trends trả 429 liên tục cho IP này sau khi chạy luồng (xem mục 6). Không có MAPE |
| 7 | Khởi động UI thật | **LỆCH** | Khởi động OK, 4 tab đủ; nhưng bấm Khám phá thì UI không nhận kết quả (L0). Với bản vá phía test thì phần còn lại chạy được |
| 8 | Build exe | **LỆCH** | `scripts/build_exe.py` chỉ là docstring (1 dòng, `exit 0`, không làm gì). Chưa viết script theo yêu cầu. Build thử bằng lệnh tay thì exe khởi động được nhưng DB nằm sai chỗ (L8) |
| 9 | Review code | Có 13 lỗi có bằng chứng (L0–L12) | Mục 9 |

### 1.1 Tests có vô nghĩa không
Không có test luôn-pass. 15 test dùng `tmp_path`, không đụng DB thật. Nhưng:
- Không có test cho providers (Autocomplete parse, `youtube_api._get`, `trends._call`), không test UI, không test `security.py`. Vì vậy lỗi L0 (UI) và L4 (lỗi HTTP khác 429) lọt qua.
- `test_tracking.py` thay Trends/YouTube bằng lambda nên không bắt được lỗi định dạng dữ liệu thật hay chuỗi lỗi thật.
- `test_stage_change_alert_and_feedback` tự set `stage='peak'` trước nên né tình huống lần phân tích đầu (xem L5).

## 2. Luồng thật `cô đơn` (profile Chưa Muộn, vi/VN) — số liệu đo
Lệnh: `expand_seed` → `upsert_many` → lấy 25 từ theo `suggest_pos` (`MAX_ANALYZE=25`) → `analyze_keywords(yt_limit=10)`, DB tạm.

| Pha | Thời gian |
|---|---|
| Autocomplete (33 query, 372 gợi ý) | 22,4s |
| Trends (5 batch × 5 từ, gap 8s) | 40,5s |
| YouTube (10 từ, 181 request HTTP tuần tự) | 117,5s |
| **Tổng** | **180,4s** (mục tiêu ≤ 60s: **không đạt**) |

Quota YouTube thực tế: **1171** cho 10 từ (≈117/từ, không phải 102 như RESEARCH_VERIFY, vì `_channel_median` tốn 2 quota/kênh × tối đa 10 kênh). Phần lớn thời gian nằm ở `youtube_api.py:68` (gọi tuần tự).

Kết quả 25 từ:
- Có điểm: **10** (3 từ có Trends + YouTube; 7 từ chỉ có YouTube).
- "Không đủ dữ liệu": **15** (Trends no_data, và YouTube bị `skipped` vì nằm ngoài top 10 theo Trends).
- Từ có đủ dữ liệu: `cô đơn remix` 58 (Demand 63, Momentum 62, Dễ chen 46, Độ mới 45, "Đỉnh/ổn định", dự báo "Tăng (85–100)", tin cậy Cao), `cô đơn ơi` 54 (dự báo "Giảm (10–17)", Cao), `cô đơn anh cũng vui` 36 (dự báo "Giảm (0–17)", Thấp). **Không từ nào đủ dữ liệu đạt ≥60.**
- 5 từ có điểm ≥60 (79, 78, 73, 71, 68) đều là từ **không có Trends**: Demand `–`, Xu hướng `–`, Dự báo `–`, Momentum = 100 do công thức `outlier_channels × 20`.

**Acceptance "≥20 từ đủ làm 5 video": KHÔNG ĐẠT.** Có 10 từ có điểm; nếu chỉ tính từ có bằng chứng đầy đủ (Trends + YouTube) thì còn 3. Chỉ tính được thành "đủ làm 5 video" nếu chấp nhận 7 từ điểm thiếu Demand, nhưng các điểm đó đáng ngờ (L1). Số từ bị loại nhiều vì 22/25 từ Trends trả no_data. Nguyên nhân chưa kiểm chứng được (khả nghi: 5 từ chung 1 request nên giá trị của từ nhỏ bị nén về 0/1 so với từ lớn nhất trong batch; hoặc từ đuôi dài quá ít tìm). Không thử riêng từng từ được vì bị 429.

Acceptance "mỗi từ: điểm + 4 thành phần + xu hướng + dự báo + tin cậy + nguồn + ngày": **LỆCH**. Cột Nguồn·ngày luôn có. 3/25 từ đủ tất cả cột.

## 3. Luật chính xác
Chi tiết đã nêu ở bảng. Bằng chứng giả lập (script `qc\sim.py`, `sim2.py`, `sim3.py`):
- Trends 429 qua code thật với `TrendReq` giả: snapshot `trends: rate_limited` + `retry_at`, demand NULL, confidence "Thấp", YouTube vẫn chạy.
- Trends offline: `status=error`, "Không kết nối được Google Trends (mất mạng?)".
- YouTube 403 quotaExceeded và quota cục bộ cạn: không crash, không gọi mạng khi quota cục bộ cạn, `youtube_api: rate_limited`.
- Cả hai nguồn offline: `insufficient=1`, score NULL (không phải 0). Nhưng UI hiển thị "Không đủ dữ liệu" cho trường hợp mất mạng, dễ gây hiểu nhầm là từ ít dữ liệu; nguyên nhân thật chỉ nằm ở cột Nguồn.

## 4. Lịch sử
Kết quả mô phỏng đã nêu ở bảng. Ngoài ra phát hiện L2, L3.

## 5. Export / Copy tag
Chạy qua `DiscoverTab.export()` và `copy_tags()` thật trong cửa sổ Tk (hộp thoại lưu bị thay bằng đường dẫn cố định). Kết quả ở bảng. Thử 100 tag nhiều từ: app báo 483 ký tự; nếu tính theo quy tắc của YouTube (tag có dấu cách tính thêm 2 dấu ngoặc kép) thì 503 > 500 (L10, chưa kiểm trực tiếp trên YouTube).

## 6. Backtest
**BLOCKED.** Script `qc\backtest.py` đã viết (giấu 28 ngày cuối, `trend_metrics` + `classify_trend` + `forecast_30d` trên phần còn lại, MAPE = |trung điểm khoảng dự báo − TB 7 ngày cuối của phần giấu| / TB thật; đúng/sai hướng so với TB 7 ngày cuối của phần train với biên ±10%; thêm rolling origin). Hai lần chạy (3 từ × 4 lần thử, backoff 30/60/120s; rồi 1 từ × 2 lần thử, backoff 60s) đều gặp `TrendsRateLimited` ở từ đầu tiên, kể cả sau ~15 phút nghỉ. Cùng IP này đã chạy bình thường 5 batch lúc 21:4x (luồng ở mục 2), nên 429 xuất hiện sau khoảng 15–20 call Trends trong ~25 phút (kể cả các lần thử lại). Tester dừng ở đây để không đốt thêm. **Không có MAPE nào được ghi; không suy đoán.** Mẫu có chạy được cũng chỉ 2–3 từ, không đủ để kết luận độ chính xác. Cần chạy lại khi Trends mở lại.

## 7. UI thật
- Chạy `App()` với DB tạm: `update()` lần đầu 0,17s, không lỗi, 4 tab: Khám phá, Bộ từ khóa, Theo dõi, Cài đặt; chưa có profile thì tự mở tab Cài đặt và báo "Tạo profile đầu tiên để bắt đầu."
- `SettingsTab.create()` tạo được profile Chưa Muộn (vi/VN).
- **Lần chạy nguyên bản**: bấm `DiscoverTab.go()` → Tk in `ValueError: not enough values to unpack (expected 3, got 2)` tại `main_window.py:81`; vòng `_poll` chết, không bao giờ được đặt lại (`:85`), nút "Khám phá" bị khóa vĩnh viễn, bảng không có hàng, status không cập nhật. Timeout 180s.
- **Lần chạy với `_poll` được vá ở phía test (không sửa code app)**: worker xong 31,8s (Trends/YouTube giả có sleep), UI vẫn phản hồi (508 tick `after` trong lúc thread chạy, `update()` chậm nhất 15ms), bảng 25 hàng (17 có điểm với dữ liệu giả), Bộ từ khóa 372 hàng, thêm Watchlist và Refresh Theo dõi chạy ("Đã cập nhật 0 từ" vì đã snapshot hôm nay).
- Chưa kiểm: nút "Đánh dấu đã làm video…" (dùng hộp thoại modal), nhập key qua UI.

## 8. Build exe
- `python scripts/build_exe.py` → exit 0, không in gì, không tạo gì. **LỆCH: chưa có script build**, không tự viết.
- Cài pyinstaller 6.22.3 vào venv scratchpad, chạy `pyinstaller --onefile --name NeyKey main.py` (dist/work/spec trong scratchpad): build xong, `NeyKey.exe` 43 MB. Chạy 14 giây: tiến trình sống, không có lỗi stderr, cửa sổ dựng được.
- Lỗi phát hiện: trong lúc exe chạy, `data\neykey.db(-wal/-shm)` được tạo trong `%TEMP%\_MEIxxxx\data`, không nằm cạnh exe hay `D:\NeyKey\data`. Chế độ onefile xóa thư mục này khi thoát → mất profile, keyword, lịch sử, `config.local.json`, `quota.json`. Gốc lỗi: `config.py:3` tính `BASE_DIR` từ `__file__`.
- Chưa thử trên Windows sạch, chưa kiểm SmartScreen.
- Đã dọn: tiến trình NeyKey do Tester mở và thư mục `_MEI` tạm của nó.

## 9. Danh sách lỗi (có bằng chứng)

| ID | Mức | File:dòng | Mô tả + bằng chứng |
|---|---|---|---|
| L0 | **Nghiêm trọng** | `app/ui/main_window.py:71` và `:81` | Báo tiến độ `self._q.put((self.say, m))` là tuple 2 phần tử, còn `_poll` giải nén 3 phần tử → `ValueError` ở tin đầu tiên, `_poll` không được đặt lại ở `:85`. Mọi thao tác chạy nền (Khám phá, Refresh Theo dõi, kể cả auto-refresh khi mở app) đều treo UI. Tái hiện bằng `qc\ui_test.py` không có `PATCH_POLL` |
| L1 | Cao | `app/scoring/score.py:100-102`, `:50` | Khi thiếu Demand (40% trọng số), trọng số được chuẩn hóa lại nên từ chỉ có YouTube vẫn ra điểm 68–79 (≥60 "đáng làm"), Momentum 100 chỉ từ `outlier_channels×20`. Vi phạm tinh thần "Từ ít dữ liệu → Không đủ dữ liệu, không bịa điểm". Bằng chứng: 5 từ ở mục 2 |
| L2 | Cao | `app/tracking/tracker.py:82` (+ `models/snapshot.py:162`) | Chạy lại trong cùng ngày khi nguồn đang lỗi ghi đè snapshot tốt bằng snapshot suy giảm. Tái hiện: chạy tốt (score 90.7) rồi chạy lại khi offline → cùng dòng thành score NULL, `insufficient=1`. Ngày mất mạng cũng ghi một snapshot NULL vào lịch sử |
| L3 | Trung bình | `app/tracking/tracker.py:~86-90` | Alert `new_competitor` bị nhân đôi khi chạy lại cùng ngày (so với snapshot ngày cũ nên lần 2 vẫn "mới"). Tái hiện: 2 từ × 2 lần chạy ngày 2 = 4 alert thay vì 2 |
| L4 | Cao | `app/providers/trends.py:11-19` (`_call`), `tracker.py:28` | `pytrends.exceptions.ResponseError` (HTTP 400/500…) không bị bắt; `TrendsRateLimited` chỉ cho 429. Lỗi thoát khỏi `analyze_keywords` (chỉ bắt `NeyKeyError`), không lưu snapshot nào. Tái hiện bằng `TrendReq` giả ném `ResponseError`: crash, 0 snapshot |
| L5 | Trung bình | `app/tracking/tracker.py:84`, `:53` | `classify_trend(..., False)`: loại "Theo mùa" không bao giờ sinh ra; không dùng Trends 5 năm (`grep 5-y` chỉ có trong chú thích); `rising_pct` không bao giờ được điền; `get_related_rising` không có nơi gọi (mất Breakout/Spike và bước nở từ "Trends related rising" của SCOPE mục 1, 5). Alert `new_keyword`, `season_soon` không tồn tại. Alert `stage_change` bỏ qua lần chuyển đầu tiên vì `kw.stage` rỗng |
| L6 | Trung bình | `app/providers/trends.py:34-43` | Khi batch thứ n bị 429 hết lần thử, cả hàm ném lỗi và vứt kết quả các batch trước. Tái hiện: batch 1 OK, batch 2 429 → `TrendsRateLimited`, 5 từ của batch 1 mất; tốn quota Trends vô ích |
| L7 | Thấp | `app/ui/tabs_discover.py:26` | Cột "Giai đoạn" hiện nguyên tiếng Anh (`new`, `rising`), 25/25 hàng đều "new" khi Trends thiếu; "Đỉnh/ổn định" được gán cho mọi từ phẳng (nhãn "peak" không có ý nghĩa vòng đời) |
| L8 | **Nghiêm trọng (bản exe)** | `app/config.py:3-6` | `BASE_DIR` theo `__file__` → với PyInstaller onefile là thư mục tạm `_MEI`. Xem mục 8 |
| L9 | Thấp | `app/providers/autocomplete.py:30-34` | Chỉ ném `NoNetwork` khi **không có** gợi ý nào; rớt mạng giữa chừng trả bộ từ thiếu (mô phỏng: 134/372) mà không cảnh báo |
| L10 | Thấp | `app/ui/tabs_discover.py:100` | Đếm tag theo `len(text)+1`; theo tài liệu YouTube API tag có dấu cách tính thêm 2 dấu ngoặc (chưa kiểm trực tiếp), có thể vượt 500. Nhãn "399 ký tự" lệch 1 (đếm dấu phẩy thừa) |
| L11 | Trung bình | `app/providers/youtube_api.py:68`, `tracker.py:36` | Chi phí và thời gian: ≈117 quota/từ (theo RESEARCH_VERIFY là 102), 18 request tuần tự/từ, 10 từ mất 117s. Không có tham số đẩy lên UI để tắt `with_outlier`. Chính là nguyên nhân vượt 1 phút |
| L12 | Thấp | `scripts/build_exe.py` | Chỉ có docstring, không có logic build (xem mục 8) |

Không thấy SQL injection: mọi câu lệnh ghi dùng tham số; f-string chỉ ghép tên cột cố định (`snapshot.py:162-168`) và hậu tố WHERE cố định. SQLite theo thread: mỗi worker mở connection riêng (`main_window.py:67`), không sai. Dấu điểm (demand/momentum/easy/fresh) đúng chiều ở các test cơ bản.

## 10. Quota và tài nguyên đã dùng
- YouTube quota thật do Tester dùng: **1171** (1 lần chạy luồng, 10 từ). `data/quota.json` hiện `used=1514` (343 trước đó + 1171). Dưới hạn mức 2500 được cấp. Mọi thử nghiệm UI và lỗi dùng dữ liệu giả, không tốn quota.
- Google Trends: khoảng 20 call (5 batch trong luồng chính; còn lại là lần thử backtest, gần như toàn bị 429). IP đang bị giới hạn ở thời điểm kết thúc.
- Không đụng `D:\NeyKey\data\neykey.db`. Có cập nhật `data/quota.json` (đúng tác dụng của app).

## 11. Ma trận Acceptance Criteria
| Tiêu chí | Kết quả |
|---|---|
| Tạo profile Chưa Muộn, nhập `cô đơn` → ≥20 từ đủ làm 5 video | **LỆCH** (UI treo L0; luồng code cho 10 từ có điểm, 3 từ đủ bằng chứng) |
| Mỗi từ có điểm + 4 thành phần + xu hướng + dự báo + tin cậy + nguồn + ngày | **LỆCH** (3/25) |
| Từ ít dữ liệu → "Không đủ dữ liệu" | **ĐẠT** một phần (L1: từ thiếu Trends vẫn có điểm) |
| Lưu, hôm sau còn lịch sử, thấy đổi giai đoạn | **ĐẠT** (mô phỏng); lỗi L2, L3, L5 |
| Export CSV + Copy tag | **ĐẠT** |
| Hết quota / 429 → báo rõ, không crash, không 0 giả | **ĐẠT** với 429/quota/mất mạng; **LỆCH** với lỗi HTTP khác (L4) |
| `NeyKey.exe` chạy được | **LỆCH** (khởi động được nhưng DB mất khi đóng, L8; chưa có script build) |
| Backtest MAPE | **BLOCKED** (Trends 429) |
