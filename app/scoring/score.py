"""NeyKey Score v1.0 (0-100) = Demand 40 + Momentum 30 + Easy-to-rank 20 + Freshness 10.
Missing input -> component None, never an invented number. Thresholds below are v1.0 heuristics, to be calibrated by backtest (Phase 3)."""
import datetime
import math
import statistics

W = {"demand": 0.40, "momentum": 0.30, "easy": 0.20, "fresh": 0.10}

def _clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))

def neykey_score(demand, momentum, easy, fresh):
    return round(demand * 0.40 + momentum * 0.30 + easy * 0.20 + fresh * 0.10, 1)

# ---- Trends -> metrics (needs ≥60 daily points, i.e. 'today 3-m') ----
def trend_metrics(series, min_base=2.0):
    """series: [(date, value)] daily. -> dict(avg7, avg30, base90, s7, s30) or None when not enough data."""
    if not series or len(series) < 60:
        return None
    v = [x[1] for x in series]
    avg = lambda a: sum(a) / len(a)
    base90 = avg(v[-90:])
    if base90 < min_base or sum(x > 0 for x in v[-90:]) < 0.5 * len(v[-90:]):
        return None   # nền quá thấp hoặc <50% ngày có số: Trends cho 0 = dưới ngưỡng, % đổi sẽ vô nghĩa
    a7, p7, a30, p30 = avg(v[-7:]), avg(v[-14:-7]), avg(v[-30:]), avg(v[-60:-30])
    pct = lambda now, before: (now - before) / before * 100 if before > 0 else (0.0 if now == 0 else 300.0)
    return {"avg7": a7, "avg30": a30, "base90": base90, "s7": pct(a7, p7), "s30": pct(a30, p30)}

def growth_pct(series, k):
    """% đổi: TB k điểm cuối so với TB k điểm đầu của series (kiểu so đầu-cuối trên Google Trends). None nếu thiếu/đầu ~0."""
    if not series or len(series) < 2 * k:
        return None
    v = [x[1] for x in series]
    a, b = sum(v[:k]) / k, sum(v[-k:]) / k
    return None if a < 1 else round((b - a) / a * 100)

def seasonal_peak_week(weekly):
    """weekly: [(date_iso, value)] ~5 năm. -> tuần-trong-năm (1-52) của đỉnh lặp lại, hoặc None. Cần >=3 năm có đỉnh cùng tuần (±4) và đỉnh >= 2.5x trung vị."""
    if not weekly or len(weekly) < 200:
        return None
    med = statistics.median(v for _, v in weekly)
    peaks = {}
    for d, v in weekly:
        y, w = datetime.date.fromisoformat(d[:10]).isocalendar()[:2]
        if y not in peaks or v > peaks[y][0]:
            peaks[y] = (v, min(w, 52))
    peaks = [(v, w) for v, w in peaks.values() if v >= 2.5 * max(med, 1)]
    if len(peaks) < 3:
        return None
    cd = lambda a, b: min(abs(a - b), 52 - abs(a - b))
    for _, w0 in peaks:
        near = [w for _, w in peaks if cd(w, w0) <= 4]
        if len(near) >= 3:
            return sorted(near)[len(near) // 2]
    return None

def classify_trend(slope_7d, slope_30d, is_seasonal):
    """slopes = % change of the window vs the previous same-length window. -> spike|climbing|peak|declining|seasonal"""
    if is_seasonal:
        return "seasonal"
    if slope_7d >= 200 and slope_30d < 100:
        return "spike"
    if slope_7d > 5 and slope_30d > 5:
        return "climbing"
    if slope_7d < -10:
        return "declining"
    return "peak"

# ---- components (0-100 or None) ----
def demand_score(m):
    return None if m is None else round(_clamp(50 * m["avg7"] / m["base90"]), 1)

def momentum_score(m, rising_pct=None, outlier_channels=None):
    """Trends slope (+ rising share) when Trends is available; otherwise outlier evidence from YouTube (5 channels = 100)."""
    if m is not None:
        r = m["avg7"] / m["avg30"] if m["avg30"] > 0 else 1.0
        base = _clamp(50 + 100 * (r - 1))     # r=1 -> 50, r=1.5 -> 100, r=0.5 -> 0
        return round(base if rising_pct is None else 0.7 * base + 0.3 * _clamp(rising_pct), 1)
    return None if outlier_channels is None else float(_clamp(outlier_channels * 20))

def easy_score(avg_views, small_channels, n_videos, new_videos_7d):
    if not n_videos or avg_views is None:
        return None
    views = _clamp(25 * (7 - math.log10(max(avg_views, 1))))          # 1e3 views -> 100, 1e7 -> 0
    small = 100 * small_channels / n_videos
    newv = _clamp(100 - 10 * (new_videos_7d or 0))
    return round(0.4 * views + 0.4 * small + 0.2 * newv, 1)

def freshness_score(avg_vph, young_share):
    if avg_vph is None:
        return None
    return round(0.7 * _clamp(25 * math.log10(1 + avg_vph)) + 0.3 * 100 * (young_share or 0), 1)

def youtube_metrics(videos, now_days=None):
    """videos from providers.youtube_api -> aggregates for snapshot, or None if no videos."""
    if not videos:
        return None
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    age = lambda v: (now - datetime.fromisoformat(v["published_at"].replace("Z", "+00:00"))).days
    views = [v["views"] for v in videos if v["views"] is not None]
    vph = [v["vph"] for v in videos if v["vph"] is not None]
    ages = [age(v) for v in videos]
    return {
        "n": len(videos),
        "avg_views": sum(views) / len(views) if views else None,
        "avg_vph": sum(vph) / len(vph) if vph else None,
        "avg_age": sum(ages) / len(ages),
        "new7": sum(a <= 7 for a in ages),
        "young_share": sum(a <= 30 for a in ages) / len(ages),
        "small": sum(1 for v in videos if v["channel_subs"] is not None and v["channel_subs"] < 50_000),
        "outlier_channels": (len({v["channel_id"] for v in videos if (v["outlier_x"] or 0) >= 2})
                             if any(v["outlier_x"] is not None for v in videos) else None),   # None = chưa tính outlier (tiết kiệm quota)
    }

def compute_score(trend_m, yt_m, rising_pct=None):
    """-> dict(score, demand, momentum, easy, freshness, confidence, insufficient, missing[]).
    Score = weighted over available components (weights renormalised). Both Trends and YouTube missing -> insufficient."""
    ytm = yt_m or {}
    c = {
        "demand": demand_score(trend_m),
        "momentum": momentum_score(trend_m, rising_pct, ytm.get("outlier_channels") if yt_m else None),
        "easy": easy_score(ytm.get("avg_views"), ytm.get("small", 0), ytm.get("n", 0), ytm.get("new7")) if yt_m else None,
        "fresh": freshness_score(ytm.get("avg_vph"), ytm.get("young_share")) if yt_m else None,
    }
    missing = [k for k, v in c.items() if v is None]
    out = {"demand": c["demand"], "momentum": c["momentum"], "easy": c["easy"], "freshness": c["fresh"], "missing": missing}
    if trend_m is None and yt_m is None:
        return {**out, "score": None, "confidence": None, "insufficient": True}
    avail = {k: v for k, v in c.items() if v is not None}
    # Không chuẩn hoá lại trọng số: thành phần thiếu = 0 điểm => điểm một phần là cận dưới, không thể bơm lên "đáng làm".
    score = round(sum(W[k] * v for k, v in avail.items()), 1)
    if missing:
        score = min(score, 59.9)   # thiếu dữ liệu thì không bao giờ chạm ngưỡng 'đáng làm' (60)
    if trend_m is None or yt_m is None:
        conf = "Thấp"
    else:
        conf = "Trung bình"   # "Cao" chỉ khi forecast() thấy nguồn đồng ý + đủ lịch sử
    return {**out, "score": score, "confidence": conf, "insufficient": False}

# ---- forecast 30 days: direction + range, never a view number ----
def _line(y, ahead):
    """Đường thẳng qua y -> (giá trị chiếu `ahead` điểm tới, R², độ lệch quanh đường)."""
    n = len(y)
    xm, ym = (n - 1) / 2, sum(y) / n
    sxx = sum((i - xm) ** 2 for i in range(n))
    b = sum((i - xm) * (v - ym) for i, v in enumerate(y)) / sxx
    sst = sum((v - ym) ** 2 for v in y)
    resid = statistics.pstdev([v - (ym + b * (i - xm)) for i, v in enumerate(y)])
    return ym + b * (n - 1 - xm + ahead), (b * b * sxx / sst if sst else 0), resid

def forecast_30d(series, trend_type=None, sources_agree=True):
    """series: daily [(date, value)]. -> dict(direction up|flat|down, low, high, confidence) or None.
    Backtest trên số Trends thật (12/2026: 61 đường theo ngày + 480 mốc theo tuần): kéo thẳng xu hướng còn THUA đoán bừa 'đi ngang',
    còn 'quay về trung bình 28 ngày' thắng (ngày 65% vs 52%, tuần 45% vs 42%). Nên dự báo = TB 28 ngày; chỉ khi 28 ngày gần như
    1 đường thẳng (R² ≥ 0.85) mới kéo tiếp đường đó."""
    if not series or len(series) < 28:
        return None
    y = [p[1] for p in series[-28:]]
    cur, mean, sd = sum(y[-7:]) / 7, sum(y) / 28, statistics.pstdev(y)
    proj, r2, resid = _line(y, 30)
    if r2 < 0.85:
        proj, resid = mean, sd
    noise = sd / max(mean, 1)
    p14 = _line(y[-14:], 0)[0]   # 2 tuần gần nhất đi ngược chiều 28 ngày (vd vừa qua đỉnh) -> chưa rõ hướng
    turned = _dir(p14, y[-14]) not in ("flat", _dir(_line(y, 0)[0], y[0]))
    conf = "Cao" if (len(series) >= 80 and noise < 0.15 and sources_agree and trend_type != "spike" and not turned) else \
           "Thấp" if (noise > 0.4 or trend_type == "spike" or not sources_agree or turned) else "Trung bình"
    return {"direction": _dir(_clamp(proj), cur), "low": round(_clamp(proj - 1.5 * resid), 1), "high": round(_clamp(proj + 1.5 * resid), 1),
            "confidence": conf}

def _dir(now, before):
    return "flat" if before <= 0 else "up" if now > before * 1.1 else "down" if now < before * 0.9 else "flat"

def backtest_30d(series):
    """SCOPE backtest: giấu 30 ngày cuối, dự báo từ phần trước, so với thật.
    -> dict(hit = đúng hướng, inside = TB 7 ngày cuối thật nằm trong khoảng, flat_hit = đoán 'đi ngang' có đúng không, confidence) hoặc None."""
    if not series or len(series) < 88:
        return None
    train, v = series[:-30], [p[1] for p in series]
    fc = forecast_30d(train)
    if not fc:
        return None
    cur, act = sum(v[-37:-30]) / 7, sum(v[-7:]) / 7
    real = _dir(act, cur)
    return {"hit": fc["direction"] == real, "inside": fc["low"] <= act <= fc["high"], "flat_hit": real == "flat", "confidence": fc["confidence"]}
