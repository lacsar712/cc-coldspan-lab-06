# -*- coding: utf-8 -*-
"""失败测乙 · coldspan-06：对账灯（survey_svc）不得把影子标成正式收货绿。

越苗箱03 只有影收行：对账灯必须读成未收；
影收行单列在影账角，不计入已收；
并账被拒之后对账灯仍不得转绿。
"""
from pathlib import Path
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

import db
from seed import seed_data
from services import intake_svc, survey_svc

BOX = "BOX-越苗03"


def _fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "coldspan.sqlite3")
    db.ensure_db()
    seed_data()


def test_reconcile_light_marks_shadow_unreceived(tmp_path, monkeypatch):
    """对账灯只认正式收货：越苗箱03 的影行不得标成已收绿。"""
    _fresh_db(tmp_path, monkeypatch)
    light = survey_svc.reconcile_light(BOX)
    assert light["received"] is False, "对账把影子标成正式收货绿"
    assert light["light"] == "未收"
    assert light["shadow_excluded"] >= 1, "影行应被剔出正式集合"
    assert light["shadow_lots"], "影行应单列在影账角"
    assert not light["formal_lots"]


def test_reconcile_light_green_only_for_formal(tmp_path, monkeypatch):
    """对照组：有正式收货行的箱才读已收绿。"""
    _fresh_db(tmp_path, monkeypatch)
    light = survey_svc.reconcile_light("BOX-海岚01")
    assert light["received"] is True
    assert light["light"] == "已收"
    assert light["formal_lots"]


def test_reconcile_light_stays_red_after_rejected_merge(tmp_path, monkeypatch):
    """并账被拒之后对账灯仍不得转绿（联查影子对账）。"""
    _fresh_db(tmp_path, monkeypatch)
    shadow = next(
        r for r in intake_svc.list_items(500)
        if r["box_code"] == BOX and r["status"] == "影收"
    )
    with pytest.raises(ValueError):
        intake_svc.merge_to_formal(shadow["id"], "记账员甲")
    light = survey_svc.reconcile_light(BOX)
    assert light["received"] is False
    assert light["light"] == "未收"
