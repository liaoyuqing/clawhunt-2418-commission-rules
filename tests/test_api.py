"""接口桩契约测试：POST /api/v1/commission/preview 与 CLI --json 必须逐字段一致（AC2）。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commission.api_stub import app
from commission.calculator import SettlementInput, calculate
from commission.store import load_versions

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


def _cases():
    return [SettlementInput(**c) for c in json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))]


def _versions():
    return load_versions(str(ROOT / "data" / "rule_versions.json"))


def test_healthz():
    r = client.get("/healthz")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_versions_endpoint():
    r = client.get("/api/v1/commission/versions")
    assert r.status_code == 200
    body = r.json()
    assert [v["version_no"] for v in body] == [1, 2]


@pytest.mark.parametrize("case", [c.case_id for c in _cases()])
def test_preview_matches_cli_function(case):
    inp = next(c for c in _cases() if c.case_id == case)
    payload = {k: v for k, v in inp.__dict__.items() if v is not None}
    r = client.post("/api/v1/commission/preview", json=payload)
    assert r.status_code == 200, r.text
    api_res = r.json()
    fn_res = calculate(inp, _versions())
    assert api_res == json.loads(json.dumps(fn_res, ensure_ascii=False))
    assert api_res["net_cents"] == fn_res["net_cents"]


def test_preview_rejects_bad_date():
    r = client.post("/api/v1/commission/preview", json={"contract_sign_date": "2026/08/10", "contract_amount_cents": 1, "received_cents": 1})
    assert r.status_code == 422


def test_preview_no_version_before_effective():
    r = client.post("/api/v1/commission/preview", json={"contract_sign_date": "2026-01-01", "contract_amount_cents": 100, "received_cents": 100})
    assert r.status_code == 422
    assert "NO_VERSION" in r.json()["detail"]


def test_preview_rejects_negative_money():
    r = client.post("/api/v1/commission/preview", json={"contract_sign_date": "2026-08-10", "contract_amount_cents": -1, "received_cents": 1})
    assert r.status_code == 422
