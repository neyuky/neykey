"""Tests for scoring: weights, missing input -> no invented score, classify, forecast. Run: python -m pytest tests/"""
from app.scoring.score import (neykey_score, classify_trend, compute_score, trend_metrics, forecast_30d,
                               demand_score, momentum_score, easy_score)

def series(vals):
    return [(f"d{i}", float(v)) for i, v in enumerate(vals)]

YT = {"n": 10, "avg_views": 20_000, "avg_vph": 50, "avg_age": 200, "new7": 1, "young_share": 0.2, "small": 6, "outlier_channels": 3}

def test_weights():
    assert neykey_score(100, 100, 100, 100) == 100.0
    assert neykey_score(100, 0, 0, 0) == 40.0 and neykey_score(0, 100, 0, 0) == 30.0
    assert neykey_score(0, 0, 100, 0) == 20.0 and neykey_score(0, 0, 0, 100) == 10.0

def test_insufficient_when_no_source():
    r = compute_score(None, None)
    assert r["insufficient"] and r["score"] is None

def test_trends_too_little_data_is_none():
    assert trend_metrics(series([5] * 30)) is None           # <60 điểm
    assert trend_metrics(series([0.5] * 90)) is None         # nền < 2
    assert trend_metrics(series([0] * 75 + [12] * 15)) is None   # từ thưa: 0 rồi nhảy lên, % đổi vô nghĩa (bắt từ dữ liệu thật)

def test_missing_trends_lowers_confidence_and_flags():
    r = compute_score(None, YT)
    assert r["confidence"] == "Thấp" and "demand" in r["missing"] and r["score"] is not None
    assert r["momentum"] == 60.0                              # 3 kênh outlier * 20

def test_full_data_scores_between_0_100():
    m = trend_metrics(series([10] * 83 + [20] * 7))
    r = compute_score(m, YT)
    assert 0 <= r["score"] <= 100 and r["missing"] == [] and r["demand"] > 90

def test_demand_is_ratio_to_90d_baseline():
    assert demand_score({"avg7": 10, "base90": 10}) == 50.0
    assert momentum_score({"avg7": 15, "avg30": 10}) == 100.0
    assert momentum_score({"avg7": 5, "avg30": 10}) == 0.0

def test_easy_prefers_small_channels_and_low_views():
    assert easy_score(1_000, 10, 10, 0) == 100.0
    assert easy_score(10_000_000, 0, 10, 10) == 0.0
    assert easy_score(None, 0, 0, 0) is None

def test_classify():
    assert classify_trend(500, 20, False) == "spike"
    assert classify_trend(15, 20, False) == "climbing"
    assert classify_trend(-30, 10, False) == "declining"
    assert classify_trend(0, 2, False) == "peak"
    assert classify_trend(500, 500, True) == "seasonal"

def test_forecast_direction_and_missing():
    assert forecast_30d(series(range(10))) is None            # thiếu dữ liệu
    up = forecast_30d(series([10 + 0.5 * i for i in range(90)]))
    assert up["direction"] == "up" and up["low"] <= up["high"]
    assert forecast_30d(series([20] * 90))["direction"] == "flat"
    assert forecast_30d(series([50 - 0.4 * i for i in range(90)]))["direction"] == "down"
    assert forecast_30d(series([10 + 0.5 * i for i in range(90)]), sources_agree=False)["confidence"] == "Thấp"
    # vừa qua đỉnh (như "vầng trăng cô đơn" 14/12/2026): vọt lên rồi 2 tuần nay giảm -> không được báo "Tăng"
    # (chỉ nhìn 28 ngày thì chuỗi này ra "up" vì còn dính đoạn vọt lên)
    peak = series([5] * 62 + [5 + 7 * i for i in range(14)] + [96 - 3 * i for i in range(14)])
    f = forecast_30d(peak)
    assert f["direction"] != "up" and f["confidence"] == "Thấp"     # Thấp: UI ghi "Chưa chắc"
    # răng cưa quanh 1 mức (Trends thật hay vậy): tuần cuối nhô lên thì dự báo quay về trung bình, không kéo thẳng lên
    saw = series([30 + (8 if i % 7 < 3 else -8) for i in range(83)] + [45] * 7)
    assert forecast_30d(saw)["direction"] == "down"


def test_seasonal_peak_week():
    import datetime as dt
    from app.scoring.score import seasonal_peak_week
    d0 = dt.date(2021, 1, 4)
    pts = [((d0 + dt.timedelta(weeks=i)).isoformat(), 10) for i in range(260)]
    assert seasonal_peak_week(pts) is None                       # phẳng: không theo mùa
    pts = [(d, 100 if dt.date.fromisoformat(d).isocalendar()[1] == 40 else v) for d, v in pts]
    assert seasonal_peak_week(pts) == 40                         # đỉnh tuần 40 mỗi năm
    assert seasonal_peak_week(pts[:100]) is None                 # thiếu dữ liệu


def test_growth_pct():
    from app.scoring.score import growth_pct
    s = lambda v: [("d", x) for x in v]
    assert growth_pct(s([10] * 4 + [20] * 4), 4) == 100
    assert growth_pct(s([0] * 8), 4) is None          # đầu ~0: % vô nghĩa
    assert growth_pct(s([5] * 5), 4) is None          # thiếu điểm

def test_backtest_hides_last_30_days():
    from app.scoring.score import backtest_30d
    series = lambda vals: [(f"d{i}", float(v)) for i, v in enumerate(vals)]
    assert backtest_30d(series([20] * 50)) is None                              # chưa đủ 3 tháng
    r = backtest_30d(series([20 + 0.5 * i for i in range(90)]))                  # tăng đều: dự báo phải trúng "up"
    assert r["hit"] and not r["flat_hit"]
    assert backtest_30d(series([30] * 60 + [5] * 30))["hit"] is False            # rơi đột ngột trong 30 ngày giấu: không đoán được
