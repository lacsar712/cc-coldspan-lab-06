# -*- coding: utf-8 -*-
"""失败测甲 · coldspan-06：收货影子并账写口（intake_svc）。

越苗箱03 的影收行不得滑进正式账：
- 并账写口 merge_to_formal 必须拒回；
- 状态改写口同样不得把影收抬成正式收货；
- 并账被拒后正式行不得变多，影行仍是影收；
- 拒因写在收货详情（merge_reject_reason）；
- 收货读集合把影和正式拆开，列表各走各的。
"""
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import db
from seed import seed_data
from services import intake_svc

BOX = "BOX-越苗03"


def _fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "coldspan.sqlite3")
    db.ensure_db()
    seed_data()


def _shadow_row():
    rows = [r for r in intake_svc.list_items(500) if r["box_code"] == BOX and r["status"] == "影收"]
    assert rows, "夹具缺越苗箱03影行"
    return rows[0]


def _formal_count() -> int:
    return sum(1 for r in intake_svc.list_items(500) if r["status"] == "正式收货")


def test_shadow_row_present_in_intake(tmp_path, monkeypatch):
    """记账第一步：标出影子行 —— 越苗箱03 在到件收货里是影收。"""
    _fresh_db(tmp_path, monkeypatch)
    row = _shadow_row()
    assert row["status"] == "影收"
    assert row["lane_code"] == "L-E3"


def test_shadow_merge_into_formal_rejected(tmp_path, monkeypatch):
    """记账第二步：尝试并进正式 —— 必须被拒，正式行不变多。"""
    _fresh_db(tmp_path, monkeypatch)
    row = _shadow_row()
    before = _formal_count()
    with pytest.raises(ValueError):
        intake_svc.merge_to_formal(row["id"], "记账员甲")
    assert _formal_count() == before, "影子并账后正式行变多"
    again = intake_svc.get_item(row["id"])
    assert again["status"] == "影收", "影行被抬成正式收货"


def test_status_backdoor_merge_rejected(tmp_path, monkeypatch):
    """状态改写口是同一条并账路：影收不得被抬成正式收货。"""
    _fresh_db(tmp_path, monkeypatch)
    row = _shadow_row()
    before = _formal_count()
    with pytest.raises(ValueError):
        intake_svc.update_status(row["id"], "正式收货", "记账员乙")
    assert _formal_count() == before
    assert intake_svc.get_item(row["id"])["status"] == "影收"


def test_reject_reason_written_in_detail(tmp_path, monkeypatch):
    """记账第三步：拒因写在收货详情，可在收货列表/详情里看到。"""
    _fresh_db(tmp_path, monkeypatch)
    row = _shadow_row()
    with pytest.raises(ValueError):
        intake_svc.merge_to_formal(row["id"], "记账员甲")
    detail = intake_svc.get_item(row["id"])
    reason = str(detail.get("merge_reject_reason") or "")
    assert "影" in reason and "并" in reason, f"收货详情缺并账拒因: {reason!r}"


def test_formal_ledger_reads_split_from_shadow(tmp_path, monkeypatch):
    """拍定形态：收货读集合把影和正式拆开，各走各的。"""
    _fresh_db(tmp_path, monkeypatch)
    formal = intake_svc.list_formal()
    shadow = intake_svc.list_shadow()
    assert formal and shadow
    assert all(r["status"] == "正式收货" for r in formal)
    assert all(r["status"] == "影收" for r in shadow)
    assert any(r["box_code"] == BOX for r in shadow)
    assert all(r["box_code"] != BOX for r in formal)
