"""Backtest dự báo 30 ngày trên đường Trends thật đã lưu (cache, không gọi mạng)."""
import json
from ..scoring import score as sc

def run(con):
    """-> dict(n, hit%, inside%, flat%, by_conf={conf: (n, hit%)}) hoặc None nếu chưa có từ nào đủ 3 tháng số liệu."""
    rows = []
    for key, value in con.execute("SELECT key, value FROM api_cache WHERE kind='trends'"):
        k = json.loads(key)
        if len(k) == 4 and k[3] == "today 3-m" and value not in (None, "null"):
            r = sc.backtest_30d([tuple(x) for x in json.loads(value)])
            if r:
                rows.append(r)
    if not rows:
        return None
    pct = lambda xs: round(100 * sum(xs) / len(xs))
    by = {}
    for r in rows:
        by.setdefault(r["confidence"], []).append(r["hit"])
    return {"n": len(rows), "hit": pct([r["hit"] for r in rows]), "inside": pct([r["inside"] for r in rows]),
            "flat": pct([r["flat_hit"] for r in rows]), "by_conf": {c: (len(h), pct(h)) for c, h in by.items()}}
