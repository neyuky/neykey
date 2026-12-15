"""Profile = 1 channel/niche (language + country). Never mix libraries across profiles."""
from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass
class Profile:
    id: int = 0
    name: str = ""
    language: str = "vi"
    country: str = "VN"
    created_at: str = ""
    channel_id: str = None   # kênh YouTube đã đồng bộ (tab Kênh)

def create(con, name, language, country):
    cur = con.execute("INSERT INTO profiles(name,language,country,created_at) VALUES(?,?,?,?)",
                      (name.strip(), language, country.upper(), datetime.now(timezone.utc).isoformat()))
    con.commit()
    return get(con, cur.lastrowid)

def get(con, profile_id):
    r = con.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
    return Profile(**dict(r)) if r else None

def list_all(con):
    return [Profile(**dict(r)) for r in con.execute("SELECT * FROM profiles ORDER BY id")]
