"""Keyword. Score/trend numbers live in snapshots (each with source+date), not here."""
from dataclasses import dataclass
from datetime import date

@dataclass
class Keyword:
    id: int = 0
    profile_id: int = 0
    text: str = ""
    seed: str = ""
    source: str = "manual"
    suggest_pos: int = 0
    stage: str = ""        # new/rising/peak/declining/dormant_seasonal
    trend_type: str = ""   # spike/climbing/seasonal
    watchlist: int = 0

_COLS = ("id", "profile_id", "text", "seed", "source", "suggest_pos", "stage", "trend_type", "watchlist")

def _row(r):
    return Keyword(**{c: (r[c] if r[c] is not None else getattr(Keyword, c, "")) for c in _COLS})

def norm(text):
    return " ".join(text.lower().split())

def upsert_many(con, profile_id, items, seed=""):
    """items: [{'text','source','pos'}]. Existing keywords keep their data. Returns number of NEW keywords."""
    today, new = date.today().isoformat(), 0
    for it in items:
        t = norm(it["text"])
        if not t:
            continue
        cur = con.execute("INSERT OR IGNORE INTO keywords(profile_id,text,seed,source,suggest_pos,first_seen) VALUES(?,?,?,?,?,?)",
                          (profile_id, t, seed, it.get("source", "manual"), it.get("pos"), today))
        new += cur.rowcount
    con.commit()
    return new

def get_by_text(con, profile_id, text):
    r = con.execute("SELECT * FROM keywords WHERE profile_id=? AND text=?", (profile_id, norm(text))).fetchone()
    return _row(r) if r else None

def list_for_profile(con, profile_id, watchlist_only=False):
    q = "SELECT * FROM keywords WHERE profile_id=?" + (" AND watchlist=1" if watchlist_only else "") + " ORDER BY id"
    return [_row(r) for r in con.execute(q, (profile_id,))]

def set_watchlist(con, keyword_id, on=True):
    con.execute("UPDATE keywords SET watchlist=? WHERE id=?", (1 if on else 0, keyword_id))
    con.commit()
