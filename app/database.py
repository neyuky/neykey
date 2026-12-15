"""SQLite: 1 file data/neykey.db. All writes parameterized. Schema = docs/SCHEMA.md."""
import json, sqlite3
from datetime import date
from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, language TEXT NOT NULL,
  country TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS keywords(
  id INTEGER PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  text TEXT NOT NULL, seed TEXT, source TEXT NOT NULL, suggest_pos INTEGER,
  stage TEXT, trend_type TEXT, watchlist INTEGER NOT NULL DEFAULT 0,
  made_video_id TEXT, made_at TEXT, forecast_json TEXT,
  actual_views_7d INTEGER, actual_views_30d INTEGER, first_seen TEXT, last_checked TEXT,
  UNIQUE(profile_id, text));
CREATE INDEX IF NOT EXISTS ix_kw_profile_text ON keywords(profile_id, text);
CREATE TABLE IF NOT EXISTS snapshots(
  id INTEGER PRIMARY KEY,
  keyword_id INTEGER NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
  date TEXT NOT NULL, trends_avg7 REAL, trends_base90 REAL, rising_pct REAL,
  top10_avg_views REAL, top10_avg_vph REAL, top10_avg_age_days REAL,
  new_videos_7d INTEGER, small_channels_top10 INTEGER, outlier_channels INTEGER,
  demand REAL, momentum REAL, easy REAL, freshness REAL, score REAL,
  score_version TEXT NOT NULL, forecast_dir TEXT, forecast_low REAL, forecast_high REAL,
  confidence TEXT, confidence_pct INTEGER, evidence TEXT, sources_json TEXT NOT NULL,
  insufficient INTEGER NOT NULL DEFAULT 0, growth_3m REAL, growth_12m REAL, UNIQUE(keyword_id, date));
CREATE INDEX IF NOT EXISTS ix_snap_kw_date ON snapshots(keyword_id, date);
CREATE TABLE IF NOT EXISTS videos_used(
  id INTEGER PRIMARY KEY,
  snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
  video_id TEXT NOT NULL, title TEXT, channel_id TEXT, channel_title TEXT,
  channel_subs INTEGER, views INTEGER, published_at TEXT, vph REAL, outlier_x REAL,
  vsr REAL, rank INTEGER);
CREATE INDEX IF NOT EXISTS ix_vid_snap ON videos_used(snapshot_id);
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
  keyword_id INTEGER REFERENCES keywords(id) ON DELETE CASCADE,
  type TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
  seen INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_alert_profile_seen ON alerts(profile_id, seen);
CREATE TABLE IF NOT EXISTS channel_stats(
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, date TEXT NOT NULL,
  channel_id TEXT NOT NULL, subs INTEGER, views INTEGER, videos INTEGER, title TEXT, PRIMARY KEY(profile_id, date));
CREATE TABLE IF NOT EXISTS channel_videos(
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, video_id TEXT NOT NULL,
  title TEXT, tags TEXT, published_at TEXT, duration_s INTEGER, views INTEGER, likes INTEGER, comments INTEGER,
  PRIMARY KEY(profile_id, video_id));
CREATE TABLE IF NOT EXISTS channel_video_stats(
  profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE, video_id TEXT NOT NULL, date TEXT NOT NULL,
  views INTEGER, PRIMARY KEY(profile_id, video_id, date));
CREATE TABLE IF NOT EXISTS api_cache(
  kind TEXT NOT NULL, key TEXT NOT NULL, day TEXT NOT NULL, value TEXT,
  PRIMARY KEY(kind, key));
"""

def cache_get(con, kind, key):
    """Kết quả gọi nguồn ngoài đã lấy HÔM NAY (ngày máy). -> (True, value) hoặc (False, None).
    Chỉ trong ngày: snapshot là theo ngày, dùng số hôm qua cho snapshot hôm nay là sai lịch sử."""
    r = con.execute("SELECT value FROM api_cache WHERE kind=? AND key=? AND day=?",
                    (kind, json.dumps(key, ensure_ascii=False), date.today().isoformat())).fetchone()
    return (True, json.loads(r[0])) if r else (False, None)

def cache_last(con, kind, key):
    """Bản mới nhất bất kể ngày (để vẽ biểu đồ, không dùng để chấm điểm). -> (ngày, value) hoặc (None, None)."""
    r = con.execute("SELECT day, value FROM api_cache WHERE kind=? AND key=?", (kind, json.dumps(key, ensure_ascii=False))).fetchone()
    return (r[0], json.loads(r[1])) if r else (None, None)

def cache_put(con, kind, key, value):
    con.execute("INSERT OR REPLACE INTO api_cache VALUES(?,?,?,?)",
                (kind, json.dumps(key, ensure_ascii=False), date.today().isoformat(), json.dumps(value, ensure_ascii=False)))
    con.commit()

def connect(path=None):
    p = str(path or DB_PATH)
    if p != ":memory:":
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    if p != ":memory:":
        con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
    for c in ("growth_3m", "growth_12m"):   # DB tạo trước khi có cột này
        if c not in have:
            con.execute(f"ALTER TABLE snapshots ADD COLUMN {c} REAL")
    if "channel_id" not in {r[1] for r in con.execute("PRAGMA table_info(profiles)")}:   # DB tạo trước khi có tab Kênh
        con.execute("ALTER TABLE profiles ADD COLUMN channel_id TEXT")
    con.execute("DROP TABLE IF EXISTS trends_cache")   # bản trước (24h, chỉ Trends), đã thay bằng api_cache
    # cache cũ vô dụng: dọn cho DB khỏi phình. Trends giữ lại (mỗi từ 1 dòng, ghi đè) để vẽ biểu đồ lên xuống cho từ cũ.
    con.execute("DELETE FROM api_cache WHERE day<? AND kind NOT IN ('trends','channel_for_you','yt_analytics')", (date.today().isoformat(),))   # 'Dành cho kênh' cũ vẫn hiện (ghi ngày tra)
    con.commit()
    return con
