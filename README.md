# NeyKey — App PC tìm bộ từ khóa hot kiểu VidIQ + Google Trends

**Tên:** NeyKey | **Nền tảng:** Windows PC | **Stack:** Python + CustomTkinter + SQLite | **Quy mô:** 50% VidIQ, chỉ lõi, không AI.

## Bắt đầu ở đây (Claude đọc theo thứ tự)
1. `SCOPE_NEYKEY_V1.md` — scope khóa v1.0
2. `RESEARCH_SOURCES_SCORING.md` — nguồn + thang điểm + dự báo (Đệ đã nghiên cứu)
3. `TREE.md` — cây thư mục
4. `PROMPT_CLAUDE_NEYKEY_V1.md` — prompt giao Claude, có 3 subagent tiết kiệm hạn mức

## Chạy thử
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Vai trò
- Đệ: chỉ nghiên cứu, hướng dẫn từng bước.
- Claude: vừa nghiên cứu vừa làm app, chỉ dùng 3 subagent trong PROMPT (Researcher → Builder → Tester), làm nối tiếp, không thừa thãi để tiết kiệm hạn mức.

## Luật quan trọng nhất
Không bịa số lượt tìm/tháng. Trends chỉ là 0–100 tương đối. Từ ít dữ liệu → “Không đủ dữ liệu”.
