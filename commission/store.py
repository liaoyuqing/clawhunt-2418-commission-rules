"""规则版本存储：文件存储用于离线试算，PostgreSQL 存储用于平台部署（接口桩见 api_stub.py）。

连接串与口令只从环境变量 COMMISSION_DB_URL 读取，不在代码里出现任何口令。
"""
from __future__ import annotations

import json
import os
from typing import Any

from .rules import DiscountTier, RuleRow, RuleSet


def ruleset_from_dict(d: dict[str, Any]) -> RuleSet:
    return RuleSet(
        version_no=int(d["version_no"]),
        effective_from=d["effective_from"],
        status=d["status"],
        rows=tuple(RuleRow(**r) for r in d["rows"]),
        discount_tiers=tuple(DiscountTier(**t) for t in d["discount_tiers"]),
        cap_per_contract_cents=d["cap_per_contract_cents"],
        primary_share_bp=d["primary_share_bp"],
        refund_round_mode=d.get("refund_round_mode", "half_up"),
    )


def load_versions(path: str) -> list[RuleSet]:
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return sorted((ruleset_from_dict(v) for v in raw), key=lambda v: v.version_no)


def db_url_from_env() -> str:
    url = os.environ.get("COMMISSION_DB_URL", "")
    if not url:
        raise RuntimeError("COMMISSION_DB_URL 未设置：数据库试算需要由运维注入连接串")
    return url
