from datetime import date, timedelta
from app.database import connect
from app.models import profile, keyword, snapshot
from app.providers import trends, youtube_api
from app.tracking import tracker, lifecycle, feedback
from app.utils.errors import NeyKeyError, TrendsRateLimited, QuotaExhausted

def test_lifecycle_needs_multi_channel_evidence():
    assert lifecycle.next_stage(None, "spike", 1) == ("new", False)         # spike 1 ngày không đổi giai đoạn
    assert lifecycle.next_stage("new", "climbing", 4) == ("new", False)
    assert lifecycle.next_stage("new", "climbing", 5) == ("rising", True)
    assert lifecycle.next_stage("rising", "peak", 0) == ("peak", True)
    assert lifecycle.next_stage("peak", "declining", 0) == ("declining", True)
    assert lifecycle.next_stage("new", "seasonal", 0) == ("dormant_seasonal", True)

def _vid(i, ch, views=1000):
    return {"video_id": f"v{i}", "title": "t", "channel_id": ch, "channel_title": ch, "channel_subs": 1000, "views": views,
            "published_at": "2026-12-01T00:00:00Z", "vph": 5.0, "outlier_x": 3.0, "vsr": 1.0}

def _setup(tmp_path):
    con = connect(tmp_path / "t.db")
    p = profile.create(con, "Chưa Muộn", "vi", "VN")
    keyword.upsert_many(con, p.id, [{"text": "cô đơn", "source": "manual"}, {"text": "từ lạ", "source": "manual"}])
    return con, p

def test_analyze_saves_snapshot_and_insufficient_is_null(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    monkeypatch.setattr(trends, "get_interest_over_time", lambda k, **_: {"cô đơn": [(f"d{i}", 10.0 + (i > 80) * 10) for i in range(90)], "từ lạ": None})
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    r = tracker.analyze_keywords(con, p, ["cô đơn", "từ lạ"], yt_limit=1)
    a = snapshot.latest(con, keyword.get_by_text(con, p.id, "cô đơn").id)
    assert a.score is not None and a.demand is not None and a.outlier_channels == 10 and a.confidence in ("Trung bình", "Cao")
    b = snapshot.latest(con, keyword.get_by_text(con, p.id, "từ lạ").id)
    assert b.insufficient == 1 and b.score is None and b.demand is None          # Không đủ dữ liệu, không phải 0
    assert keyword.get_by_text(con, p.id, "cô đơn").stage == "rising"            # 10 kênh outlier + đang leo
    assert con.execute("SELECT COUNT(*) FROM videos_used").fetchone()[0] == 10

def test_trends_429_degrades_not_crashes(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    def boom(*a, **k): raise TrendsRateLimited("429", None)
    monkeypatch.setattr(trends, "get_interest_over_time", boom)
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    r = tracker.analyze_keywords(con, p, ["cô đơn"])
    s = r[0]["snapshot"]
    assert s.demand is None and s.score is not None and s.confidence == "Thấp" and "rate_limited" in s.sources_json

def test_quota_exhausted_both_sources_down_is_insufficient(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    def t429(*a, **k): raise TrendsRateLimited("429", None)
    def q(*a, **k): raise QuotaExhausted("quota")
    monkeypatch.setattr(trends, "get_interest_over_time", t429)
    monkeypatch.setattr(youtube_api, "search_top_videos", q)
    s = tracker.analyze_keywords(con, p, ["cô đơn"])[0]["snapshot"]
    assert s.insufficient == 1 and s.score is None

def test_stage_change_alert_and_feedback(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    k = keyword.get_by_text(con, p.id, "cô đơn")
    con.execute("UPDATE keywords SET stage='peak' WHERE id=?", (k.id,)); con.commit()
    monkeypatch.setattr(trends, "get_interest_over_time", lambda k, **_: {"cô đơn": [(f"d{i}", 10.0 + (i > 80) * 10) for i in range(90)]})
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    tracker.analyze_keywords(con, p, ["cô đơn"])
    assert con.execute("SELECT message FROM alerts WHERE type='stage_change'").fetchone()[0] == "'cô đơn': Đỉnh → Đang lên"   # nhãn dễ đọc, không phải mã nội bộ
    feedback.mark_made(con, k.id, "abc")
    assert feedback.due_checks(con) == []
    assert feedback.due_checks(con, date.today() + timedelta(days=8)) == [(k.id, "abc", 7)]
    assert feedback.due_checks(con, date.today() + timedelta(days=31)) == [(k.id, "abc", 30)]

def test_rerun_with_worse_sources_keeps_good_snapshot_and_no_duplicate_alerts(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    good = lambda k, **_: {"cô đơn": [(f"d{i}", 10.0 + (i > 80) * 10) for i in range(90)]}
    monkeypatch.setattr(trends, "get_interest_over_time", good)
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    tracker.analyze_keywords(con, p, ["cô đơn"])
    k = keyword.get_by_text(con, p.id, "cô đơn")
    before = snapshot.latest(con, k.id)
    from app.utils.errors import NoNetwork
    def off(*a, **k): raise NoNetwork("offline")
    monkeypatch.setattr(trends, "get_interest_over_time", off)
    monkeypatch.setattr(youtube_api, "search_top_videos", off)
    tracker.analyze_keywords(con, p, ["cô đơn"])                     # chạy lại cùng ngày khi mất mạng
    after = snapshot.latest(con, k.id)
    assert after.score == before.score and after.insufficient == 0 and len(snapshot.history(con, k.id)) == 1

def test_offline_first_run_saves_no_null_snapshot(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    from app.utils.errors import NoNetwork
    def off(*a, **k): raise NoNetwork("offline")
    monkeypatch.setattr(trends, "get_interest_over_time", off)
    monkeypatch.setattr(youtube_api, "search_top_videos", off)
    tracker.analyze_keywords(con, p, ["cô đơn"])
    assert con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0

def test_trends_partial_batches_survive_429(monkeypatch):
    from pytrends.exceptions import TooManyRequestsError
    import pandas as pd
    calls = {"n": 0}
    class Fake:
        def __init__(self, *a, **k): pass
        def build_payload(self, kws, **k): self.kws = kws
        def interest_over_time(self):
            calls["n"] += 1
            if calls["n"] > 1: raise TooManyRequestsError.from_response(type("R", (), {"status_code": 429, "text": ""})())
            return pd.DataFrame({k: [5, 6] for k in self.kws}, index=pd.to_datetime(["2026-01-01", "2026-01-02"]))
    monkeypatch.setattr(trends, "_client", lambda hl: Fake())
    import pytest
    from app.utils.errors import TrendsRateLimited
    with pytest.raises(TrendsRateLimited) as e:
        trends.get_interest_over_time([f"k{i}" for i in range(7)], backoff=(0,), sleep=lambda s: None)
    assert set(e.value.partial) == {f"k{i}" for i in range(5)}      # batch 1 giữ lại được

def test_score_partial_is_lower_bound_not_inflated():
    from app.scoring.score import compute_score
    yt = {"n": 10, "avg_views": 1000, "avg_vph": 1e4, "avg_age": 3, "new7": 0, "young_share": 1.0, "small": 10, "outlier_channels": 5}
    r = compute_score(None, yt)
    assert r["score"] == 59.9 and r["confidence"] == "Thấp"        # thiếu Demand 40% => tối đa 60, không bao giờ "đáng làm" vì thiếu dữ liệu

def test_outlier_not_computed_is_none_not_zero():
    from app.scoring.score import youtube_metrics, compute_score
    v = [dict(_vid(i, f"c{i}"), outlier_x=None) for i in range(5)]
    m = youtube_metrics(v)
    assert m["outlier_channels"] is None
    assert compute_score(None, m)["momentum"] is None

def test_outlier_none_does_not_lower_confidence(tmp_path, monkeypatch):
    """N2: outlier chưa tính (ngoài top 3) không được coi là 0 kênh và hạ độ tin cậy."""
    con, p = _setup(tmp_path)
    monkeypatch.setattr(trends, "get_interest_over_time", lambda k, **_: {"cô đơn": [(f"d{i}", 10.0 + (i > 82) * 10) for i in range(90)]})
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [dict(_vid(i, f"c{i}"), outlier_x=None) for i in range(10)])
    s = tracker.analyze_keywords(con, p, ["cô đơn"], outlier_limit=0)[0]["snapshot"]
    assert s.outlier_channels is None and s.confidence != "Thấp"

def test_source_warnings_reports_failures(tmp_path, monkeypatch):
    """N1: nguồn lỗi phải hiện ra cho UI, không chỉ 'Không đủ dữ liệu'."""
    con, p = _setup(tmp_path)
    from app.utils.errors import NoNetwork
    def off(*a, **k): raise NoNetwork("Không kết nối được Google Trends (mất mạng?).")
    monkeypatch.setattr(trends, "get_interest_over_time", off)
    monkeypatch.setattr(youtube_api, "search_top_videos", off)
    w = tracker.source_warnings(tracker.analyze_keywords(con, p, ["cô đơn"]))
    assert any("mất mạng" in x for x in w) and any(x.startswith("trends") for x in w)



def test_watchlist_enables_seasonal_check(monkeypatch):
    from app.tracking import tracker
    seen = {}
    monkeypatch.setattr(tracker, "analyze_keywords", lambda con, p, todo, **kw: seen.update(kw) or [])
    con = connect(":memory:"); p = profile.create(con, "x", "vi", "VN")
    keyword.upsert_many(con, p.id, [{"text": "a", "source": "s", "pos": 1}], seed="a"); keyword.set_watchlist(con, keyword.get_by_text(con, p.id, "a").id, True)
    tracker.update_watchlist(p.id, con)
    assert seen.get("seasonal_check") is True


def test_trends_429_skips_at_once_then_cools_down():
    from pytrends.exceptions import TooManyRequestsError
    import app.providers.trends as tr
    calls = []
    def boom():
        calls.append(1)
        raise TooManyRequestsError.__new__(TooManyRequestsError)
    slept = []
    for _ in range(2):
        try:
            tr._call(boom, (), slept.append)
            assert False
        except TrendsRateLimited:
            pass
    assert calls == [1] and slept == []   # không chờ, và lần 2 không gọi Google nữa


def test_trends_cache_reuses_same_day_and_keeps_partial(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    calls = []
    def fake(k, **kw):
        calls.append((tuple(k), kw.get("timeframe")))
        return {t: [(f"d{i}", 10.0) for i in range(90)] if t == "cô đơn" else None for t in k}
    monkeypatch.setattr(trends, "get_interest_over_time", fake)
    assert tracker.trends_cached(con, ["cô đơn", "từ lạ"], p)["từ lạ"] is None
    r = tracker.trends_cached(con, ["cô đơn", "từ lạ"], p)              # lần 2: từ cache, không gọi Google
    assert len(calls) == 1 and len(r["cô đơn"]) == 90 and r["từ lạ"] is None
    tracker.trends_cached(con, ["cô đơn"], p, "today 12-m")              # khung thời gian khác: cache riêng
    assert len(calls) == 2
    con.execute("UPDATE api_cache SET day='2000-01-01'")   # sang ngày khác: gọi lại
    tracker.trends_cached(con, ["cô đơn"], p)
    assert len(calls) == 3
    def half(k, **kw):   # 429 sau batch đầu: phần đã lấy vẫn lưu, partial gồm cả cache
        e = TrendsRateLimited("429", None); e.partial = {"mới": None}; raise e
    monkeypatch.setattr(trends, "get_interest_over_time", half)
    try:
        tracker.trends_cached(con, ["cô đơn", "mới", "khác"], p)
        assert False
    except TrendsRateLimited as e:
        assert set(e.partial) == {"cô đơn", "mới"}
    from app.database import cache_get
    assert cache_get(con, "trends", ["mới", p.country, p.language, "today 3-m"]) == (True, None)


def test_youtube_cache_same_day_costs_no_quota(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    monkeypatch.setattr(trends, "get_interest_over_time", lambda k, **_: {t: None for t in k})
    calls = []
    def yt(*a, **k):
        calls.append(a[0]); return [_vid(i, f"c{i}") for i in range(10)]
    monkeypatch.setattr(youtube_api, "search_top_videos", yt)
    a = tracker.analyze_keywords(con, p, ["cô đơn"])[0]["snapshot"]
    b = tracker.analyze_keywords(con, p, ["cô đơn"])[0]["snapshot"]
    assert calls == ["cô đơn"] and a.easy == b.easy and b.easy is not None
    # lượt sau "cô đơn" đổi vị trí (lọt/rớt khỏi top tính outlier) vẫn dùng cache: không tra lại (lỗi thật 14/12/2026)
    keyword.upsert_many(con, p.id, [{"text": f"x{i}", "source": "manual"} for i in range(3)])
    tracker.analyze_keywords(con, p, ["x0", "x1", "x2", "cô đơn"])
    assert calls.count("cô đơn") == 1
    def down(*a, **k): raise QuotaExhausted("quota")   # lỗi thì không lưu cache, lần sau gọi lại
    monkeypatch.setattr(youtube_api, "search_top_videos", down)
    tracker.analyze_keywords(con, p, ["từ lạ"])
    from app.database import cache_get
    assert cache_get(con, "yt_search", ["từ lạ", p.country, p.language])[0] is False


def test_breakout_from_related_is_spike_with_evidence(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    monkeypatch.setattr(trends, "get_interest_over_time", lambda k, **_: {"cô đơn": [(f"d{i}", 10.0) for i in range(90)]})
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    r = tracker.analyze_keywords(con, p, ["cô đơn"], rising={"Cô Đơn": 5000})[0]
    assert r["trend_type"] == "spike" and r["snapshot"].rising_pct == 5000 and "Breakout" in r["snapshot"].evidence


def test_new_keywords_alert_once_per_day(tmp_path, monkeypatch):
    from app.providers import autocomplete
    con, p = _setup(tmp_path)
    keyword.upsert_many(con, p.id, [{"text": "chào mào", "source": "s", "pos": 1}], seed="chào mào")
    keyword.set_watchlist(con, keyword.get_by_text(con, p.id, "chào mào").id, True)
    calls = []
    def exp(seed, *a, **k):
        calls.append(seed)
        return [{"text": "chào mào", "source": "yt_autocomplete", "pos": 1, "hits": 1},
                {"text": "chào mào núi", "source": "yt_autocomplete", "pos": 2, "hits": 2}]
    monkeypatch.setattr(autocomplete, "expand_seed", exp)
    assert tracker.check_new_keywords(con, p) == 1
    msg = con.execute("SELECT message FROM alerts WHERE type='new_keyword'").fetchone()[0]
    assert "chào mào núi" in msg and keyword.get_by_text(con, p.id, "chào mào núi") is not None
    assert tracker.check_new_keywords(con, p) == 0 and calls == ["chào mào"]   # cùng ngày: không nở lại


def test_new_keywords_ignore_single_source_noise(tmp_path, monkeypatch):
    from app.providers import autocomplete
    con, p = _setup(tmp_path)
    keyword.upsert_many(con, p.id, [{"text": "a", "source": "s", "pos": 1}], seed="a")
    keyword.set_watchlist(con, keyword.get_by_text(con, p.id, "a").id, True)
    monkeypatch.setattr(autocomplete, "expand_seed", lambda *a, **k: [{"text": "a bing", "source": "bing_autocomplete", "pos": 1, "hits": 1}])
    assert tracker.check_new_keywords(con, p) == 0 and not con.execute("SELECT 1 FROM alerts").fetchone()
    assert keyword.get_by_text(con, p.id, "a bing") is not None   # vẫn lưu vào thư viện, chỉ không báo


def test_youtube_starts_before_trends_finishes_when_all_words_get_youtube(tmp_path, monkeypatch):
    import threading
    con, p = _setup(tmp_path)
    yt_started = threading.Event()
    def slow_trends(k, **kw):
        assert yt_started.wait(2), "YouTube phải chạy song song, không đợi Trends xong"
        return {t: None for t in k}
    def yt(*a, **k):
        yt_started.set(); return [_vid(i, f"c{i}") for i in range(10)]
    monkeypatch.setattr(trends, "get_interest_over_time", slow_trends)
    monkeypatch.setattr(youtube_api, "search_top_videos", yt)
    r = tracker.analyze_keywords(con, p, ["cô đơn", "từ lạ"])
    assert all(x["snapshot"].easy is not None for x in r)


def test_progressive_save_then_year_filled_last(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    series = [(f"d{i}", 10.0 + (i > 40) * 10) for i in range(90)]
    calls = []
    def tr(k, timeframe="today 3-m", **kw):
        calls.append(timeframe)
        return {t: (series if t == "cô đơn" else None) for t in k}
    monkeypatch.setattr(trends, "get_interest_over_time", tr)
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    seen = []
    def on_saved():   # mỗi lần báo: số snapshot hôm nay + đã có Trends 1 năm chưa
        rows = con.execute("SELECT growth_12m FROM snapshots").fetchall()
        seen.append((len(rows), any(r[0] is not None for r in rows)))
    tracker.analyze_keywords(con, p, ["cô đơn", "từ lạ"], on_saved=on_saved)
    assert seen[:2] == [(1, False), (2, False)]      # từng từ hiện ra trước khi có Trends 1 năm
    assert seen[-1] == (2, True) and calls[-1] == "today 12-m"

def test_daily_update_fetches_real_views_for_made_videos(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    k = keyword.get_by_text(con, p.id, "cô đơn")
    feedback.mark_made(con, k.id, "abc")
    con.execute("UPDATE keywords SET made_at=? WHERE id=?", ((date.today() - timedelta(days=8)).isoformat(), k.id)); con.commit()
    monkeypatch.setattr(youtube_api, "get_view_counts", lambda ids: {"abc": 1234})
    monkeypatch.setattr(tracker.autocomplete, "expand_seed", lambda *a, **k: [])
    tracker.update_watchlist(p.id, con)   # watchlist trống vẫn phải đi lấy view (lỗi thật: trước đây không ai gọi refresh_actuals)
    assert con.execute("SELECT actual_views_7d FROM keywords WHERE id=?", (k.id,)).fetchone()[0] == 1234
    row = next(r for r in snapshot.latest_by_profile(con, p.id) if r["text"] == "cô đơn")
    assert row["actual_views_7d"] == 1234 and row["made_video_id"] == "abc"

def test_breakout_rechecked_after_6h_with_fresh_trends(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    calls = []
    def tr(k, **kw):
        calls.append(tuple(k)); return {"cô đơn": [(f"d{i}", 10.0) for i in range(90)]}
    monkeypatch.setattr(trends, "get_interest_over_time", tr)
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    tracker.analyze_keywords(con, p, ["cô đơn"], rising={"cô đơn": 9000})          # Breakout -> spike + mốc thời gian
    k = keyword.get_by_text(con, p.id, "cô đơn")
    import time
    assert tracker.recheck_breakouts(con, p, now=time.time() + 3600) == []          # mới 1h: chưa tới lúc
    n = len(calls)
    res = tracker.recheck_breakouts(con, p, now=time.time() + 7 * 3600)
    assert len(res) == 1 and len(calls) == n + 1                                     # tra lại Trends dù đã có cache trong ngày
    msg = con.execute("SELECT message FROM alerts WHERE type='breakout_recheck'").fetchone()[0]
    assert "cô đơn" in msg and "hạ nhiệt" in msg                                      # đường Trends phẳng -> đã hạ nhiệt
    assert tracker.recheck_breakouts(con, p, now=time.time() + 8 * 3600) == []      # không còn là spike: thôi kiểm tra

def test_library_scan_weekly_oldest_analyzed_words(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    monkeypatch.setattr(trends, "get_interest_over_time", lambda k, **_: {t: [(f"d{i}", 10.0) for i in range(90)] for t in k})
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    tracker.analyze_keywords(con, p, ["cô đơn"])
    assert tracker.scan_library(con, p) == []                                          # vừa phân tích hôm nay: chưa cần quét
    from app.database import cache_put
    con.execute("UPDATE snapshots SET date=?", ((date.today() - timedelta(days=9)).isoformat(),)); con.commit()
    con.execute("DELETE FROM api_cache WHERE kind IN ('library_scan','trends','yt_search')"); con.commit()
    res = tracker.scan_library(con, p)
    assert [r["keyword"] for r in res] == ["cô đơn"]                                  # "từ lạ" chưa từng phân tích: không quét
    assert tracker.scan_library(con, p) == []                                          # đã quét tuần này

def test_trends_blocked_uses_recent_cached_series_with_date(tmp_path, monkeypatch):
    con, p = _setup(tmp_path)
    from app.database import cache_put
    up = [(f"d{i}", 10.0 + (i > 80) * 10) for i in range(90)]
    cache_put(con, "trends", ["cô đơn", p.country, p.language, "today 3-m"], up)
    old = (date.today() - timedelta(days=2)).isoformat()
    con.execute("UPDATE api_cache SET day=? WHERE kind='trends'", (old,)); con.commit()   # tra 2 ngày trước
    def t429(*a, **k): raise TrendsRateLimited("429")
    monkeypatch.setattr(trends, "get_interest_over_time", t429)
    monkeypatch.setattr(youtube_api, "search_top_videos", lambda *a, **k: [_vid(i, f"c{i}") for i in range(10)])
    r = {x["keyword"]: x for x in tracker.analyze_keywords(con, p, ["cô đơn", "từ lạ"])}
    s = r["cô đơn"]["snapshot"]
    assert s.demand is not None and s.confidence == "Thấp" and old[8:10] in s.evidence
    assert r["cô đơn"]["sources"]["trends"]["status"] == "stale"
    assert r["từ lạ"]["sources"]["trends"]["status"] == "rate_limited"                 # không có số cũ: vẫn báo bị chặn
    assert tracker.source_warnings(list(r.values()))                                     # UI vẫn được báo Google đang chặn


def test_trends_format_change_is_recoverable_not_crash(monkeypatch):
    import json
    import app.providers.trends as tr
    monkeypatch.setattr(tr, "_blocked_until", 0.0)
    for exc in (json.JSONDecodeError("x", "", 0), IndexError(), AttributeError()):
        def boom(e=exc): raise e
        try:
            tr._call(boom, (), lambda s: None)
            assert False
        except NeyKeyError as e:            # tracker bắt NeyKeyError -> dùng số Trends đã lưu thay vì dừng cả lượt
            assert "Kiểm tra bản mới" in str(e) or "Check for updates" in str(e)
