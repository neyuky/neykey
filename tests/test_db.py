from app.database import connect
from app.models import profile, keyword, snapshot
from app.models.snapshot import Snapshot

def test_profile_keyword_snapshot(tmp_path):
    con = connect(tmp_path / "t.db")   # file thật, không phải :memory:
    p = profile.create(con, "Chưa Muộn", "vi", "vn")
    assert p.country == "VN" and profile.list_all(con)[0].name == "Chưa Muộn"
    assert keyword.upsert_many(con, p.id, [{"text": " Cô  Đơn ", "source": "yt_autocomplete", "pos": 1}], seed="cô đơn") == 1
    assert keyword.upsert_many(con, p.id, [{"text": "cô đơn", "source": "manual"}]) == 0   # dedupe
    k = keyword.get_by_text(con, p.id, "cô đơn")
    sid = snapshot.save(con, Snapshot(keyword_id=k.id, date="2026-12-11", sources_json="{}", insufficient=1),
                        videos=[{"video_id": "x", "views": 5}])
    snapshot.save(con, Snapshot(keyword_id=k.id, date="2026-12-11", score=61.5, sources_json="{}"))  # upsert cùng ngày
    assert len(snapshot.history(con, k.id)) == 1
    assert snapshot.latest(con, k.id).score == 61.5 and snapshot.latest(con, k.id).demand is None  # NULL, không 0
    con.execute("DELETE FROM profiles WHERE id=?", (p.id,)); con.commit()
    assert con.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0] == 0  # cascade
