"""规则表数据模型与校验。

所有金额字段单位均为『分』(int)，费率字段单位均为『万分比』(int, 500 = 5%)。
数据结构与数据库 commission_rule_version / commission_rule_row 两张表一一对应，
字段名和列名保持一致，便于配置手册逐字段核对。
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass(frozen=True)
class RuleRow:
    """一条阶梯规则行（超额累进的一档）。"""

    row_no: int              # 行号，同一版本内从 1 递增
    lower_cents: int         # 本档下限（含），单位分
    upper_cents: int | None  # 本档上限（含），单位分；None 表示不封顶
    rate_bp: int             # 本档提成率，万分比整数（500 = 5%）

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DiscountTier:
    """折扣系数档：合同折扣率 <= max_discount_bp 时，提成系数为 factor_bp/10000。"""

    max_discount_bp: int   # 折扣率上限（含），万分比；10000 表示无折扣
    factor_bp: int         # 提成系数，万分比整数（10000 = 不打折）

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RuleSet:
    """一个规则表版本。version_no 单调递增，生效日 effective_from（含）。"""

    version_no: int
    effective_from: str                 # YYYY-MM-DD，按合同签约日选版本
    status: str                         # draft / pending / active / retired
    rows: tuple[RuleRow, ...]
    discount_tiers: tuple[DiscountTier, ...]
    cap_per_contract_cents: int | None  # 单合同封顶，单位分；None 表示不封顶
    primary_share_bp: int               # 主谈分配比例，万分比整数（7000 = 70%）
    refund_round_mode: str = "half_up"  # 退款扣回取整：half_up / floor

    def to_dict(self) -> dict[str, Any]:
        return {
            "version_no": self.version_no,
            "effective_from": self.effective_from,
            "status": self.status,
            "cap_per_contract_cents": self.cap_per_contract_cents,
            "primary_share_bp": self.primary_share_bp,
            "refund_round_mode": self.refund_round_mode,
            "rows": [r.to_dict() for r in self.rows],
            "discount_tiers": [d.to_dict() for d in self.discount_tiers],
        }


def validate_ruleset(rs: RuleSet) -> list[str]:
    """返回问题列表；空列表表示通过。配置保存与提交审批时都调用它。"""
    errs: list[str] = []
    if not rs.rows:
        errs.append("E01 规则表至少需要 1 条阶梯行")
    prev_upper: int | None = 0
    for idx, row in enumerate(rs.rows):
        if row.row_no != idx + 1:
            errs.append(f"E02 第 {idx + 1} 行 row_no 应为 {idx + 1}，实际 {row.row_no}")
        if row.lower_cents < 0 or (row.upper_cents is not None and row.upper_cents <= row.lower_cents):
            errs.append(f"E03 第 {row.row_no} 行区间非法：下限 {row.lower_cents} / 上限 {row.upper_cents}")
        if row.rate_bp < 0 or row.rate_bp > 10000:
            errs.append(f"E04 第 {row.row_no} 行费率 {row.rate_bp} 超出 0..10000")
        if idx == 0:
            if row.lower_cents != 0:
                errs.append(f"E05 首行下限必须为 0，实际 {row.lower_cents}")
        else:
            if prev_upper is None:
                errs.append(f"E06 第 {row.row_no} 行出现在不封顶行之后，阶梯必须连续且末行才可不封顶")
            elif row.lower_cents != prev_upper:
                errs.append(f"E06 第 {row.row_no} 行下限 {row.lower_cents} 与上一行上限 {prev_upper} 不连续")
        prev_upper = row.upper_cents
    if rs.rows and rs.rows[-1].upper_cents is not None:
        errs.append("E07 末行上限必须为不封顶（None）")
    if not rs.discount_tiers:
        errs.append("E08 折扣系数表不能为空，至少含一档 10000 封顶档")
    prev_d = -1
    for t in rs.discount_tiers:
        if t.max_discount_bp <= prev_d:
            errs.append("E09 折扣档上限必须严格递增")
        if not (0 < t.factor_bp <= 20000):
            errs.append(f"E10 折扣档系数 {t.factor_bp} 超出 1..20000")
        prev_d = t.max_discount_bp
    if rs.discount_tiers and rs.discount_tiers[-1].max_discount_bp != 10000:
        errs.append("E11 折扣档最大上限必须是 10000（覆盖无折扣合同）")
    if not (0 <= rs.primary_share_bp <= 10000):
        errs.append(f"E12 主谈分配比例 {rs.primary_share_bp} 超出 0..10000")
    if rs.cap_per_contract_cents is not None and rs.cap_per_contract_cents <= 0:
        errs.append("E13 单合同封顶必须为正整数分，或留空表示不封顶")
    if rs.refund_round_mode not in ("half_up", "floor"):
        errs.append(f"E14 退款取整方式 {rs.refund_round_mode} 仅支持 half_up / floor")
    return errs


def select_version(versions: list[RuleSet], contract_sign_date: str) -> RuleSet:
    """按合同签约日选版本：取 effective_from <= 签约日 中 version_no 最大者。"""
    cands = [v for v in versions if v.status == "active" and v.effective_from <= contract_sign_date]
    if not cands:
        raise LookupError(f"NO_VERSION: 签约日 {contract_sign_date} 之前没有已生效规则版本")
    return max(cands, key=lambda v: (v.effective_from, v.version_no))
