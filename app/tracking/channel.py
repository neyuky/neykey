"""Tab Kênh: đồng bộ số công khai của kênh mình (YouTube API key), lưu lịch sử theo ngày để thấy tiến trình,
đoán chủ đề / định dạng hợp kênh từ chính video của kênh, rồi gợi ý từ khóa + video ngoại lệ + kênh bứt phá cùng chủ đề.
Không AI: chủ đề = tag và tên phần đầu tiêu đề mà kênh tự đặt; 'hợp' = view so với trung vị của chính kênh."""
import json, re, statistics
from datetime import date, datetime, timedelta, timezone
from ..database import cache_get, cache_last, cache_put
from ..models.keyword import norm
from ..providers import youtube_analytics, youtube_api
from ..utils.errors import NeyKeyError

YOUNG_DAYS = 3        # video < 3 ngày chưa đủ view để so
VI_CHARS = re.compile(r"[àáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]")
FOR_YOU_TOPICS = 3    # 'Tìm cho kênh' tra 3 chủ đề tốt nhất (~120 quota mỗi chủ đề)

def link(con, profile, text):
    cid = youtube_api.resolve_channel(text)
    con.execute("UPDATE profiles SET channel_id=? WHERE id=?", (cid, profile.id)); con.commit()
    profile.channel_id = cid
    return cid

def sync(con, profile):
    """~5 quota với kênh ≤ 50 video. Ghi số kênh hôm nay + view từng video hôm nay (lịch sử để vẽ tiến trình)."""
    o = youtube_api.channel_overview(profile.channel_id)
    d = date.today().isoformat()
    con.execute("INSERT OR REPLACE INTO channel_stats VALUES(?,?,?,?,?,?,?)", (profile.id, d, o["channel_id"], o["subs"], o["views"], o["videos"], o["title"]))
    for v in o["list"]:
        con.execute("INSERT OR REPLACE INTO channel_videos VALUES(?,?,?,?,?,?,?,?,?)",
                    (profile.id, v["video_id"], v["title"], json.dumps(v["tags"], ensure_ascii=False), v["published_at"],
                     v["duration_s"], v["views"], v["likes"], v["comments"]))
        con.execute("INSERT OR REPLACE INTO channel_video_stats VALUES(?,?,?,?)", (profile.id, v["video_id"], d, v["views"]))
    con.commit()
    o["analytics_error"] = sync_analytics(con, profile)
    return o

def sync_analytics(con, profile):
    """Đã đăng nhập kênh: lấy số Analytics (không tốn quota Data API). Lỗi thì giữ số cũ, trả câu lỗi để UI báo."""
    if not youtube_analytics.signed_in(profile.channel_id):
        return None
    try:
        cache_put(con, "yt_analytics", [profile.channel_id], youtube_analytics.fetch(profile.channel_id))
    except NeyKeyError as e:
        return str(e)
    return None

def analytics(con, profile):
    """-> (ngày lấy, số Analytics) hoặc (None, None)."""
    return cache_last(con, "yt_analytics", [profile.channel_id]) if profile.channel_id else (None, None)

def sync_if_due(con, profile):
    """Gọi khi mở app / mỗi giờ: mỗi ngày 1 lần, chỉ khi đã gắn kênh."""
    if profile.channel_id and not con.execute("SELECT 1 FROM channel_stats WHERE profile_id=? AND date=?",
                                              (profile.id, date.today().isoformat())).fetchone():
        sync(con, profile)

def videos(con, profile_id, today=None):
    """Video của kênh + 'x thường lệ' (view / trung vị view các video ≥ 3 ngày tuổi) + view tăng trong 7 ngày (nếu có lịch sử)."""
    today = today or date.today()
    rows = [dict(r) for r in con.execute("""SELECT v.*, p.channel_id FROM channel_videos v JOIN profiles p ON p.id=v.profile_id
                                             WHERE v.profile_id=? ORDER BY v.published_at DESC""", (profile_id,))]
    week = (today - timedelta(days=7)).isoformat()
    for r in rows:
        r["tags"] = json.loads(r["tags"] or "[]")
        r["age_days"] = (today - date.fromisoformat(r["published_at"][:10])).days
        old = con.execute("SELECT views FROM channel_video_stats WHERE profile_id=? AND video_id=? AND date<=? ORDER BY date DESC LIMIT 1",
                          (profile_id, r["video_id"], week)).fetchone()
        r["gain_7d"] = r["views"] - old[0] if old and r["views"] is not None and old[0] is not None else None
    an = cache_last(con, "yt_analytics", [rows[0]["channel_id"]])[1] if rows and rows[0].get("channel_id") else None
    per = {v["video"]: v for v in (an or {}).get("videos", [])}
    types = (an or {}).get("types") or {}
    for r in rows:   # đã đăng nhập kênh: thêm thời lượng xem TB / % xem / sub từ video + loại do YouTube phân
        a = per.get(r["video_id"], {})
        r.update(avg_view_s=a.get("averageViewDuration"), avg_view_pct=a.get("averageViewPercentage"), subs_gained=a.get("subscribersGained"))
        r["type"], r["type_est"] = (types[r["video_id"]], False) if r["video_id"] in types else (guess_type(r), True)
    meds = {}
    for t in ("long", "shorts"):   # Shorts và video dài có mức view khác hẳn nhau: mỗi loại so với chính loại đó
        base = [r["views"] for r in rows if r["type"] == t and r["views"] is not None and r["age_days"] >= YOUNG_DAYS]
        meds[t] = statistics.median(base) if len(base) >= 3 else None
    for r in rows:
        m = meds[r["type"]]
        r["ratio"] = r["views"] / m if m and r["views"] is not None and r["age_days"] >= YOUNG_DAYS else None
    return rows, meds

def guess_type(v):
    """Chưa đăng nhập kênh thì đoán: ≤ 60 giây, hoặc ≤ 3 phút có #shorts -> Shorts. Shorts dài 1-3 phút không gắn #shorts sẽ bị đoán là video dài."""
    d = v.get("duration_s") or 0
    tags = (v.get("title") or "") + " " + " ".join(v.get("tags") or [])
    return "shorts" if 0 < d <= 60 or (d <= 180 and "#short" in tags.lower()) else "long"

def history(con, profile_id):
    return [dict(r) for r in con.execute("SELECT date,subs,views,videos,title FROM channel_stats WHERE profile_id=? ORDER BY date", (profile_id,))]

def seeds(tps):
    """Chủ đề để 'Tìm cho kênh': hợp kênh (≥ 1× thường lệ) trước; kênh chưa có chủ đề nào hợp thì lấy 3 chủ đề đầu.
    Bỏ chủ đề lồng nhau ('dopamine' / 'dopamine detox'): tra 2 lần gần như cùng kết quả, phí 100 quota."""
    out = []
    for t in [t for t in tps if (t["fit"] or 0) >= 1] or tps:
        if not any(t["topic"] in s or s in t["topic"] for s in out):
            out.append(t["topic"])
    return out[:FOR_YOU_TOPICS]

def for_you_key(profile, tps):
    return [profile.channel_id, seeds(tps), profile.country, profile.language]

def _segments(title):
    return [norm(s) for s in re.split(r"\s[|\-–:]\s|\|", title) if norm(s)]

def topics(vids, top=15, channel_title=""):
    """Chủ đề kênh đã làm: tag + phần đầu tiêu đề. Mỗi chủ đề -> các video chứa nó (trong tiêu đề hoặc tag).
    Chủ đề cùng đúng 1 nhóm video thì gộp 1 dòng. Xếp: hiệu quả (trung vị x thường lệ) x độ chắc (số video, tối đa 3)."""
    text = {v["video_id"]: norm(v["title"] + " " + " ".join(v["tags"])) for v in vids}
    first = {_segments(v["title"])[0] for v in vids if _segments(v["title"])}
    cands = ({norm(t) for v in vids for t in v["tags"]} | first) - {norm(channel_title)}
    groups = {}
    for c in cands:
        if not c or len(c) > 40 or len(c.split()) > 6:
            continue
        ids = frozenset(i for i, t in text.items() if c in t)
        if len(ids) >= 2 / 3 * len(vids) and len(vids) >= 6:   # có ở hầu hết video = định dạng/thương hiệu kênh, không phải chủ đề
            continue
        groups.setdefault(ids, []).append(c)
    ratio = {v["video_id"]: v.get("ratio") for v in vids}
    by = {v["video_id"]: v for v in vids}
    known = [v for v in vids if v.get("avg_view_pct") is not None]   # có số Analytics (đã đăng nhập kênh)
    chan_pct = _pct_medians(known)
    kv = sum(v["views"] or 0 for v in known)
    chan_rate = sum(v["subs_gained"] or 0 for v in known) / kv if kv else 0
    out = []
    for ids, names in groups.items():
        rs = [ratio[i] for i in ids if ratio[i] is not None]
        if not ids or (len(ids) == 1 and (not rs or rs[0] < 2)):   # 1 video chỉ đáng kể khi nó là hit
            continue
        names.sort(key=lambda c: (c not in first, -sum(c in norm(" ".join(v["tags"])) for v in vids), len(c), c))   # tên tiêu đề, rồi tag dùng nhiều nhất
        t = {"topic": names[0], "also": names[1:4], "videos": len(ids), "ratio": statistics.median(rs) if rs else None, "pct": None, "subs": None}
        t["fit"] = t["ratio"]
        an = [by[i] for i in ids if by[i].get("avg_view_pct") is not None]
        if an and chan_pct:
            t["pct"] = statistics.median(v["avg_view_pct"] for v in an)
            t["subs"] = sum(v["subs_gained"] or 0 for v in an)
            if t["fit"] is not None:
                # hợp kênh = view x giữ chân x kéo sub, so với chính kênh (giữ chân so cùng loại Shorts/dài). Sub ít nên chỉ tính nửa để 1-2 sub không lật thứ hạng
                t["fit"] *= min(max(statistics.median(v["avg_view_pct"] / chan_pct[v.get("type", "long")] if chan_pct[v.get("type", "long")] else 1 for v in an), 0.5), 2)
                if chan_rate:
                    v_sum = sum(v["views"] or 0 for v in an)
                    t["fit"] *= min(max((t["subs"] / v_sum / chan_rate + 1) / 2, 0.5), 1.5) if v_sum else 1
        out.append(t)
    out.sort(key=lambda t: (-(t["fit"] or 0) * min(t["videos"], 3) / 3, -t["videos"]))   # 1 video trúng có thể là may: chủ đề thắng nhiều video xếp trên
    return out[:top]

def drop_offs(vids, an, min_views=20):
    """Chỗ người xem bỏ sớm. Nguồn lượt xem: xem TB < 1/3 mức kênh. Video: view cao (≥ 1.5x) mà % xem < 0.6 lần trung vị kênh.
    Cả hai: được bấm vào nhưng không giữ được -> tiêu đề/thumbnail hứa khác nội dung, hoặc mở đầu chậm."""
    tot = (an or {}).get("total", {})
    avg = tot.get("averageViewDuration")
    src = [r for r in (an or {}).get("traffic", []) if avg and r["views"] >= min_views and r["estimatedMinutesWatched"] * 60 / r["views"] < avg / 3]
    med = _pct_medians([v for v in vids if v.get("avg_view_pct") is not None])
    bad = [v for v in vids if v.get("avg_view_pct") is not None and (v.get("ratio") or 0) >= 1.5 and v["avg_view_pct"] < 0.6 * med[v.get("type", "long")]]
    return src, bad, med

def _pct_medians(vids):
    """Trung vị % xem theo loại: Shorts thường xem > 70%, video dài 20-40%, trộn chung thì Shorts nào cũng 'tốt', video dài nào cũng 'tệ'."""
    return {t: statistics.median(ps) for t in ("long", "shorts") if (ps := [v["avg_view_pct"] for v in vids if v.get("type", "long") == t])}

def formats(vids):
    """Định dạng lặp lại trong tiêu đề (phần sau dấu |, 'Tập N') và độ dài video: nhóm có vs không, so trung vị view."""
    old = [v for v in vids if v.get("ratio") is not None]
    if len(old) < 4:
        return []
    feats = {}
    for v in old:
        segs = _segments(v["title"])[1:]
        keys = {s for s in segs if not re.match(r"tập \d+", s)}
        if re.search(r"\btập \d+", norm(v["title"])):
            keys.add("series nhiều tập (tập N)")
        d = v["duration_s"] or 0
        if v.get("type") != "shorts":   # Shorts đã so riêng với Shorts: so độ dài Shorts với video dài không có nghĩa
            keys.add("1–3 phút" if d <= 180 else "3–8 phút" if d <= 480 else "dài hơn 8 phút")
        for k in keys:
            feats.setdefault(k, set()).add(v["video_id"])
    out, all_ids = [], {v["video_id"] for v in old}
    for k, ids in sorted(feats.items(), key=lambda f: -len(f[1])):
        if any(ids == f["ids"] or ids == all_ids - f["ids"] for f in out):   # '1–3 phút' = phần bù của '3–8 phút': cùng 1 thông tin
            continue
        yes = [v["ratio"] for v in old if v["video_id"] in ids]
        no = [v["ratio"] for v in old if v["video_id"] not in ids]
        if len(yes) >= 2 and no:
            out.append({"format": k, "n": len(yes), "with": statistics.median(yes), "without": statistics.median(no), "n_without": len(no), "ids": ids})
    out.sort(key=lambda f: -abs(f["with"] - f["without"]))
    return out

def matching_keywords(con, profile_id, tps, limit=30):
    """Từ trong thư viện khớp chủ đề kênh (chứa chủ đề, hoặc nằm trong chủ đề). Xếp: chủ đề hợp kênh trước, rồi điểm mới nhất."""
    fit = {n: t["fit"] for t in tps for n in [t["topic"], *t["also"]] if len(n.split()) >= 2}
    names = sorted(fit, key=lambda n: -(fit[n] or 0))   # từ khớp nhiều chủ đề: gắn chủ đề hợp kênh nhất
    rows = con.execute("""SELECT k.text, s.score, s.confidence, s.forecast_dir, s.demand, s.easy FROM keywords k
                          JOIN snapshots s ON s.id=(SELECT id FROM snapshots WHERE keyword_id=k.id ORDER BY date DESC LIMIT 1)
                          WHERE k.profile_id=? AND s.score IS NOT NULL""", (profile_id,)).fetchall()
    out = [dict(r, topic=next(n for n in names if n in r["text"] or r["text"] in n)) for r in rows
           if any(n in r["text"] or r["text"] in n for n in names)]
    for r in out:
        r["topic_ratio"] = fit[r["topic"]]
    return sorted(out, key=lambda r: (-(round(r["topic_ratio"] or 0, 1) >= 1.5), -(r["topic_ratio"] or 0) if (r["topic_ratio"] or 0) < 1.5 else 0, -r["score"]))[:limit]

def for_you(con, profile, tps, min_x=3.0):
    """Kiểu 'Dành cho bạn' của vidIQ nhưng đúng ngôn ngữ/quốc gia của profile: tìm YouTube theo chủ đề tốt nhất của kênh,
    giữ video ngoại lệ (view ≥ 3x trung vị kênh của nó) + kênh nhỏ đang có video ngoại lệ (kênh bứt phá). Cache trong ngày."""
    key = for_you_key(profile, tps)
    hit, val = cache_get(con, "channel_for_you", key)
    if hit:
        return val
    seen, outl = set(), []
    for s in key[1]:
        for v in youtube_api.search_top_videos(s, 15, profile.country, profile.language, with_outlier=True):
            if v["video_id"] in seen or v["channel_id"] == profile.channel_id:
                continue
            if profile.language == "vi" and not VI_CHARS.search(v["title"].lower()):
                continue   # shortcut: lọc ngôn ngữ chỉ cho tiếng Việt (dấu); 'dopamine' ra bài K-pop/tiếng Anh. Ngôn ngữ khác: cần nhận diện ngôn ngữ
            seen.add(v["video_id"])
            if (v["outlier_x"] or 0) >= min_x:
                outl.append({**v, "topic": s})
    outl.sort(key=lambda v: -v["outlier_x"])
    chans = {}
    for v in outl:
        if v["channel_subs"] is not None and v["channel_subs"] < 100_000:
            c = chans.setdefault(v["channel_id"], {"channel_id": v["channel_id"], "channel_title": v["channel_title"],
                                                   "subs": v["channel_subs"], "hits": 0, "best_x": 0, "topic": v["topic"]})
            c["hits"] += 1; c["best_x"] = max(c["best_x"], v["outlier_x"])
    val = {"seeds": key[1], "videos": outl, "channels": sorted(chans.values(), key=lambda c: (-c["hits"], -c["best_x"]))}
    cache_put(con, "channel_for_you", key, val)
    return val
