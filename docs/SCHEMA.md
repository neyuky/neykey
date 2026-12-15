# NeyKey — Schema DB v1.0 (chốt Phase 1)

SQLite 1 file `data/neykey.db`. `PRAGMA foreign_keys=ON`, `journal_mode=WAL`. Ngày dùng ISO `YYYY-MM-DD`, giờ UTC ISO8601. Điểm/số thiếu dữ liệu = `NULL` (KHÔNG ghi 0 giả) — UI hiện "Không đủ dữ liệu".

## profiles — 1 kênh/niche
| cột | kiểu | ghi chú |
|---|---|---|
| id | INTEGER PK | |
| name | TEXT NOT NULL UNIQUE | VD "Chưa Muộn" |
| language | TEXT NOT NULL | `hl`: vi / es / en |
| country | TEXT NOT NULL | `geo`/`gl`: VN / ES / US |
| created_at | TEXT NOT NULL | |

(API key KHÔNG nằm trong DB; lưu mã hóa ở `config.local.json` qua `utils/security.py`.)

## keywords
| cột | kiểu | ghi chú |
|---|---|---|
| id | INTEGER PK | |
| profile_id | INTEGER NOT NULL FK→profiles ON DELETE CASCADE | |
| text | TEXT NOT NULL | chuẩn hóa lowercase+trim |
| seed | TEXT | seed gốc đã nở ra từ này |
| source | TEXT NOT NULL | `yt_autocomplete` / `google_autocomplete` / `bing_autocomplete` / `coccoc_autocomplete` (chỉ VN) / `trends_related` / `yt_outlier` (tag của video có view ≥3x trung vị kênh) / `manual` |
| suggest_pos | INTEGER | vị trí gợi ý Autocomplete (1 = đầu) |
| stage | TEXT | `new` / `rising` / `peak` / `declining` / `dormant_seasonal` / NULL |
| trend_type | TEXT | `spike` / `climbing` / `seasonal` / NULL |
| watchlist | INTEGER NOT NULL DEFAULT 0 | 0/1 |
| made_video_id | TEXT | video_id user đã làm (feedback) |
| made_at | TEXT | |
| forecast_json | TEXT | dự báo lúc đánh dấu (để đối chiếu 7/30 ngày) |
| actual_views_7d / actual_views_30d | INTEGER | NULL tới khi đối chiếu |
| first_seen / last_checked | TEXT | |

UNIQUE(profile_id, text). INDEX(profile_id, text).

## snapshots — 1 từ khóa / 1 ngày
| cột | kiểu | ghi chú |
|---|---|---|
| id | INTEGER PK | |
| keyword_id | INTEGER NOT NULL FK→keywords ON DELETE CASCADE | |
| date | TEXT NOT NULL | ngày lấy số |
| trends_avg7 | REAL | TB 7 ngày (0–100 tương đối), NULL nếu thiếu |
| trends_base90 | REAL | nền 90 ngày |
| rising_pct | REAL | % rising queries / Breakout flag |
| top10_avg_views | REAL | view TB top 10 |
| top10_avg_vph | REAL | VPH TB top 10 |
| top10_avg_age_days | REAL | |
| new_videos_7d | INTEGER | số video mới 7 ngày |
| small_channels_top10 | INTEGER | số kênh nhỏ trong top 10 |
| outlier_channels | INTEGER | số kênh khác nhau cùng outlier (≥5 → bằng chứng) |
| demand / momentum / easy / freshness | REAL | 4 thành phần (0–100) |
| score | REAL | 0–100, NULL nếu "Không đủ dữ liệu" |
| score_version | TEXT NOT NULL | từ `config.SCORE_VERSION` |
| forecast_dir | TEXT | up / flat / down |
| forecast_low / forecast_high | REAL | khoảng |
| confidence | TEXT | Cao / Trung bình / Thấp |
| confidence_pct | INTEGER | |
| evidence | TEXT | JSON/lý do hiển thị |
| sources_json | TEXT NOT NULL | nguồn nào có số, nguồn nào lỗi (429/quota) |
| insufficient | INTEGER NOT NULL DEFAULT 0 | 1 = "Không đủ dữ liệu" |
| growth_3m / growth_12m | REAL | % đổi kiểu Google Trends: TB 14 ngày cuối vs 14 ngày đầu của 3 tháng; TB 4 tuần cuối vs 4 tuần đầu của 12 tháng. NULL nếu không có số |

UNIQUE(keyword_id, date). INDEX(keyword_id, date).

## videos_used — video top đã dùng tính điểm (bằng chứng)
| cột | kiểu | ghi chú |
|---|---|---|
| id | INTEGER PK | |
| snapshot_id | INTEGER NOT NULL FK→snapshots ON DELETE CASCADE | |
| video_id | TEXT NOT NULL | |
| title | TEXT | |
| channel_id / channel_title | TEXT | |
| channel_subs | INTEGER | NULL nếu kênh ẩn sub |
| views | INTEGER | |
| published_at | TEXT | |
| vph | REAL | views / giờ từ lúc đăng |
| outlier_x | REAL | views / median 10–20 video gần nhất của kênh |
| vsr | REAL | views / subs |
| rank | INTEGER | thứ hạng trong top 10 |

INDEX(snapshot_id).

## alerts
| cột | kiểu | ghi chú |
|---|---|---|
| id | INTEGER PK | |
| profile_id | INTEGER NOT NULL FK→profiles ON DELETE CASCADE | |
| keyword_id | INTEGER FK→keywords ON DELETE CASCADE | NULL cho cảnh báo chung |
| type | TEXT NOT NULL | `new_keyword` / `stage_change` / `new_competitor` / `season_soon` |
| message | TEXT NOT NULL | |
| created_at | TEXT NOT NULL | |
| seen | INTEGER NOT NULL DEFAULT 0 | |

INDEX(profile_id, seen).

## api_cache — kết quả nguồn ngoài đã lấy trong ngày (bớt 429, chạy lại 0 quota)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| kind | TEXT NOT NULL | `trends` / `yt_search` / `related` / `outlier` |
| key | TEXT NOT NULL | JSON tham số gọi (từ, quốc gia, ngôn ngữ, khung thời gian...). PK(kind, key) |
| day | TEXT NOT NULL | ngày máy; chỉ dùng lại khi = hôm nay, bản cũ bị xóa khi mở DB |
| value | TEXT | JSON kết quả; `null` = nguồn trả "không có dữ liệu" (lỗi thì không lưu) |

## Ghi chú cho Builder
- Không có cột search volume — nguồn không có số này.
- `sources_json` ghi trạng thái từng nguồn: `{"trends":{"status":"ok|rate_limited|no_data|error","retry_at":null},"youtube_api":{...},"autocomplete":{...}}`. Fallback xem `RESEARCH_VERIFY.md`.
- Đổi nguồn Trends (xem `RESEARCH_VERIFY.md`) không ảnh hưởng schema: chỉ `trends_*` và `sources_json`.
- Lifecycle chỉ đổi `stage` dựa trên `trends_avg7` + `outlier_channels`, ghi alert `stage_change`.
