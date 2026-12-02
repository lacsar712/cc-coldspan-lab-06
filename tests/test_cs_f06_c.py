# -*- coding: utf-8 -*-
"""争用失败测 · coldspan-06：廊道占用锁（lane_svc）。

两名记账员同时把越苗箱03并账占用同一廊道：
- 只允许一笔占用落账，第二笔必须被拒；
- 占用详情里同一廊道同一箱不得出现第二笔。
"""
from pathlib import Path
import sys
import threading

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import db
from seed import seed_data
from services import intake_svc, lane_svc

BOX = "BOX-越苗03"
LANE = "L-E3"


def _fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "coldspan.sqlite3")
    db.ensure_db()
    seed_data()


def _lot_no() -> str:
    row = next(
        r for r in intake_svc.list_items(500)
        if r["box_code"] == BOX and r["status"] == "影收"
    )
    return str(row["lot_no"])


def test_lane_occupancy_single_winner_under_race(tmp_path, monkeypatch):
    """并发双请求：同一廊道占用不得被两人同时并账成功。"""
    _fresh_db(tmp_path, monkeypatch)
    lot_no = _lot_no()
    barrier = threading.Barrier(2)
    wins: list[str] = []
    rejects: list[str] = []

    def work(actor: str) -> None:
        barrier.wait(timeout=10)
        try:
            lane_svc.occupy_lane(LANE, BOX, lot_no, actor)
            wins.append(actor)
        except ValueError as exc:
            rejects.append(str(exc))

    threads = [threading.Thread(target=work, args=(f"记账员{name}",)) for name in ("甲", "乙")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(wins) == 1, f"同一廊道被两人同时并账成功: {wins}"
    assert len(rejects) == 1, "第二笔占用必须被拒"
    occ = [o for o in lane_svc.list_occupancy(LANE) if o["box_code"] == BOX]
    assert len(occ) == 1, "占用详情里同一廊道同一箱出现第二笔"


def test_lane_occupancy_sequential_second_rejected(tmp_path, monkeypatch):
    """顺序并账：同一廊道同一箱同样不并出第二笔。"""
    _fresh_db(tmp_path, monkeypatch)
    lot_no = _lot_no()
    lane_svc.occupy_lane(LANE, BOX, lot_no, "记账员甲")
    with pytest.raises(ValueError):
        lane_svc.occupy_lane(LANE, BOX, lot_no, "记账员乙")
    occ = [o for o in lane_svc.list_occupancy(LANE) if o["box_code"] == BOX]
    assert len(occ) == 1


def test_lane_occupancy_details_visible(tmp_path, monkeypatch):
    """记账第四步：对占用详情可回读。"""
    _fresh_db(tmp_path, monkeypatch)
    lot_no = _lot_no()
    lane_svc.occupy_lane(LANE, BOX, lot_no, "记账员甲")
    occ = lane_svc.list_occupancy(LANE)
    mine = [o for o in occ if o["box_code"] == BOX]
    assert len(mine) == 1
    assert mine[0]["lane_code"] == LANE
    assert mine[0]["lot_no"] == lot_no
    assert mine[0]["actor"] == "记账员甲"
