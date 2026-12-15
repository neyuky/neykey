# NeyKey — Kiểm chứng nguồn (Phase 1, 11/12/2026)

Chạy thật trên máy user (Python 3.14.5, Windows 10), venv tạm ngoài repo. Không có code app.

## Tóm tắt
| Nguồn | Kết quả | Ghi chú |
|---|---|---|
| YouTube Autocomplete | ✅ CHẠY | free, không key |
| Google Autocomplete | ✅ CHẠY | free, không key |
| Google Trends (`gprop=youtube`, geo=VN) | ✅ CHẠY với **pytrends 4.9.2**; ❌ **pytrends-alt KHÔNG dùng được** | xem dưới |
| YouTube Data API v3 | ✅ CHẠY (key thật) | search/videos/channels đều 200 |

## 1. Autocomplete — ĐẠT
- YouTube: `https://suggestqueries.google.com/complete/search?client=youtube&ds=yt&hl=vi&gl=VN&q=...` → HTTP 200, trả JSONP `window.google.ac.h([...])`, cần bóc phần giữa ngoặc rồi `json.loads`. `cô đơn` ra 14 gợi ý.
- Google: `client=firefox` → JSON thuần, 10 gợi ý.
- Alphabet-soup a–z cho seed `cô đơn`: 26 request, **344 gợi ý duy nhất**, tất cả HTTP 200, ~21s tuần tự (≈0.8s/request). Gợi ý từ hỏi (`làm sao/tại sao/cách/có nên` + seed): 21 gợi ý.
- Lưu ý chất lượng: seed `cô đơn` lẫn nhiều tên bài hát/karaoke và "tỏi cô đơn" (món ăn) → cần lọc/xếp hạng bằng Trends ở bước sau, không coi mọi gợi ý là chủ đề video.
- Chưa thử rate-limit nặng; khuyến nghị sleep ~0.5–1s giữa request.

## 2. Google Trends — ĐẠT có điều kiện
**pytrends-alt 0.1.0 (README/SCOPE đang ghi dùng cái này) — LOẠI.** Không phải thư viện scrape trực tiếp: nó gọi actor Apify (dịch vụ ngoài) và bắt buộc `APIFY_TOKEN`; tài khoản/phí thuộc bên thứ ba. Trái "chạy local, không server, không tài khoản". Package còn đổi mọi request thành gọi ra Apify.

**pytrends 4.9.2 (đã archive 17/04/2025) vẫn chạy được** (cài được trên Python 3.14, pandas 3.1.2):
- `gprop="youtube"`, `geo="VN"`, `hl="vi-VN"`, `today 5-y`: 262 điểm tuần, từ 2021-12-05, giá trị gần nhất [22,22,20]. (`gprop=""` web cho [36,37,34] → khác hẳn, đúng là 2 chế độ riêng.)
- `related_queries()` YouTube/VN 12 tháng: có `top` và `rising` thật (VD rising `cô đơn anh cũng vui` +4600%).
- **429 xảy ra thật**: lần chạy đầu (2 request liên tiếp sát nhau) cả hai đều 429 `TooManyRequestsError`; sau khi nghỉ thì chạy. Với sleep 8s giữa các call thì không 429 trong lần thử sau.
- `geo=ES`, từ `momento fail`: **KeyError** (không có dữ liệu cho từ ít tìm) → phải bắt và trả "Không đủ dữ liệu", không crash/không bịa 0.
- Interest theo tuần cho 5 năm (không phải theo ngày) → "TB 7 ngày" cần dùng `today 3-m` (theo ngày) cho Demand/Momentum, 5 năm chỉ cho mùa vụ.

**Rủi ro:** pytrends là bản archive, Google đổi endpoint có thể làm hỏng bất cứ lúc nào; không có bảo trì. Bắt buộc giữ `providers/trends.py` tách riêng.

**Xử lý lỗi chốt cho Builder:** sleep ≥8s giữa call; backoff 30/60/120s khi 429 (tối đa 3 lần); hết lần → báo "Trends đang giới hạn, thử lại sau ~N phút", không điền 0; KeyError/rỗng → `insufficient=1`; gom tối đa 5 từ/lần (kèm 1 từ tham chiếu chung để chuẩn hóa) để giảm số call; cache snapshot theo ngày.

**Đã chốt (user, 11/12/2026): dùng pytrends==4.9.2 chạy local, provider tách riêng.**

## 3. YouTube Data API v3 — ĐẠT (key thật, 11/12/2026)
- `search.list` (q=`cô đơn`, type=video, maxResults=10, regionCode=VN, relevanceLanguage=vi) → 200, đủ 10 video.
- `videos.list` (part=statistics,snippet, 10 id/1 call) → 200: có `viewCount`, `publishedAt`, `channelId` → đủ tính VPH.
- `channels.list` (part=statistics, gộp id) → 200: có `subscriberCount` và `hiddenSubscriberCount` (false ở 5 kênh đầu) → đủ tính VSR. Kênh ẩn sub phải để `channel_subs=NULL`.
- Một lần phân tích 1 từ = 1 search (100) + 1 videos (1) + 1 channels (1) ≈ 102 quota → ~98 từ/ngày với 10.000 quota. Con số 100/1/1 theo tài liệu Google; chưa đọc quota đã dùng từ Console nên chưa đối chiếu độc lập.
- Key lưu ở biến môi trường User `YOUTUBE_API_KEY`, giới hạn theo YouTube Data API v3. Không ghi key vào repo/log.

## Fallback khi nguồn hỏng (user chốt 11/12/2026)
Không thêm nguồn/thư viện mới. Trends là điểm yếu duy nhất (pytrends đã archive, đã gặp 429) nên degrade, không bịa số.

| Nguồn hỏng | Hành vi |
|---|---|
| YouTube Autocomplete | Dùng Google Autocomplete (cùng endpoint, `client=firefox`). |
| Google Trends (429 / lỗi / rỗng) | Demand + Momentum từ Trends = `NULL`. Vẫn tính điểm từ phần còn lại, hiện nhãn "thiếu Trends", độ tin cậy tối đa = Thấp, không hiện dự báo mùa vụ. |
| YouTube Data API (hết quota/lỗi) | "Dễ chen" + "Độ mới" = `NULL`, báo rõ giờ quota reset. Dùng snapshot cũ kèm ngày lấy nếu có. |

Khi Trends hỏng:
1. Momentum thay thế = outlier/VPH top video (YouTube API) + số kênh khác nhau cùng outlier (≥5 kênh mới tính là bằng chứng "Đang leo").
2. Demand thay thế chỉ để XẾP HẠNG bằng vị trí Autocomplete, không quy ra điểm.
3. Dùng snapshot gần nhất làm số hiển thị, ghi rõ ngày lấy.
4. Ghi trạng thái từng nguồn (`ok` / `rate_limited` / `no_data` / `error` + thời điểm thử lại) vào `snapshots.sources_json`; không cần cột mới.
5. Đủ dữ liệu chỉ khi còn ít nhất Autocomplete + YouTube API; thiếu cả Trends lẫn YouTube API → `insufficient=1`, `score=NULL`.
6. `providers/trends.py` giữ interface cố định để sau thay bằng Apify/API chính thức mà không đụng scoring.

## Kiểm tra ổn định (11/12/2026)
- Autocomplete: 3 seed × a–z = 78 request, 78 OK, 0 lỗi, ~0.55s/request. Seed ít tìm (`momento fail` ES) chỉ ra 10 gợi ý.
- YouTube API: 3 `search.list` liên tiếp, 3/3 OK (200, 10 video).
- Trends (`today 3-m`, youtube, VN): giãn 8s → 5 OK rồi **429 ở lần 6**; ngay sau đó giãn 3s → 6/6 OK. Tức 429 KHÔNG phụ thuộc đơn giản vào khoảng cách giữa request (tổng số call gần đây/IP quan trọng hơn), không đoán được. Mẫu nhỏ (1 lần chạy), cần đo thêm ở Phase 3.
- Kết luận cho Builder: coi 429 là chuyện thường; backoff 30/60/120s, giới hạn số call Trends mỗi lần quét, gom tối đa 5 từ/call, cache theo ngày, và luôn có đường degrade (mục Fallback).

## Lib + version chốt
- `pytrends==4.9.2` (thay `pytrends-alt` trong mọi tài liệu) — `pandas` cần thêm vào requirements (đã có).
- `requests>=2.32` (Autocomplete + YouTube API qua REST, không cần google-api-client).
- Chưa sửa `requirements.txt` (chờ duyệt).

## Việc lệch với tài liệu hiện có
- Tài liệu đã sửa từ pytrends-alt sang pytrends==4.9.2 sau khi user chốt.

## Cập nhật 12/12/2026 (tối ưu độ trễ)
- `TRENDS_GAP` 8s → 4s (config.py): đo Phase 1 cho thấy 429 không phụ thuộc rõ vào khoảng cách; vẫn có backoff 30/60/120s. Sau nhiều lần chạy dày liên tiếp, Trends có thể 429 kéo dài > 8 phút trên cùng IP: app báo rõ và degrade, không crash.
- Autocomplete chạy 4 luồng song song (34s → 6s). YouTube: 3 từ song song + outlier theo kênh 5 luồng, có khoá quota (76s → 16s, quota không đổi).
