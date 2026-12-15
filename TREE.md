# NeyKey — Tree folder / file (giải nén ra D:\NeyKey)

```
D:\NeyKey\
├── README.md                          # Bắt đầu ở đây
├── SCOPE_NEYKEY_V1.md                 # Scope khóa v1.0 — KHÔNG đổi khi chưa hỏi user
├── RESEARCH_SOURCES_SCORING.md        # Nguồn + thang điểm + dự báo
├── PROMPT_CLAUDE_NEYKEY_V1.md         # Prompt giao Claude (đọc kỹ mục Subagent)
├── TREE.md                            # File này
├── requirements.txt                   # customtkinter, requests, pandas
├── main.py                            # Entry: python main.py
├── .gitignore
├── app/
│   ├── __init__.py
│   ├── config.py                      # Đường dẫn, quota, SCORE_VERSION=v1.0
│   ├── database.py                    # SQLite connect
│   ├── models/
│   │   ├── profile.py                 # 1 Profile = 1 kênh/niche
│   │   ├── keyword.py
│   │   └── snapshot.py                # 1 snapshot = 1 từ khóa / 1 ngày
│   ├── providers/                     # TÁCH RIÊNG từng nguồn — đổi nguồn không đập app
│   │   ├── trends.py                  # Google Trends (YouTube Search)
│   │   ├── youtube_api.py             # YouTube Data API v3
│   │   └── autocomplete.py            # YouTube + Google Autocomplete
│   ├── scoring/
│   │   └── score.py                   # NeyKey Score 0-100, classify_trend()
│   ├── tracking/
│   │   ├── tracker.py                 # Cập nhật watchlist / hàng tuần
│   │   ├── lifecycle.py               # mới → lên → đỉnh → xuống → ngủ/mùa
│   │   └── feedback.py                # Đánh dấu đã làm video → đối chiếu 7/30 ngày
│   ├── ui/
│   │   ├── main_window.py             # CustomTkinter, 4 tab
│   │   ├── tabs_discover.py           # Khám phá
│   │   ├── tabs_library.py            # Bộ từ khóa
│   │   ├── tabs_tracking.py           # Theo dõi
│   │   └── tabs_settings.py           # Profile, API key, quota, update mode
│   └── utils/
│       ├── security.py                # Key mã hóa local, không log key
│       └── errors.py                  # Báo lỗi rõ: quota / 429 / mất mạng
├── data/
│   ├── README.md
│   └── neykey.db                      # Tạo lúc chạy, gitignored, backup = copy file
├── docs/
│   └── SCHEMA.md                      # Schema DB (Builder hoàn thiện)
├── tests/
│   └── test_scoring.py                # pytest: weights, missing input, classify
├── scripts/
│   └── build_exe.py                   # PyInstaller --onefile --name NeyKey
└── assets/
    └── logo-n.webp                    # Logo chữ N của Neyuky (copy vào sau)
```

Quy tắc: không đổi tên class/file/folder/schema khi chưa hỏi user. Không nhồi feature ngoài SCOPE v1.0.
