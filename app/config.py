"""Config: paths, quota, defaults. No secrets in code. API key lives in config.local.json (gitignored), encrypted at rest (see utils/security.py)."""
import sys
from pathlib import Path
# PyInstaller onefile giải nén vào thư mục tạm: dữ liệu phải nằm cạnh NeyKey.exe, không phải trong _MEI.
BASE_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "neykey.db"
CONFIG_LOCAL = BASE_DIR / "config.local.json"
GUIDE = BASE_DIR / ("HuongDan.html" if getattr(sys, "frozen", False) else "docs/HuongDan.html")   # build_exe chép cạnh exe
QUOTA_FILE = DATA_DIR / "quota.json"
YOUTUBE_QUOTA_DAILY = 10000
YOUTUBE_SEARCH_COST = 100
SCORE_VERSION = "v1.0"
APP_VERSION = "1.1.0"            # tăng mỗi lần phát hành; tag GitHub Release phải cùng dạng (vd v1.2.0)
TRENDS_BACKOFF = ()              # 429 thì bỏ qua Trends ngay (chờ 30/60/120s từng làm 1 lượt mất ~7 phút)
TRENDS_COOLDOWN = 600            # giây: sau 429 không gọi Trends nữa trong 10 phút (gọi tiếp chỉ kéo dài lệnh chặn)
TRENDS_BATCH = 5                 # tối đa 5 từ / call
TRENDS_GAP = 4                   # giây giữa 2 call (đo Phase 1: 429 không phụ thuộc rõ vào khoảng cách; 429 đã có backoff)
MIN_BASE90 = 2.0                 # nền Trends < 2 => "Không đủ dữ liệu" (số nguyên 0-100 quá nhiễu)

SETTINGS_FILE = DATA_DIR / "settings.json"   # không chứa bí mật
def load_settings():
    import json
    try:
        return {"update_mode": "on_open", **json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return {"update_mode": "on_open"}

def save_settings(d):
    import json
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(d), encoding="utf-8")
