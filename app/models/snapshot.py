"""Snapshot: 1 row per keyword per day. NULL = no data (never 0). History is what makes prediction possible."""
from dataclasses import dataclass, fields, asdict
from ..config import SCORE_VERSION

@dataclass
class Snapshot:
    keyword_id: int = 0
    date: str = ""
    sources_json: str = "{}"
    score_version: str = SCORE_VERSION
    insufficient: int = 0
    trends_avg7: float = None
    trends_base90: float = None
    rising_pct: float = None
    top10_avg_views: float = None
    top10_avg_vph: float = None
    top10_avg_age_days: float = None
    new_videos_7d: int = None
    small_channels_top10: int = None
    outlier_channels: int = None
    demand: float = None
    momentum: float = None
    easy: float = None
    freshness: float = None
    score: float = None
    forecast_dir: str = None
    forecast_low: float = None
    forecast_high: float = None
    confidence: str = None
    confidence_pct: int = None
    evidence: str = None
    growth_3m: float = None
    growth_12m: float = None

_NAMES = [f.name for f in fields(Snapshot)]

def save(con, s: Snapshot, videos=()):
    d = asdict(s)
    cols = ",".join(_NAMES)
    ph = ",".join("?" * len(_NAMES))
    upd = ",".join(f"{n}=excluded.{n}" for n in _NAMES if n not in ("keyword_id", "date"))
    con.execute(f"INSERT INTO snapshots({cols}) VALUES({ph}) ON CONFLICT(keyword_id,date) DO UPDATE SET {upd}",
                [d[n] for n in _NAMES])
    sid = con.execute("SELECT id FROM snapshots WHERE keyword_id=? AND date=?", (s.keyword_id, s.date)).fetchone()[0]
    con.execute("DELETE FROM videos_used WHERE snapshot_id=?", (sid,))
    for i, v in enumerate(videos, 1):
        con.execute("INSERT INTO videos_used(snapshot_id,video_id,title,channel_id,channel_title,channel_subs,views,published_at,vph,outlier_x,vsr,rank) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (sid, v["video_id"], v.get("title"), v.get("channel_id"), v.get("channel_title"), v.get("channel_subs"),
                     v.get("views"), v.get("published_at"), v.get("vph"), v.get("outlier_x"), v.get("vsr"), i))
    con.execute("UPDATE keywords SET last_checked=? WHERE id=?", (s.date, s.keyword_id))
    con.commit()
    return sid

def latest(con, keyword_id):
    r = con.execute("SELECT * FROM snapshots WHERE keyword_id=? ORDER BY date DESC LIMIT 1", (keyword_id,)).fetchone()
    return Snapshot(**{n: r[n] for n in _NAMES}) if r else None

def history(con, keyword_id):
    return [Snapshot(**{n: r[n] for n in _NAMES}) for r in
            con.execute("SELECT * FROM snapshots WHERE keyword_id=? ORDER BY date", (keyword_id,))]

def latest_by_profile(con, profile_id, watchlist_only=False):
    """Rows: keyword + its latest snapshot (snapshot columns NULL if never analyzed)."""
    q = ("SELECT k.id AS kid, k.text, k.stage, k.trend_type, k.watchlist, k.made_video_id, k.actual_views_7d, k.actual_views_30d, s.* FROM keywords k "
         "LEFT JOIN snapshots s ON s.keyword_id=k.id AND s.date=(SELECT MAX(date) FROM snapshots WHERE keyword_id=k.id) "
         "WHERE k.profile_id=?" + (" AND k.watchlist=1" if watchlist_only else "") +
         " ORDER BY (s.score IS NULL), s.score DESC, k.id")
    return con.execute(q, (profile_id,)).fetchall()
