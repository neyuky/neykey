"""YouTube Data API v3. Quota 10000/day, search.list=100, videos/channels/playlistItems=1. Only call for top candidates.
VPH=views/hours_since_publish, Outlier=views/channel_median_of_recent_uploads, VSR=views/subs. API has NO search volume."""
import json, statistics, threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import requests
from ..config import QUOTA_FILE, YOUTUBE_QUOTA_DAILY, YOUTUBE_SEARCH_COST
from ..utils import security
from ..i18n import _
from ..utils.errors import NoApiKey, NoNetwork, NeyKeyError, QuotaExhausted

BASE = "https://www.googleapis.com/youtube/v3/"

def _quota_day():
    """Ngày quota của Google: reset 00:00 giờ Thái Bình Dương (15:00 giờ VN), không phải nửa đêm giờ máy."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    except Exception:   # máy thiếu dữ liệu múi giờ: UTC-8 (lệch 1 giờ trong mùa hè Mỹ)
        return (datetime.now(timezone.utc) - timedelta(hours=8)).date().isoformat()

def quota_used():
    try:
        d = json.loads(QUOTA_FILE.read_text())
        return d["used"] if d["date"] == _quota_day() else 0   # ước tính cục bộ
    except (OSError, ValueError, KeyError):
        return 0

def quota_remaining():
    return max(0, YOUTUBE_QUOTA_DAILY - quota_used())

_lock = threading.Lock()   # _get chạy song song: đọc-cộng-ghi quota phải nguyên tử

def _spend(n):
    with _lock:
        QUOTA_FILE.parent.mkdir(parents=True, exist_ok=True)
        QUOTA_FILE.write_text(json.dumps({"date": _quota_day(), "used": min(YOUTUBE_QUOTA_DAILY, quota_used() + n)}))

def _get(path, cost, **params):
    key = security.load_api_key()
    if not key:
        raise NoApiKey(_("Chưa có YouTube API key. Vào tab Cài đặt để nhập."))
    if cost > quota_remaining():
        raise QuotaExhausted(_("Hết quota YouTube API hôm nay (ước tính cục bộ)."))
    try:
        r = requests.get(BASE + path, params={**params, "key": key}, timeout=15)
    except requests.RequestException:
        raise NoNetwork(_("Không kết nối được YouTube API (mất mạng?)."))
    _spend(cost)
    if r.status_code == 200:
        return r.json()
    err = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
    reason = (err.get("errors") or [{}])[0].get("reason", "")
    if reason in ("quotaExceeded", "dailyLimitExceeded"):
        _spend(YOUTUBE_QUOTA_DAILY)   # Google nói hết: tin Google (key có thể bị dùng ở nơi khác), khỏi gọi tiếp tới giờ reset
    if reason in ("quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"):
        raise QuotaExhausted(_("YouTube API báo hết quota hôm nay."))
    msg = err.get("message", "")
    if reason == "keyInvalid" or "API key not valid" in msg:   # lỗi hay gặp nhất khi mới lấy key: nói rõ phải làm gì
        raise NoApiKey(_("Key không hợp lệ: kiểm tra đã copy đủ cả key chưa."))
    if reason in ("accessNotConfigured", "SERVICE_DISABLED") or "has not been used" in msg or "blocked" in msg:
        raise NoApiKey(_("Project của key chưa bật YouTube Data API v3 (bước 2), hoặc key bị giới hạn sai API."))
    raise NeyKeyError(_("YouTube API lỗi {c}: {r}", c=r.status_code, r=reason or msg[:80]))

def check_key():
    """Gọi thử 1 request rẻ nhất (1 quota). Lỗi -> NeyKeyError với câu dễ hiểu."""
    _get("i18nLanguages", 1, part="snippet")
    return True

def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

def _channel_median(channel_id):
    """Median view of the channel's recent uploads (≤20). 2 quota. None if unavailable."""
    pl = "UU" + channel_id[2:]
    try:
        ids = [i["contentDetails"]["videoId"] for i in _get("playlistItems", 1, part="contentDetails", playlistId=pl, maxResults=20)["items"]]
        views = [int(v["statistics"]["viewCount"]) for v in _get("videos", 1, part="statistics", id=",".join(ids))["items"] if "viewCount" in v["statistics"]]
    except (NeyKeyError, KeyError):
        return None
    return statistics.median(views) if len(views) >= 3 else None

def search_top_videos(keyword, max_results=10, region="VN", language="vi", with_outlier=True):
    """-> list of dicts (views, vph, vsr, outlier_x, channel_subs=None if hidden). [] if nothing found."""
    s = _get("search", YOUTUBE_SEARCH_COST, part="snippet", q=keyword, type="video", maxResults=max_results,
             regionCode=region, relevanceLanguage=language)
    ids = [i["id"]["videoId"] for i in s.get("items", [])]
    if not ids:
        return []
    vids = _get("videos", 1, part="statistics,snippet", id=",".join(ids))["items"]
    cids = list({v["snippet"]["channelId"] for v in vids})
    ch = {c["id"]: c for c in _get("channels", 1, part="statistics", id=",".join(cids))["items"]}
    if with_outlier:
        with ThreadPoolExecutor(5) as ex:
            med = dict(zip(cids, ex.map(_channel_median, cids)))
    else:
        med = {c: None for c in cids}
    now, out = datetime.now(timezone.utc), []
    for v in vids:
        sn, st = v["snippet"], v["statistics"]
        views = int(st["viewCount"]) if "viewCount" in st else None
        cs = ch.get(sn["channelId"], {}).get("statistics", {})
        subs = None if cs.get("hiddenSubscriberCount") or "subscriberCount" not in cs else int(cs["subscriberCount"])
        hours = max((now - _ts(sn["publishedAt"])).total_seconds() / 3600, 1)
        m = med[sn["channelId"]]
        out.append({"video_id": v["id"], "title": sn["title"], "tags": sn.get("tags") or [], "channel_id": sn["channelId"], "channel_title": sn["channelTitle"],
                    "channel_subs": subs, "views": views, "published_at": sn["publishedAt"],
                    "vph": None if views is None else views / hours,
                    "outlier_x": views / m if (views is not None and m) else None,
                    "vsr": views / subs if (views is not None and subs) else None})
    return out

def outlier_ideas(seed, region="VN", language="vi", n=25, min_x=3.0):
    """Kiểu 'outlier' của vidIQ/1of10: tìm seed, giữ video có view >= min_x lần trung vị kênh, lấy tag của chúng
    (tag có chung ít nhất 1 chữ với seed) làm từ khóa ứng viên. ~100 + 2/kênh quota.
    -> (ideas[{'text','source','pos'}], n_outlier_videos)"""
    vids = search_top_videos(seed, n, region, language, with_outlier=True)
    hot = sorted((v for v in vids if (v["outlier_x"] or 0) >= min_x), key=lambda v: -v["outlier_x"])
    words, seen, out = set(seed.lower().split()), set(), []
    for v in hot:
        for t in v["tags"]:
            t = " ".join(t.lower().split())
            if t not in seen and 1 < len(t) <= 60 and words & set(t.split()):
                seen.add(t)
                out.append({"text": t, "source": "yt_outlier", "pos": len(out) + 1})
    return out, len(hot)

def get_view_counts(video_ids):
    """For feedback loop. 1 quota / ≤50 ids. -> {video_id: views}"""
    res = {}
    for i in range(0, len(video_ids), 50):
        for v in _get("videos", 1, part="statistics", id=",".join(video_ids[i:i + 50]))["items"]:
            if "viewCount" in v["statistics"]:
                res[v["id"]] = int(v["statistics"]["viewCount"])
    return res

def _secs(iso):
    """ISO 8601 'PT1H2M3S' -> giây."""
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else None

def resolve_channel(text):
    """Link kênh / @handle / UC... / tên kênh -> channel id. 1 quota (handle, id), 100 quota nếu phải tìm theo tên."""
    import re
    t = text.strip()
    m = re.search(r"(UC[\w-]{22})", t)
    if m:
        return m.group(1)
    m = re.search(r"@([\w.\-À-ỹ]+)", t)
    if m:
        items = _get("channels", 1, part="id", forHandle="@" + m.group(1)).get("items") or []
        if items:
            return items[0]["id"]
    items = _get("search", YOUTUBE_SEARCH_COST, part="snippet", q=t, type="channel", maxResults=1).get("items") or []
    if not items:
        raise NeyKeyError(_("Không tìm thấy kênh '{t}'. Dán link kênh (youtube.com/@ten-kenh).", t=t))
    return items[0]["snippet"]["channelId"]

def channel_overview(channel_id, max_videos=200):
    """Số công khai của kênh + video gần nhất (≤200). ~1 + 2 quota / 50 video.
    API key chỉ thấy số công khai: KHÔNG có thời gian xem, CTR, nguồn lượt xem (cần đăng nhập chủ kênh)."""
    c = (_get("channels", 1, part="snippet,statistics,contentDetails", id=channel_id).get("items") or [None])[0]
    if not c:
        raise NeyKeyError(_("Không tìm thấy kênh '{t}'. Dán link kênh (youtube.com/@ten-kenh).", t=channel_id))
    st, pl = c["statistics"], c["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while len(ids) < max_videos:
        r = _get("playlistItems", 1, part="contentDetails", playlistId=pl, maxResults=50, **({"pageToken": tok} if tok else {}))
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        tok = r.get("nextPageToken")
        if not tok:
            break
    vids = []
    for i in range(0, len(ids[:max_videos]), 50):
        for v in _get("videos", 1, part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))["items"]:
            sn, s = v["snippet"], v["statistics"]
            vids.append({"video_id": v["id"], "title": sn["title"], "tags": sn.get("tags") or [], "published_at": sn["publishedAt"],
                         "duration_s": _secs(v["contentDetails"].get("duration")),
                         "views": int(s["viewCount"]) if "viewCount" in s else None,
                         "likes": int(s["likeCount"]) if "likeCount" in s else None,
                         "comments": int(s["commentCount"]) if "commentCount" in s else None})
    return {"channel_id": c["id"], "title": c["snippet"]["title"], "handle": c["snippet"].get("customUrl"),
            "subs": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
            "views": int(st.get("viewCount", 0)), "videos": int(st.get("videoCount", 0)), "list": vids}
