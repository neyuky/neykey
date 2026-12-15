"""Tracker: analyze keywords (Trends -> filter -> YouTube), save daily snapshots, raise alerts on stage change / new competitor.
Source failures degrade instead of crashing: that source's numbers stay NULL and sources_json says why."""
import json, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from ..config import SCORE_VERSION

BREAKOUT = 5000   # Trends related 'Breakout' = tăng > 5000%
STALE_TRENDS_DAYS = 7   # Trends bị chặn: số cũ tối đa 7 ngày vẫn dùng được (có ghi ngày), cũ hơn thì 'Thiếu dữ liệu'
from ..i18n import _, STAGE, label
from ..database import cache_get, cache_last, cache_put, connect
from ..models import keyword as kwm, profile as prm, snapshot as snm
from ..models.snapshot import Snapshot
from ..providers import autocomplete, trends, youtube_api
from ..scoring import score as sc
from ..utils.errors import NeyKeyError, QuotaExhausted, TrendsRateLimited, explain
from . import channel, feedback, lifecycle

def _status(exc):
    return {"status": "rate_limited" if isinstance(exc, (TrendsRateLimited, QuotaExhausted)) else "error", "message": explain(exc)}

def _alert(con, profile_id, keyword_id, typ, msg):
    if con.execute("SELECT 1 FROM alerts WHERE keyword_id IS ? AND type=? AND message=? AND substr(created_at,1,10)=?",
                   (keyword_id, typ, msg, datetime.now(timezone.utc).date().isoformat())).fetchone():
        return   # chạy lại cùng ngày không nhân đôi cảnh báo
    con.execute("INSERT INTO alerts(profile_id,keyword_id,type,message,created_at) VALUES(?,?,?,?,?)",
                (profile_id, keyword_id, typ, msg, datetime.now(timezone.utc).isoformat()))

def source_warnings(results):
    """Câu báo lỗi nguồn (429/hết quota/mất mạng) từ kết quả analyze, để UI không hiện 'Xong' khi thực ra nguồn đang hỏng."""
    seen = []
    for r in results:
        for name, s in r["sources"].items():
            if s["status"] in ("rate_limited", "error", "stale") and s.get("message"):   # stale: vẫn báo Google đang chặn
                w = f"{name}: {s['message']}"
                if w not in seen:
                    seen.append(w)
    return seen

def trends_cached(con, texts, profile, timeframe="today 3-m", fresh=False):
    """Trends có cache trong ngày: từ đã tra hôm nay thì không gọi lại Google (ít request hơn = ít bị 429).
    Lỗi giữa chừng: batch đã lấy vẫn được lưu, e.partial gồm cả phần lấy từ cache. fresh=True: bỏ cache (kiểm tra lại Breakout)."""
    key = lambda t: [t, profile.country, profile.language, timeframe]
    got = {}
    for t in ([] if fresh else texts):
        hit, v = cache_get(con, "trends", key(t))
        if hit:
            got[t] = v
    def store(res):
        for t, v in res.items():
            cache_put(con, "trends", key(t), v)
    miss = [t for t in texts if t not in got]
    if not miss:
        return got
    try:
        res = trends.get_interest_over_time(miss, geo=profile.country, hl=profile.language, timeframe=timeframe)
    except NeyKeyError as e:
        store(getattr(e, "partial", None) or {})
        e.partial = {**got, **(getattr(e, "partial", None) or {})}
        raise
    store(res)
    return {**got, **res}

def analyze_keywords(con, profile, texts, use_youtube=True, yt_limit=20, outlier_limit=3, progress=None, seasonal_check=False, rising=None, on_saved=None,
                     fresh_trends=False):
    """Analyze + snapshot today. Returns list of dicts (keyword, snapshot, forecast, trend_type, stage, sources). Keywords must already exist.
    rising = {từ: % tăng} lấy từ Trends related 'rising' của seed (>= BREAKOUT = Breakout -> Spike).
    on_saved() gọi sau mỗi từ đã lưu (và sau khi điền Trends 1 năm) để UI hiện kết quả dần."""
    rising = {kwm.norm(k): v for k, v in (rising or {}).items()}
    today = date.today().isoformat()
    texts = [kwm.norm(t) for t in texts]
    out = []
    def fetch_yt(t):
        try:
            return t, youtube_api.search_top_videos(t, 10, profile.country, profile.language, with_outlier=t in outlier_for), None
        except NeyKeyError as e:
            return t, None, e
    # Khoá không kèm cờ outlier: cờ đổi theo vị trí từ trong danh sách, kèm vào thì chạy lại là tra lại (mất ~100+ quota/từ).
    # Bản cache thiếu outlier vẫn dùng: outlier chỉ là tín hiệu phụ, không đáng tốn quota tra lại trong ngày.
    yt_key = lambda t: [t, profile.country, profile.language]
    def start_yt():
        """Đọc cache (ở luồng này: sqlite không dùng chung qua luồng) rồi gửi các từ còn thiếu cho YouTube chạy nền."""
        cached = {}
        for t in texts:
            if t in yt_candidates:
                hit, v = cache_get(con, "yt_search", yt_key(t))
                if hit:
                    cached[t] = (v, None)
        return cached, [ex.submit(fetch_yt, t) for t in texts if t in yt_candidates and t not in cached]

    # Mọi từ đều tra YouTube (Khám phá / Phân tích 20 từ): khỏi chờ Trends xếp hạng, chạy YouTube song song Trends ngay từ đầu.
    # Outlier (~16 request/từ) khi đó tính cho vài từ đầu danh sách (related đứng đầu) thay vì top Demand.
    early = use_youtube and yt_limit >= len(texts)
    ex = ThreadPoolExecutor(6)
    try:
        if early:
            yt_candidates, outlier_for = set(texts), set(texts[:outlier_limit])
            if progress:
                progress(0, len(texts), _("đang lấy top video YouTube + Trends…"))
            yt_cached, yt_futs = start_yt()
        t_src, series = {"status": "ok"}, {}
        try:
            series = trends_cached(con, texts, profile, fresh=fresh_trends)
        except NeyKeyError as e:
            t_src, series = _status(e), getattr(e, "partial", None) or {}   # giữ các batch đã lấy được trước khi bị 429
        stale = {}   # Google đang chặn/lỗi: dùng số Trends đã tra gần nhất (<= 7 ngày) thay vì bỏ trống, ghi rõ ngày + hạ tin cậy
        if t_src["status"] != "ok":
            week = (date.today() - timedelta(days=STALE_TRENDS_DAYS)).isoformat()
            for t in texts:
                if series.get(t) is None:
                    d, v = cache_last(con, "trends", [t, profile.country, profile.language, "today 3-m"])
                    if v and d and d >= week:
                        series[t], stale[t] = [tuple(x) for x in v], d
        metrics = {t: sc.trend_metrics(series.get(t)) for t in texts}
        if t_src["status"] == "ok" and not any(metrics.values()):
            t_src = {"status": "no_data", "message": _("Không đủ dữ liệu Trends cho các từ này.")}
        if not early:   # watchlist dài: YouTube chỉ tốn quota cho từ qua vòng Trends (Trends hỏng hết thì theo thứ tự đầu vào)
            ranked = sorted(texts, key=lambda t: -(sc.demand_score(metrics[t]) or -1))
            yt_candidates = set(ranked[:yt_limit]) if use_youtube else set()
            outlier_for = set(ranked[:outlier_limit])
            if progress and yt_candidates:
                progress(0, len(texts), _("đang lấy top video YouTube + Trends 12 tháng…"))
            yt_cached, yt_futs = start_yt()
        with_data = [t for t in texts if metrics[t]]
        def fetch_year():   # 12 tháng (theo tuần): thêm 1 call/5 từ, chỉ cho từ đã có số Trends
            try:
                return trends_cached(con, with_data, profile, "today 12-m") if with_data else {}
            except NeyKeyError as e:
                return getattr(e, "partial", None) or {}
        # Khám phá: chấm + lưu từng từ ngay khi YouTube của từ đó xong (UI hiện dần), Trends 1 năm điền sau cùng
        late_year = early and on_saved is not None and not seasonal_check
        year = {} if late_year else fetch_year()
        peak_week = {}
        if seasonal_check:   # Trends 5 năm: thêm 1 call/5 từ, chỉ dùng cho watchlist hằng ngày
            try:
                long = trends_cached(con, [t for t in texts if metrics[t]][:15], profile, "today 5-y")
                peak_week = {t: w for t, v in long.items() if (w := sc.seasonal_peak_week(v))}
            except NeyKeyError:
                pass   # không có 5 năm thì coi như không theo mùa; 3 tháng vẫn đủ phân tích
        def ready():   # từ nào có kết quả YouTube trước thì chấm trước
            yield from ((t, yt_cached.get(t, (None, None))) for t in texts if t not in yt_candidates or t in yt_cached)
            for f in as_completed(yt_futs):
                t, v, e = f.result()
                if e is None:
                    cache_put(con, "yt_search", yt_key(t), v)
                yield t, (v, e)
        for i, (t, (vids, e)) in enumerate(ready()):
            if progress:
                progress(i + 1, len(texts), t)
            kw = kwm.get_by_text(con, profile.id, t)
            per_yt = {"status": "skipped"} if t not in yt_candidates else _status(e) if e else {"status": "ok"}
            ytm = sc.youtube_metrics(vids)
            m = metrics[t]
            rp = rising.get(t)
            res = sc.compute_score(m, ytm, rp)
            tt = sc.classify_trend(m["s7"], m["s30"], t in peak_week) if m else None
            if rp is not None and rp >= BREAKOUT:   # SCOPE: Breakout >5000% = Spike, chỉ làm Short/nhanh
                tt = "spike"
                cache_put(con, "breakout_check", [kw.id], time.time())   # mốc để kiểm tra lại sau 6-12h
            # outlier chưa tính (None) thì không có bằng chứng để bất đồng: không hạ độ tin cậy
            agree = not (m and ytm and ytm["outlier_channels"] is not None and ((tt == "climbing") != (ytm["outlier_channels"] >= 2) and tt in ("climbing", "declining")))
            fc = sc.forecast_30d(series.get(t), tt, agree) if m else None
            # nhãn phẳng ('peak') mà dự báo 30 ngày lên/xuống thì nhãn sai: theo dự báo
            if tt == "peak" and fc and fc["direction"] != "flat":
                tt = "climbing" if fc["direction"] == "up" else "declining"
            stage, changed = lifecycle.next_stage(kw.stage, tt, ytm["outlier_channels"] if ytm else None)
            if t in stale:
                res["confidence"] = "Thấp" if res["confidence"] else None
            elif res["confidence"] == "Trung bình" and fc and fc["confidence"] == "Cao":
                res["confidence"] = "Cao"
            elif res["confidence"] == "Trung bình" and fc and fc["confidence"] == "Thấp":
                res["confidence"] = "Thấp"
            src = {"trends": {"status": "stale", "date": stale[t], "message": t_src.get("message")} if t in stale else
                             ({"status": "ok"} if m else {"status": "no_data"}) if series.get(t) is not None else
                             ({"status": "no_data"} if t_src["status"] == "ok" else t_src),
                   "youtube_api": ({"status": "no_data"} if per_yt["status"] == "ok" and not vids else per_yt),
                   "autocomplete": {"status": "ok"}}
            ev = []
            if t in stale:
                ev.append(_("Trends lấy từ ngày {d} (Google đang chặn/lỗi)", d=f"{stale[t][8:10]}/{stale[t][5:7]}"))
            if m:
                ev.append(_("Trends TB7={a:.1f} vs nền 90 ngày={b:.1f}, đổi 7d {c:+.0f}%, 30d {d:+.0f}%", a=m['avg7'], b=m['base90'], c=m['s7'], d=m['s30']))
            if ytm:
                ev.append(_("Top10: view TB {v:,.0f}, {s} kênh nhỏ, {o} kênh có video outlier", v=ytm['avg_views'], s=ytm['small'],
                           o=ytm['outlier_channels'] if ytm['outlier_channels'] is not None else '?'))
            if rp is not None and rp >= BREAKOUT:
                ev.append(_("Breakout trên Trends related (+{p:.0f}%), chỉ nên làm Short/nhanh", p=rp))
            if res["missing"]:
                ev.append(_("Thiếu: {m}", m=", ".join(res["missing"])))
            prev = snm.latest(con, kw.id)
            s = Snapshot(keyword_id=kw.id, date=today, sources_json=json.dumps(src, ensure_ascii=False), score_version=SCORE_VERSION,
                         insufficient=int(res["insufficient"]),
                         trends_avg7=m and m["avg7"], trends_base90=m and m["base90"],
                         top10_avg_views=ytm and ytm["avg_views"], top10_avg_vph=ytm and ytm["avg_vph"],
                         top10_avg_age_days=ytm and ytm["avg_age"], new_videos_7d=ytm and ytm["new7"],
                         small_channels_top10=ytm and ytm["small"], outlier_channels=ytm and ytm["outlier_channels"],
                         demand=res["demand"], momentum=res["momentum"], easy=res["easy"], freshness=res["freshness"],
                         score=res["score"], confidence=res["confidence"],
                         forecast_dir=fc and fc["direction"], forecast_low=fc and fc["low"], forecast_high=fc and fc["high"],
                         evidence="; ".join(ev) or None, rising_pct=rp,
                         growth_3m=sc.growth_pct(series.get(t), 14) if m else None, growth_12m=sc.growth_pct(year.get(t), 4))
            old = con.execute("SELECT demand,momentum,easy,freshness FROM snapshots WHERE keyword_id=? AND date=?", (kw.id, today)).fetchone()
            n_new = sum(x is not None for x in (s.demand, s.momentum, s.easy, s.freshness))
            failed = any(v["status"] in ("rate_limited", "error") for v in src.values())
            # Không để lần chạy xấu hơn (nguồn đang lỗi) ghi đè snapshot tốt cùng ngày, và không ghi snapshot NULL vì nguồn lỗi vào lịch sử.
            if (old is not None and n_new < sum(x is not None for x in tuple(old))) or (old is None and failed and n_new == 0):
                out.append({"keyword": t, "snapshot": snm.latest(con, kw.id) or s, "trend_type": kw.trend_type or None,
                            "stage": kw.stage, "forecast": None, "sources": src})
                on_saved and on_saved()
                continue
            snm.save(con, s, vids or ())
            con.execute("UPDATE keywords SET stage=?, trend_type=? WHERE id=?", (stage, tt, kw.id))
            if changed and kw.stage:
                _alert(con, profile.id, kw.id, "stage_change", _("'{t}': {a} → {b}", t=t, a=label(STAGE, kw.stage), b=label(STAGE, stage)))
            if t in peak_week and 1 <= (peak_week[t] - date.today().isocalendar()[1]) % 52 <= 6:
                _alert(con, profile.id, kw.id, "season_soon", _("'{t}': mùa cao điểm quanh tuần {w}, còn vài tuần", t=t, w=peak_week[t]))
            if vids and prev:
                old = {r[0] for r in con.execute("SELECT v.channel_id FROM videos_used v JOIN snapshots s ON s.id=v.snapshot_id WHERE s.keyword_id=? AND s.date<?", (kw.id, today))}
                new = {v["channel_id"] for v in vids} - old
                if old and new:
                    _alert(con, profile.id, kw.id, "new_competitor", _("'{t}': {n} kênh mới vào top 10", t=t, n=len(new)))
            con.commit()
            out.append({"keyword": t, "snapshot": s, "trend_type": tt, "stage": stage, "forecast": fc, "sources": src})
            on_saved and on_saved()
    finally:
        ex.shutdown(wait=True)
    if late_year and (year := fetch_year()):
        for o in out:
            snap = o["snapshot"]
            if snap.date == today and (g := sc.growth_pct(year.get(o["keyword"]), 4)) is not None:
                snap.growth_12m = g
                con.execute("UPDATE snapshots SET growth_12m=? WHERE keyword_id=? AND date=?", (g, snap.keyword_id, today))
        con.commit()
        on_saved()
    return out

NEW_KW_SEEDS = 3   # mỗi ngày nở lại tối đa 3 seed của watchlist (Autocomplete miễn phí, ~15s/seed)

def check_new_keywords(con, p, progress=None):
    """SCOPE 'báo khi từ mới xuất hiện': nở lại seed của các từ đang theo dõi, từ chưa từng thấy -> lưu + cảnh báo new_keyword.
    Mỗi seed 1 lần/ngày (đánh dấu trong api_cache). -> số từ mới."""
    seeds = [r[0] for r in con.execute("SELECT seed FROM keywords WHERE profile_id=? AND watchlist=1 AND seed<>'' "
                                       "GROUP BY seed ORDER BY MAX(id) DESC LIMIT ?", (p.id, NEW_KW_SEEDS))]
    total = 0
    for s in seeds:
        key = [s, p.country, p.language]
        if cache_get(con, "seed_check", key)[0]:
            continue
        if progress:
            progress(0, 1, _("kiểm tra từ mới cho '{s}'…", s=s))
        try:
            items = autocomplete.expand_seed(s, p.language, p.country)
        except NeyKeyError:
            continue   # mất mạng: thử lại lần mở app sau
        known = {r[0] for r in con.execute("SELECT text FROM keywords WHERE profile_id=?", (p.id,))}
        fresh = sorted((x for x in items if kwm.norm(x["text"]) not in known), key=lambda x: (-x.get("hits", 1), x["pos"]))
        kwm.upsert_many(con, p.id, fresh, seed=s)
        # Bing/Cốc Cốc đổi ~5% gợi ý giữa 2 lần gọi liền nhau (đo thật): chỉ báo từ YouTube gợi ý hoặc >=2 nguồn cùng gợi ý
        strong = [x for x in fresh if x["source"] == "yt_autocomplete" or x.get("hits", 1) >= 2]
        if strong:
            _alert(con, p.id, None, "new_keyword", _("'{s}': {n} từ mới: {w}", s=s, n=len(strong), w=", ".join(x["text"] for x in strong[:5])))
            con.commit()
            total += len(strong)
        cache_put(con, "seed_check", key, len(strong))
    return total

BREAKOUT_RECHECK_S = 6 * 3600   # SCOPE: Breakout check lại sau 6-12h (chạy khi mở app / Refresh / mỗi giờ lúc app mở)
BREAKOUT_WINDOW_S = 48 * 3600    # quá 2 ngày thì thôi: Breakout là chuyện của vài ngày

def recheck_breakouts(con, p, now=None, **kw):
    """Từ đang là Breakout (Spike) đã tra >= 6h trước: tra lại Trends (bỏ cache ngày) để biết còn nóng hay đã hạ nhiệt."""
    now = now or time.time()
    due = {}
    for kid, text in con.execute("SELECT id, text FROM keywords WHERE profile_id=? AND trend_type='spike'", (p.id,)).fetchall():
        _d, t0 = cache_last(con, "breakout_check", [kid])
        if t0 and BREAKOUT_RECHECK_S <= now - t0 <= BREAKOUT_WINDOW_S:
            due[text] = (kid, now - t0)
    if not due:
        return []
    res = analyze_keywords(con, p, list(due), fresh_trends=True, outlier_limit=0, **kw)
    for r in res:
        kid, age = due[r["keyword"]]
        if r["sources"]["trends"]["status"] in ("rate_limited", "error"):
            continue   # Trends đang chặn: mốc giữ nguyên, lần sau kiểm tra lại
        cache_put(con, "breakout_check", [kid], now)
        hot = r["trend_type"] in ("spike", "climbing")
        _alert(con, p.id, kid, "breakout_recheck", _("'{t}': kiểm tra lại Breakout sau {h:.0f}h: {s}", t=r["keyword"], h=age / 3600,
                                                      s=_("vẫn đang tăng") if hot else _("đã hạ nhiệt")))
    con.commit()
    return res

LIBRARY_SCAN_DAYS = 7    # SCOPE: toàn thư viện quét hàng tuần
LIBRARY_SCAN_MAX = 20    # 20 từ/tuần ~ 1 lượt Khám phá (~2100 quota): quét hết cả nghìn từ thì quota 10k/ngày không đủ

def scan_library(con, p, **kw):
    """1 lần/tuần: phân tích lại các từ đã từng phân tích (ngoài watchlist) mà quá 7 ngày chưa cập nhật, điểm cao trước."""
    day, _v = cache_last(con, "library_scan", [p.id])
    if day and (date.today() - date.fromisoformat(day)).days < LIBRARY_SCAN_DAYS:
        return []
    old = (date.today() - timedelta(days=LIBRARY_SCAN_DAYS)).isoformat()
    todo = [r[0] for r in con.execute(
        "SELECT k.text FROM keywords k JOIN snapshots s ON s.keyword_id=k.id AND s.date=(SELECT MAX(date) FROM snapshots WHERE keyword_id=k.id) "
        "WHERE k.profile_id=? AND k.watchlist=0 AND s.date<? ORDER BY (s.score IS NULL), s.score DESC LIMIT ?", (p.id, old, LIBRARY_SCAN_MAX))]
    res = analyze_keywords(con, p, todo, outlier_limit=0, seasonal_check=True, **kw) if todo else []
    if not any(r["sources"]["trends"]["status"] in ("rate_limited", "error") for r in res):   # Trends bị chặn: mai thử lại
        cache_put(con, "library_scan", [p.id], len(todo))
    return res

def update_watchlist(profile_id, con=None, **kw):
    """Daily refresh of the watchlist; skips keywords already snapshotted today. Cũng kiểm tra từ mới của seed đang theo dõi,
    kiểm tra lại Breakout sau 6h, quét thư viện hằng tuần và lấy view thật của video đã làm."""
    con = con or connect()
    p = prm.get(con, profile_id)
    today = date.today().isoformat()
    todo = [k.text for k in kwm.list_for_profile(con, profile_id, watchlist_only=True)
            if not con.execute("SELECT 1 FROM snapshots WHERE keyword_id=? AND date=?", (k.id, today)).fetchone()]
    res = analyze_keywords(con, p, todo, **{"seasonal_check": True, **kw}) if todo else []
    check_new_keywords(con, p, kw.get("progress"))
    res += recheck_breakouts(con, p, **kw) + scan_library(con, p, **kw)
    for job in (lambda: feedback.refresh_actuals(con), lambda: channel.sync_if_due(con, p)):   # view thật video đã làm; số kênh mỗi ngày (~5 quota)
        try:
            job()
        except NeyKeyError:
            pass   # hết quota/mất mạng: lần mở app sau lấy tiếp (due_checks vẫn còn)
    return res
