"""Google Trends provider (pytrends==4.9.2, YouTube Search mode gprop=youtube). 429 -> backoff, then TrendsRateLimited.
Empty/KeyError -> None ("Không đủ dữ liệu"), never a fake 0. Keep this interface stable so the source can be swapped."""
import time
from pytrends.exceptions import ResponseError, TooManyRequestsError
from requests.exceptions import RequestException
from ..config import TRENDS_BACKOFF, TRENDS_BATCH, TRENDS_COOLDOWN, TRENDS_GAP
from ..i18n import _
from ..utils.errors import NeyKeyError, NoNetwork, TrendsRateLimited, retry_in

_blocked_until = 0.0   # sau 429: bỏ qua Trends tới mốc này (dùng chung cả app)
_last_call = 0.0       # giãn TRENDS_GAP giữa 2 request thật; lấy từ cache thì không phải chờ

def _call(fn, backoff, sleep):
    global _blocked_until, _last_call
    if time.time() < _blocked_until:
        raise TrendsRateLimited(_("Google Trends đang giới hạn tốc độ (429), tạm bỏ qua."), retry_in(_blocked_until - time.time()))
    wait = _last_call + TRENDS_GAP - time.time()
    if wait > 0:
        sleep(wait)
    i, net_retry = 0, True
    while True:
        try:
            _last_call = time.time()
            return fn()
        except TooManyRequestsError:
            if i == len(backoff):
                _blocked_until = time.time() + TRENDS_COOLDOWN
                raise TrendsRateLimited(_("Google Trends đang giới hạn tốc độ (429)."), retry_in(TRENDS_COOLDOWN))
            sleep(backoff[i]); i += 1
        except RequestException:
            if not net_retry:
                raise NoNetwork(_("Không kết nối được Google Trends (mất mạng?)."))
            net_retry = False   # Google hay ngắt kết nối 1 lần (reset 10054) rồi lại trả bình thường: thử lại 1 lần
            sleep(5)
        except KeyError:
            return None   # từ quá ít dữ liệu: pytrends không trả cột
        except ResponseError as e:   # HTTP 400/500...: báo rõ thay vì crash cả lượt phân tích
            raise NeyKeyError(_("Google Trends trả lỗi: {e}", e=str(e)[:120]))
        except (ValueError, IndexError, AttributeError, TypeError) as e:   # Google đổi định dạng (pytrends không chính thức): dùng số cũ, không dừng cả lượt
            raise NeyKeyError(_("Google Trends trả dữ liệu lạ, có thể Google vừa đổi cách trả ({e}). App dùng tạm số đã lưu; lỗi kéo dài thì vào Cài đặt → Kiểm tra bản mới.",
                                e=type(e).__name__))

def _client(hl):
    from pytrends.request import TrendReq
    return TrendReq(hl=hl, tz=-420, timeout=(10, 25))

def get_interest_over_time(keywords, geo="VN", hl="vi", timeframe="today 3-m",
                           backoff=TRENDS_BACKOFF, sleep=time.sleep):
    """-> {keyword: [(date_iso, value), ...] or None}. Daily points for 'today 3-m', weekly for 'today 5-y'.
    Chỉ dùng gprop=youtube: đã thử lấp từ thiếu số bằng Trends web (12/2026) nhưng 20 từ VN thử không lấp thêm được từ nào."""
    result = {}
    for i in range(0, len(keywords), TRENDS_BATCH):
        batch = keywords[i:i + TRENDS_BATCH]
        def fetch():
            t = _client(hl)
            t.build_payload(batch, timeframe=timeframe, geo=geo, gprop="youtube")
            return t.interest_over_time()
        try:
            df = _call(fetch, backoff, sleep)
        except NeyKeyError as e:
            e.partial = result   # các batch trước đã có số: để tracker dùng tiếp
            raise
        for k in batch:
            if df is None or df.empty or k not in df:
                result[k] = None
            else:
                result[k] = [(d.date().isoformat(), float(v)) for d, v in df[k].items()]
    return result

def get_related_rising(keyword, geo="VN", hl="vi", backoff=TRENDS_BACKOFF, sleep=time.sleep):
    """-> {'top': [(query, value)], 'rising': [(query, value)]} or None. value 5000 ≈ Breakout."""
    def fetch():
        t = _client(hl)
        t.build_payload([keyword], timeframe="today 3-m", geo=geo, gprop="youtube")
        return t.related_queries()[keyword]
    r = _call(fetch, backoff, sleep)
    if not r:
        return None
    return {k: ([] if r.get(k) is None else [tuple(x) for x in r[k].values.tolist()]) for k in ("top", "rising")}
