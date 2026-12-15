from datetime import date, timedelta
from app.database import cache_put, connect
from app.models import profile, keyword, snapshot
from app.providers import youtube_api
from app.tracking import channel, tracker

def _v(i, title, tags, views, days_old=20, dur=240):
    return {"video_id": f"v{i}", "title": title, "tags": tags, "views": views, "likes": 1, "comments": 0, "duration_s": dur,
            "published_at": (date.today() - timedelta(days=days_old)).isoformat() + "T00:00:00Z"}

LIST = [_v(1, "CÔ ĐƠN GIỮA ĐÁM ĐÔNG | Tập 1: Không Ai | Phim Hoạt Hình Ngắn", ["cô đơn giữa đám đông", "cô đơn", "phim ngắn"], 10),
        _v(2, "CÔ ĐƠN TRÊN MẠNG | Tập 2: 500 Người | Phim Hoạt Hình Ngắn", ["cô đơn trên mạng", "cô đơn", "phim ngắn"], 8),
        _v(3, "BẠN BÈ | Tập 3: Bị Lợi Dụng | Phim Hoạt Hình Ngắn", ["tình bạn", "phim ngắn"], 12),
        _v(4, "HẾT TRÌ HOÃN | Bắt Đầu Hôm Nay", ["trì hoãn", "kỷ luật bản thân", "phim ngắn"], 200, dur=130),
        _v(5, "LÒNG TỰ TRỌNG | Biết Nói Không", ["kỷ luật bản thân", "phim ngắn"], 180, dur=140),
        _v(6, "VIDEO MỚI | Tập 6 | Phim Hoạt Hình Ngắn", ["phim ngắn"], 3, days_old=1)]

def _setup(tmp_path, monkeypatch, vids=LIST, subs=4):
    con = connect(tmp_path / "t.db")
    p = profile.create(con, "Chưa Muộn", "vi", "VN")
    monkeypatch.setattr(youtube_api, "channel_overview", lambda cid, **k: {"channel_id": cid, "title": "Chưa Muộn", "handle": "@x",
                                                                              "subs": subs, "views": sum(v["views"] for v in vids), "videos": len(vids), "list": vids})
    monkeypatch.setattr(youtube_api, "resolve_channel", lambda t: "UC" + "a" * 22)
    channel.link(con, p, "youtube.com/@x")
    return con, p

def test_resolve_channel_from_link_handle_and_id(monkeypatch):
    calls = []
    def fake(path, cost, **kw):
        calls.append((path, cost, kw))
        return {"items": [{"id": "UCbbbbbbbbbbbbbbbbbbbbbb"}]} if path == "channels" else {"items": [{"snippet": {"channelId": "UCcccccccccccccccccccccc"}}]}
    monkeypatch.setattr(youtube_api, "_get", fake)
    assert youtube_api.resolve_channel("https://www.youtube.com/channel/UCDCEdJ7CC-aM0RQKoM-lxLw") == "UCDCEdJ7CC-aM0RQKoM-lxLw" and not calls   # id: 0 quota
    assert youtube_api.resolve_channel("https://youtube.com/@chuamuonfilms/videos") == "UCbbbbbbbbbbbbbbbbbbbbbb"
    assert calls[-1][0] == "channels" and calls[-1][1] == 1 and calls[-1][2]["forHandle"] == "@chuamuonfilms"
    assert youtube_api.resolve_channel("Chưa Muộn") == "UCcccccccccccccccccccccc" and calls[-1][0] == "search"

def test_channel_overview_pages_and_parses_duration(monkeypatch):
    ids = [f"id{i}" for i in range(70)]
    def fake(path, cost, **kw):
        if path == "channels":
            return {"items": [{"id": "UCx", "snippet": {"title": "K"}, "statistics": {"subscriberCount": "4", "viewCount": "649", "videoCount": "70"},
                               "contentDetails": {"relatedPlaylists": {"uploads": "UUx"}}}]}
        if path == "playlistItems":
            page = ids[50:] if kw.get("pageToken") else ids[:50]
            return {"items": [{"contentDetails": {"videoId": i}} for i in page], **({} if kw.get("pageToken") else {"nextPageToken": "n"})}
        return {"items": [{"id": i, "snippet": {"title": i, "publishedAt": "2026-12-01T00:00:00Z"}, "statistics": {"viewCount": "5"},
                           "contentDetails": {"duration": "PT4M6S"}} for i in kw["id"].split(",")]}
    monkeypatch.setattr(youtube_api, "_get", fake)
    o = youtube_api.channel_overview("UCx")
    assert o["subs"] == 4 and len(o["list"]) == 70 and o["list"][0]["duration_s"] == 246 and o["list"][0]["likes"] is None
    assert youtube_api._secs("PT1H2M3S") == 3723 and youtube_api._secs("P1DT1S") == 86401

def test_sync_ratio_vs_channel_median_and_7d_gain(tmp_path, monkeypatch):
    con, p = _setup(tmp_path, monkeypatch)
    channel.sync(con, p)
    week = (date.today() - timedelta(days=7)).isoformat()
    con.execute("INSERT INTO channel_video_stats VALUES(?,?,?,?)", (p.id, "v4", week, 150)); con.commit()
    vids, med = channel.videos(con, p.id)
    r = {v["video_id"]: v for v in vids}
    assert med == {"long": 12, "shorts": None}                                               # trung vị 5 video ≥ 3 ngày (bỏ video 1 ngày tuổi)
    assert r["v4"]["ratio"] == 200 / 12 and r["v6"]["ratio"] is None  # video mới: chưa so
    assert r["v4"]["gain_7d"] == 50 and r["v1"]["gain_7d"] is None
    assert profile.get(con, p.id).channel_id == "UC" + "a" * 22
    assert channel.history(con, p.id)[-1]["subs"] == 4 and channel.history(con, p.id)[-1]["title"] == "Chưa Muộn"

def test_topics_merge_same_videos_skip_brand_and_rank_by_performance(tmp_path, monkeypatch):
    con, p = _setup(tmp_path, monkeypatch)
    channel.sync(con, p)
    vids, _m = channel.videos(con, p.id)
    tps = channel.topics(vids, channel_title="Chưa Muộn")
    names = [t["topic"] for t in tps]
    assert "phim ngắn" not in names                                # có ở mọi video = định dạng, không phải chủ đề
    top = tps[0]
    assert top["videos"] == 2 and top["ratio"] > 10 and "kỷ luật bản thân" in [top["topic"], *top["also"]]
    co = next(t for t in tps if t["topic"] == "cô đơn")
    assert co["videos"] == 2 and co["ratio"] < 1
    fm = channel.formats(vids)
    assert len(fm) == 1                                            # tập N / phim hoạt hình ngắn / 3–8 phút (và phần bù 1–3 phút) là cùng 3 video: 1 dòng
    assert fm[0]["format"] in ("series nhiều tập (tập N)", "phim hoạt hình ngắn", "3–8 phút", "1–3 phút")
    assert fm[0]["with"] < 1 < fm[0]["without"] or fm[0]["without"] < 1 < fm[0]["with"]

def test_library_keywords_matching_channel_topics(tmp_path, monkeypatch):
    con, p = _setup(tmp_path, monkeypatch)
    channel.sync(con, p)
    keyword.upsert_many(con, p.id, [{"text": t, "source": "manual"} for t in ("kỷ luật bản thân mỗi ngày", "nấu ăn", "cô đơn giữa đám đông")])
    for t, sc in (("kỷ luật bản thân mỗi ngày", 70.0), ("nấu ăn", 90.0), ("cô đơn giữa đám đông", 50.0)):
        k = keyword.get_by_text(con, p.id, t)
        con.execute("INSERT INTO snapshots(keyword_id,date,score,score_version,sources_json) VALUES(?,?,?,?,?)", (k.id, date.today().isoformat(), sc, "v", "{}"))
    con.commit()
    vids, _m = channel.videos(con, p.id)
    m = channel.matching_keywords(con, p.id, channel.topics(vids, channel_title="Chưa Muộn"))
    assert [r["text"] for r in m] == ["kỷ luật bản thân mỗi ngày", "cô đơn giữa đám đông"]   # nấu ăn điểm cao nhưng không hợp kênh
    assert m[0]["topic_ratio"] > 10 and m[1]["topic_ratio"] < 1                                   # chủ đề hợp kênh xếp trên, dù điểm thấp hơn cũng vậy

def test_for_you_outliers_breakout_channels_cached_and_skips_own(tmp_path, monkeypatch):
    con, p = _setup(tmp_path, monkeypatch)
    channel.sync(con, p)
    vids, _m = channel.videos(con, p.id)
    tps = channel.topics(vids, channel_title="Chưa Muộn")
    calls = []
    def search(q, n, region, lang, with_outlier):
        calls.append(q)
        mk = lambda i, ch, x, subs: {"video_id": f"{q}{i}", "title": "t", "channel_id": ch, "channel_title": ch, "channel_subs": subs,
                                     "views": 1000, "outlier_x": x, "vph": 1.0, "vsr": 1.0, "tags": [], "published_at": "2026-12-01T00:00:00Z"}
        vs = [mk(1, "small", 8.0, 5000), mk(2, "big", 20.0, 2_000_000), mk(3, "normal", 1.2, 3000), mk(4, p.channel_id, 50.0, 4), mk(5, "kpop", 90.0, 900)]
        for v in vs:
            v["title"] = "WING - Dopamine (Official Video)" if v["channel_id"] == "kpop" else "Hết trì hoãn ngay hôm nay"
        return vs
    monkeypatch.setattr(youtube_api, "search_top_videos", search)
    fy = channel.for_you(con, p, tps)
    n = len(calls)
    assert fy["seeds"] == channel.seeds(tps) and n == len(fy["seeds"])
    assert all(v["outlier_x"] >= 3 and v["channel_id"] != p.channel_id for v in fy["videos"])
    assert [c["channel_title"] for c in fy["channels"]] == ["small"] and fy["channels"][0]["hits"] == n   # kênh lớn không tính 'bứt phá'
    assert "kpop" not in [v["channel_id"] for v in fy["videos"]]                    # profile tiếng Việt: bỏ video tiêu đề không phải tiếng Việt
    assert channel.seeds([{"topic": "dopamine", "fit": 10}, {"topic": "dopamine detox", "fit": 9}, {"topic": "trì hoãn", "fit": 2}]) == ["dopamine", "trì hoãn"]
    channel.for_you(con, p, tps)
    assert len(calls) == n                                         # cùng ngày: dùng lại, 0 quota

def test_daily_update_syncs_channel_once_a_day(tmp_path, monkeypatch):
    con, p = _setup(tmp_path, monkeypatch)
    n = []
    real = youtube_api.channel_overview
    monkeypatch.setattr(youtube_api, "channel_overview", lambda cid, **k: (n.append(1), real(cid))[1])
    tracker.update_watchlist(p.id, con=con)
    tracker.update_watchlist(p.id, con=con)
    assert len(n) == 1 and channel.history(con, p.id)

def test_topics_weigh_retention_and_subs_when_signed_in():
    def v(i, title, views, pct, subs):
        return {"video_id": i, "title": title, "tags": [], "views": views, "ratio": views / 20, "avg_view_pct": pct, "subs_gained": subs}
    vids = [v("a", "Hút view | x", 200, 10, 0), v("b", "Hút view | y", 180, 12, 0),
            v("c", "Giữ chân | x", 150, 35, 3), v("d", "Giữ chân | y", 140, 30, 2),
            v("e", "Khác | z", 20, 20, 0), v("f", "Khác 2 | z", 20, 20, 0)]
    tps = {t["topic"]: t for t in channel.topics(vids)}
    assert tps["hút view"]["ratio"] > tps["giữ chân"]["ratio"]                       # nhiều view hơn
    assert tps["giữ chân"]["fit"] > tps["hút view"]["fit"]                           # nhưng giữ chân + kéo sub tốt hơn -> hợp kênh hơn
    assert channel.topics(vids)[0]["topic"] == "giữ chân" and channel.seeds(channel.topics(vids))[0] == "giữ chân"
    assert (tps["giữ chân"]["pct"], tps["giữ chân"]["subs"]) == (32.5, 5)
    plain = [{**x, "avg_view_pct": None, "subs_gained": None} for x in vids]           # chưa đăng nhập: hợp kênh = so thường lệ
    assert all(t["fit"] == t["ratio"] and t["pct"] is None for t in channel.topics(plain))

def test_drop_offs_flags_sources_and_videos_people_leave_early():
    an = {"total": {"averageViewDuration": 36}, "traffic": [
        {"insightTrafficSourceType": "SUBSCRIBER", "views": 275, "estimatedMinutesWatched": 21},      # 4.6 giây / lượt
        {"insightTrafficSourceType": "RELATED_VIDEO", "views": 281, "estimatedMinutesWatched": 200},
        {"insightTrafficSourceType": "EXT_URL", "views": 2, "estimatedMinutesWatched": 0}]}           # quá ít lượt để kết luận
    vids = [{"title": "hit bỏ sớm", "ratio": 3.0, "avg_view_pct": 5}, {"title": "hit tốt", "ratio": 3.0, "avg_view_pct": 30},
            {"title": "thường", "ratio": 1.0, "avg_view_pct": 20}]
    src, bad, med = channel.drop_offs(vids, an)
    assert [r["insightTrafficSourceType"] for r in src] == ["SUBSCRIBER"] and [b["title"] for b in bad] == ["hit bỏ sớm"] and med == {"long": 20}
    assert channel.drop_offs(vids, None)[0] == []                                   # chưa có Analytics tổng: không kết luận về nguồn


def test_shorts_and_long_videos_compared_within_their_own_type(tmp_path, monkeypatch):
    from datetime import date
    con = connect(tmp_path / "t.db")
    p = profile.create(con, "K", "vi", "VN")
    con.execute("UPDATE profiles SET channel_id='UCx'"); con.commit(); p.channel_id = "UCx"
    rows = [("l1", 300, 600, ""), ("l2", 100, 600, ""), ("l3", 200, 600, ""),            # video dài: trung vị 200
            ("s1", 5000, 40, ""), ("s2", 1000, 50, ""), ("s3", 2000, 170, "#shorts")]     # Shorts: trung vị 2000
    for vid, views, dur, tag in rows:
        con.execute("INSERT INTO channel_videos(profile_id,video_id,title,tags,published_at,duration_s,views,likes,comments) VALUES(?,?,?,?,?,?,?,0,0)",
                    (p.id, vid, vid + " " + tag, "[]", "2026-11-01T00:00:00Z", dur, views))
    con.commit()
    vids, meds = channel.videos(con, p.id, today=date(2026, 12, 14))
    r = {v["video_id"]: v for v in vids}
    assert meds == {"long": 200, "shorts": 2000}
    assert [r[i]["type"] for i in ("l1", "s1", "s3")] == ["long", "shorts", "shorts"] and r["s1"]["type_est"]   # chưa đăng nhập: đoán
    assert r["l1"]["ratio"] == 1.5 and r["s2"]["ratio"] == 0.5         # Shorts 1000 view là yếu so với Shorts, dù gấp 5 video dài
    assert all("Shorts" not in f["format"] and "shorts" not in f["format"] for f in channel.formats(vids))
    cache_put(con, "yt_analytics", ["UCx"], {"videos": [], "types": {"s3": "long"}})   # đăng nhập: YouTube nói s3 là video dài -> theo YouTube
    vids, meds = channel.videos(con, p.id, today=date(2026, 12, 14))
    s3 = next(v for v in vids if v["video_id"] == "s3")
    assert (s3["type"], s3["type_est"]) == ("long", False) and meds["shorts"] is None   # còn 2 Shorts: chưa đủ 3 để so

def test_guess_type():
    assert channel.guess_type({"duration_s": 59}) == "shorts" and channel.guess_type({"duration_s": 150}) == "long"
    assert channel.guess_type({"duration_s": 150, "title": "x #Shorts"}) == "shorts" and channel.guess_type({"duration_s": 400, "tags": ["#shorts"]}) == "long"
