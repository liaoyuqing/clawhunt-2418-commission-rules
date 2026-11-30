"""FastAPI 接口桩。契约固定，真实实现接入时只替换 store 层。

POST /api/v1/commission/preview   入参见 PreviewRequest，出参与 CLI --json 完全一致
GET  /api/v1/commission/versions  列出规则版本
GET  /healthz                     存活探针

启动：python -m uvicorn commission.api_stub:app --host <主机> --port <端口>
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .calculator import SettlementInput, calculate
from .store import load_versions

APP_DIR = Path(__file__).resolve().parent.parent
VERSIONS_FILE = os.environ.get("COMMISSION_VERSIONS", str(APP_DIR / "data" / "rule_versions.json"))

app = FastAPI(title="commission-calc-stub", version="1.0.0")


class PreviewRequest(BaseModel):
    """试算入参。所有金额字段单位为分(int)；比例字段单位为万分比(int)。"""

    case_id: str = Field(default="PREVIEW")
    contract_sign_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    contract_amount_cents: int = Field(ge=0)
    received_cents: int = Field(ge=0)
    deposit_cents: int = Field(default=0, ge=0)
    pass_through_cents: int = Field(default=0, ge=0)
    discount_bp: int = Field(default=10000, ge=0, le=10000)
    primary_ratio_bp: int = Field(default=10000, ge=0, le=10000)
    refund_cents: int = Field(default=0, ge=0)
    terminate_date: str | None = None


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.get("/api/v1/commission/versions")
def versions() -> list[dict]:
    return [v.to_dict() for v in load_versions(VERSIONS_FILE)]


@app.post("/api/v1/commission/preview")
def preview(req: PreviewRequest) -> dict:
    try:
        inp = SettlementInput(**req.model_dump())
        return calculate(inp, load_versions(VERSIONS_FILE))
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
