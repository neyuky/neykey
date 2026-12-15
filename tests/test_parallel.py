from concurrent.futures import ThreadPoolExecutor
from app.providers import autocomplete, youtube_api

def test_expand_seed_parallel_keeps_order_and_dedupes(monkeypatch):
    monkeypatch.setattr(autocomplete, "_yt", lambda q, hl, gl: [q + " x", "chung"])
    monkeypatch.setattr(autocomplete, "_google", lambda q, hl, gl: [])
    r = autocomplete.expand_seed("a", "vi", "VN", delay=0)
    texts = [x["text"] for x in r]
    assert texts[0] == "a x" and texts[1] == "chung" and texts[2] == "a a x"     # thứ tự query được giữ
    assert len(texts) == len(set(texts))

def test_quota_counter_is_thread_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube_api, "QUOTA_FILE", tmp_path / "q.json")
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda _: youtube_api._spend(1), range(80)))
    assert youtube_api.quota_used() == 80


def test_autocomplete_reports_failed_queries(monkeypatch):
    from app.providers import autocomplete as ac
    def yt(q, hl, gl):
        if q.endswith(" b"):
            raise ac.requests.RequestException("x")
        return [q + "1"]
    monkeypatch.setattr(ac, "_yt", yt)
    monkeypatch.setattr(ac, "_google", lambda q, hl, gl: (_ for _ in ()).throw(ac.requests.RequestException("x")) if q.endswith(" b") else [q + "1"])
    out = ac.expand_seed("a", "vi", "VN", delay=0)
    assert out.failed == 1 and out.total == 1 + 26 + 6 and len(out) > 20


def test_outlier_ideas_takes_tags_of_hot_videos(monkeypatch):
    from app.providers import youtube_api as yt
    vids = [{"outlier_x": 5, "tags": ["Chào Mào Mồi", "nhạc remix", "chào mào mồi"]},
            {"outlier_x": 1.2, "tags": ["chào mào núi"]},          # không outlier
            {"outlier_x": None, "tags": ["chào mào xanh"]}]       # không tính được
    monkeypatch.setattr(yt, "search_top_videos", lambda *a, **k: vids)
    ideas, n = yt.outlier_ideas("chào mào")
    assert n == 1 and [i["text"] for i in ideas] == ["chào mào mồi"]


def test_bing_everywhere_coccoc_only_vn_and_per_source_failures(monkeypatch):
    from app.providers import autocomplete as ac
    monkeypatch.setattr(ac, "_yt", lambda q, hl, gl: [q + " yt"])
    monkeypatch.setattr(ac, "_google", lambda q, hl, gl: [])
    monkeypatch.setattr(ac, "_bing", lambda q, hl, gl: [q + " bing"])
    def cc(q, hl, gl): raise ac.requests.RequestException("down")
    monkeypatch.setattr(ac, "_coccoc", cc)
    vn = ac.expand_seed("a", "vi", "VN", delay=0)
    assert {"yt_autocomplete", "bing_autocomplete"} <= {x["source"] for x in vn}
    assert vn.src_failed == {"coccoc_autocomplete": vn.total} and vn.failed == 0   # Cốc Cốc hỏng không làm hỏng query
    us = ac.expand_seed("a", "en", "US", delay=0)
    assert us.src_failed == {} and "a bing" in {x["text"] for x in us}               # ngoài VN không gọi Cốc Cốc


def test_off_topic_filter_hits_and_retry(monkeypatch):
    from app.providers import autocomplete as ac
    flaky = {"n": 0}
    def yt(q, hl, gl):
        if q == "chào mào" and flaky["n"] == 0:   # lỗi mạng 1 lần: thử lại được
            flaky["n"] += 1
            raise ac.requests.ConnectionError("blip")
        return ["chào mào hót"]
    monkeypatch.setattr(ac, "_yt", yt)
    monkeypatch.setattr(ac, "_google", lambda q, hl, gl: [])
    monkeypatch.setattr(ac, "_bing", lambda q, hl, gl: ["chào mào hót", "lonelyscreen"])
    monkeypatch.setattr(ac.time, "sleep", lambda s: None)
    r = ac.expand_seed("chào mào", "vi", "VN", delay=0)
    by = {x["text"]: x for x in r}
    assert "lonelyscreen" not in by                    # Bing lạc đề bị lọc
    assert by["chào mào hót"]["hits"] == 2             # YouTube + Bing cùng gợi ý
    assert r.src_failed.get("yt_autocomplete") is None and flaky["n"] == 1


def test_quota_follows_google_day_and_trusts_google_exhausted(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(youtube_api, "QUOTA_FILE", tmp_path / "q.json")
    (tmp_path / "q.json").write_text(json.dumps({"date": youtube_api._quota_day(), "used": 100}))
    assert youtube_api.quota_used() == 100
    (tmp_path / "q.json").write_text(json.dumps({"date": "2000-01-01", "used": 9999}))
    assert youtube_api.quota_used() == 0                       # ngày quota khác: đã reset
    class R:
        status_code, headers = 403, {"content-type": "application/json"}
        def json(self): return {"error": {"errors": [{"reason": "quotaExceeded"}], "message": "quota"}}
    monkeypatch.setattr(youtube_api.security, "load_api_key", lambda: "k")
    monkeypatch.setattr(youtube_api.requests, "get", lambda *a, **k: R())
    try:
        youtube_api.check_key(); assert False
    except youtube_api.QuotaExhausted:
        pass
    assert youtube_api.quota_remaining() == 0                  # Google nói hết thì app cũng coi là hết, không gọi tiếp
