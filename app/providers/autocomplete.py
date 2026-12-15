"""YouTube + Google Autocomplete (suggestqueries) + Bing (mọi nước) + Cốc Cốc (chỉ VN). Free, no quota. Alphabet-soup a-z + question words. Dedupe, keep source+position."""
import json, string, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import requests
from ..i18n import _
from ..utils.errors import NoNetwork

URL = "https://suggestqueries.google.com/complete/search"
QUESTIONS = {
    "vi": ["làm sao", "tại sao", "cách", "có nên", "bao lâu", "là gì"],
    "es": ["cómo", "por qué", "cuándo", "qué es", "mejor"],
    "en": ["how to", "why", "what is", "best", "should i"],
    "pt": ["como", "por que", "o que é", "melhor"],
    "fr": ["comment", "pourquoi", "c'est quoi", "meilleur"],
    "de": ["wie", "warum", "was ist", "beste"],
    "id": ["cara", "kenapa", "apa itu", "terbaik"],
}

def _yt(q, hl, gl):
    r = requests.get(URL, params={"client": "youtube", "ds": "yt", "hl": hl, "gl": gl, "q": q}, timeout=10)
    r.raise_for_status()
    t = r.text
    return [x[0] for x in json.loads(t[t.index("(") + 1:t.rindex(")")])[1]]

def _google(q, hl, gl):
    r = requests.get(URL, params={"client": "firefox", "hl": hl, "gl": gl, "q": q}, timeout=10)
    r.raise_for_status()
    return r.json()[1]

UA = {"User-Agent": "Mozilla/5.0"}   # Bing/Cốc Cốc trả rỗng hoặc chặn khi không có UA trình duyệt

def _bing(q, hl, gl):   # mọi quốc gia: mkt = ngôn ngữ-quốc gia của profile
    r = requests.get("https://api.bing.com/osjson.aspx", params={"query": q, "mkt": f"{hl}-{gl}"}, headers=UA, timeout=10)
    r.raise_for_status()
    return r.json()[1]

def _coccoc(q, hl, gl):   # trình duyệt phổ biến ở VN: chỉ gọi khi profile là VN
    r = requests.get("https://coccoc.com/composer/autocomplete", params={"q": q}, headers=UA, timeout=10)
    r.raise_for_status()
    return r.json().get("suggestions") or []

def _fetch(fn, q, hl, gl):
    """Lỗi mạng chập chờn (timeout, rớt kết nối) thì thử lại 1 lần trước khi tính là nguồn lỗi."""
    try:
        return fn(q, hl, gl)
    except requests.RequestException:
        time.sleep(0.5)
        return fn(q, hl, gl)

def _one(q, language, country, delay):
    """1 query: YouTube trước, Google bù nếu YouTube lỗi/rỗng; Bing (+ Cốc Cốc nếu VN) luôn gọi thêm để có nguồn độc lập với Google.
    -> (items[(text, source, pos)], [tên nguồn lỗi])"""
    errors, out = [], []
    chains = [(("yt_autocomplete", _yt), ("google_autocomplete", _google)), (("bing_autocomplete", _bing),)]
    if country.upper() == "VN":
        chains.append((("coccoc_autocomplete", _coccoc),))
    for chain in chains:
        for src, fn in chain:
            try:
                items = _fetch(fn, q, language, country)
            except (requests.RequestException, ValueError, KeyError, IndexError, AttributeError):
                errors.append(src)
                continue
            if items:
                out += [(t, src, pos) for pos, t in enumerate(items, 1) if isinstance(t, str)]
                break
    time.sleep(delay)
    return out, errors

class Expanded(list):
    """Kết quả + số query hỏng hẳn (mọi nguồn đều lỗi) / tổng số query + số query lỗi theo từng nguồn."""
    failed = total = 0
    src_failed = {}

OFF_GOOGLE = ("bing_autocomplete", "coccoc_autocomplete")   # máy tìm kiếm chung: hay trả từ lạc đề (vd 'lonely' -> 'lonelyscreen')

def expand_seed(seed, language="vi", country="VN", delay=0.1, progress=None, workers=8):
    """-> [{'text','source','pos','hits'}] deduped (thứ tự query giữ nguyên). hits = số nguồn khác nhau cùng gợi ý từ này
    (nhiều nguồn cùng gợi ý = tín hiệu chắc hơn). Chạy song song vài luồng: miễn phí, không quota."""
    words = set(seed.lower().split())
    queries = [seed] + [f"{seed} {c}" for c in string.ascii_lowercase] + [f"{w} {seed}" for w in QUESTIONS.get(language, [])]
    out, seen, errors, failed, by_src = Expanded(), {}, 0, 0, Counter()
    with ThreadPoolExecutor(workers) as ex:
        for i, (items, err) in enumerate(ex.map(lambda q: _one(q, language, country, delay), queries)):
            errors += len(err)
            by_src.update(err)
            failed += (not items and bool(err))
            for t, src, pos in items:
                t = " ".join(t.lower().split())
                if not t or (src in OFF_GOOGLE and not words & set(t.split())):
                    continue
                if t in seen:
                    seen[t]["srcs"].add(src)
                else:
                    seen[t] = {"text": t, "source": src, "pos": pos, "srcs": {src}}
                    out.append(seen[t])
            if progress:
                progress(i + 1, len(queries))
    if not out and errors:
        raise NoNetwork(_("Không kết nối được Autocomplete (mất mạng?)."))
    for x in out:
        x["hits"] = len(x.pop("srcs"))
    out.failed, out.total, out.src_failed = failed, len(queries), dict(by_src)
    return out
