"""Feedback loop: user marks a keyword as made into a video (+video_id). After 7/30 days fetch real views and store them
next to the forecast made at that time. Accuracy % is NOT computed yet: the forecast is a direction+range of Trends, not a view
number, so how to compare needs a decision (see Phase 2 report)."""
import json
from datetime import date, datetime, timezone
from ..models import snapshot as snm
from ..providers import youtube_api

def mark_made(con, keyword_id, video_id):
    s = snm.latest(con, keyword_id)
    fc = json.dumps({"date": s.date, "score": s.score, "direction": s.forecast_dir, "low": s.forecast_low,
                     "high": s.forecast_high, "confidence": s.confidence}) if s else None
    con.execute("UPDATE keywords SET made_video_id=?, made_at=?, forecast_json=? WHERE id=?",
                (video_id.strip(), datetime.now(timezone.utc).date().isoformat(), fc, keyword_id))
    con.commit()

def due_checks(con, today=None):
    """-> [(keyword_id, video_id, horizon_days)] for 7/30-day checks not yet filled."""
    today, out = today or date.today(), []
    for r in con.execute("SELECT id, made_video_id, made_at, actual_views_7d, actual_views_30d FROM keywords WHERE made_video_id IS NOT NULL"):
        days = (today - date.fromisoformat(r["made_at"])).days
        if days >= 30 and r["actual_views_30d"] is None:
            out.append((r["id"], r["made_video_id"], 30))
        elif days >= 7 and r["actual_views_7d"] is None:
            out.append((r["id"], r["made_video_id"], 7))
    return out

def refresh_actuals(con, today=None):
    due = due_checks(con, today)
    if not due:
        return 0
    views = youtube_api.get_view_counts(list({v for _, v, _ in due}))
    n = 0
    for kid, vid, h in due:
        if vid in views:
            con.execute(f"UPDATE keywords SET actual_views_{h}d=? WHERE id=?", (views[vid], kid))   # h là 7|30 nội bộ, không phải input người dùng
            n += 1
    con.commit()
    return n
