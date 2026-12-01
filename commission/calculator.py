"""提成试算核心：纯函数，无 I/O、无时间依赖，输入相同则输出逐字段相同。

计算顺序（口径锁定；调整顺序或任一参数都必须新开版本号，旧版本只读）：
  1. 计提基数 = 实收回款 - 押金 - 代收费用，下限 0
  2. 超额累进阶梯：逐档求交集宽度，每档单独取整后相加 -> 阶梯提成
  3. 折扣系数：阶梯提成 × 系数 ÷ 10000，四舍五入 -> 合同额度
  4. 单合同封顶：合同额度与封顶值取小 -> 封顶后额度
  5. 主协分配：主谈 = 封顶后 × 主谈比例 ÷ 10000（四舍五入）；协谈 = 封顶后 - 主谈（尾差归协谈）
  6. 扣回：退款按比例扣回 / 签约 90 天内提前终止全额扣回，扣回额按主协比例分摊
  7. 应发 = 封顶后 - 扣回，主谈、协谈分别不低于 0

提示：折扣系数命中最低档时若系数低于 10000，阶梯提成会整体下调，这正是『折扣降系数』样例。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from .rules import RuleSet, select_version

EARLY_TERMINATE_DAYS = 90
BP = 10000  # 万分比基准：500 bp = 5%


def rule_half_up(numer: int, denom: int) -> int:
    """整数四舍五入：numer/denom 取整，正好 .5 时进位（远离 0），不受 Python banker's rounding 影响。

    rule_half_up(1050, 2) = 525；rule_half_up(1051, 2) = 526；rule_half_up(-1051, 2) = -526。
    """
    if denom <= 0:
        raise ValueError("denom 必须为正整数")
    sign = -1 if numer < 0 else 1
    n = abs(numer)
    return sign * ((2 * n + denom) // (2 * denom))


@dataclass(frozen=True)
class SettlementInput:
    case_id: str                    # 虚构单号
    contract_sign_date: str         # 合同签约日 YYYY-MM-DD，按此日选版本
    contract_amount_cents: int      # 合同金额（分）
    received_cents: int             # 本期实收回款（分）
    deposit_cents: int = 0          # 押金（分），从计提基数剔除
    pass_through_cents: int = 0     # 代收费用（分），从计提基数剔除
    discount_bp: int = BP           # 合同折扣率（万分比，9000 = 九折）
    primary_ratio_bp: int = BP      # 主谈占本单比例（万分比，7000 = 主谈 70%、协谈 30%）
    refund_cents: int = 0           # 本期退款（分）
    terminate_date: str | None = None  # 提前终止日；None 表示未终止


def fmt_cents(c: int) -> str:
    """展示用格式化：分 -> 『元.角分』。计算全程整数分，只有展示才换算。"""
    sign = "-" if c < 0 else ""
    c = abs(c)
    return f"{sign}{c // 100}.{c % 100:02d} 元"


def tier_breakdown(base: int, rs: RuleSet) -> tuple[int, list[dict[str, Any]]]:
    """超额累进：逐档求 [下限, 上限) 与 [0, base) 的交集宽度，每档单独四舍五入。"""
    total = 0
    detail: list[dict[str, Any]] = []
    for row in rs.rows:
        if base <= row.lower_cents:
            break
        hi = base if row.upper_cents is None else min(base, row.upper_cents)
        width = hi - row.lower_cents
        if width <= 0:
            continue
        fee = rule_half_up(width * row.rate_bp, BP)
        total += fee
        detail.append({
            "row_no": row.row_no,
            "lower_cents": row.lower_cents,
            "upper_cents": row.upper_cents,
            "rate_bp": row.rate_bp,
            "width_cents": width,
            "fee_cents": fee,
            "formula": f"{width} × {row.rate_bp} ÷ 10000 = {fee} 分",
        })
    return total, detail


def _split(total: int, part_bp: int) -> tuple[int, int]:
    """按万分比拆分 total，返回 (主谈, 协谈)。主谈四舍五入，余数（含尾差）全部归协谈。"""
    primary = rule_half_up(total * part_bp, BP)
    if primary > total:
        primary = total
    return primary, total - primary


def split_formula(total: int, part_bp: int, primary: int, coop: int) -> str:
    """主协分配的逐步算式：整除时给一行简短算式，带尾差时把四舍五入、截断值与尾差分值写出来。"""
    floor_part = total * part_bp // BP
    tail = primary - floor_part
    if tail == 0:
        return f"主谈 = {total} × {part_bp} ÷ {BP} = {primary} 分；协谈 = {total} - {primary} = {coop} 分"
    exact = f"{total * part_bp / BP:.4f}".rstrip("0").rstrip(".")
    return (f"主谈 = {total} × {part_bp} ÷ {BP} = {exact} 分，四舍五入 = {primary} 分"
            f"（按比例截断为 {floor_part} 分，尾差 {tail} 分由协谈吸收）；"
            f"协谈 = {total} - {primary} = {coop} 分；{primary} + {coop} = {total} 分")


def calculate(inp: SettlementInput, versions: list[RuleSet]) -> dict[str, Any]:
    """执行一次完整试算，返回可直接 JSON 落库/落日志的结构化结果。"""
    rs = select_version(versions, inp.contract_sign_date)

    # 1 计提基数
    base_raw = inp.received_cents - inp.deposit_cents - inp.pass_through_cents
    base = max(base_raw, 0)

    # 2 超额累进
    tier_fee, tiers = tier_breakdown(base, rs)

    # 3 折扣系数（命中第一个 max_discount_bp >= 合同折扣率 的档）
    tier = next((t for t in rs.discount_tiers if inp.discount_bp <= t.max_discount_bp), None)
    if tier is None:
        raise ValueError(f"折扣率 {inp.discount_bp} 未命中任何折扣档，请检查规则配置")
    factor_bp = tier.factor_bp
    quota = rule_half_up(tier_fee * factor_bp, BP)

    # 4 单合同封顶
    cap = rs.cap_per_contract_cents
    capped = quota if cap is None else min(quota, cap)
    cap_hit = cap is not None and quota > cap

    # 5 主协分配
    primary_cap, coop_cap = _split(capped, inp.primary_ratio_bp)

    # 6 扣回
    claw_total = 0
    claw_primary = 0
    claw_coop = 0
    claw_kind = "none"
    claw_formula = "本期无退款、未触发提前终止条款：扣回 0 分"
    if inp.terminate_date:
        gap = (date.fromisoformat(inp.terminate_date) - date.fromisoformat(inp.contract_sign_date)).days
        if 0 <= gap <= EARLY_TERMINATE_DAYS:
            claw_kind = "early_termination"
            claw_total = capped
            claw_formula = f"签约后第 {gap} 天终止（≤ {EARLY_TERMINATE_DAYS} 天）：全额扣回 {capped} 分"
        else:
            claw_kind = "ratio"
            if rs.refund_round_mode == "floor":
                claw_total = inp.refund_cents * capped // inp.contract_amount_cents
            else:
                claw_total = rule_half_up(inp.refund_cents * capped, inp.contract_amount_cents)
            claw_formula = (f"退款 {inp.refund_cents} × 已计提 {capped} ÷ 合同金额 {inp.contract_amount_cents} = {claw_total} 分"
                            f"（{rs.refund_round_mode}）")
    elif inp.refund_cents > 0:
        claw_kind = "ratio"
        if rs.refund_round_mode == "floor":
            claw_total = inp.refund_cents * capped // inp.contract_amount_cents
        else:
            claw_total = rule_half_up(inp.refund_cents * capped, inp.contract_amount_cents)
        claw_formula = (f"退款 {inp.refund_cents} × 已计提 {capped} ÷ 合同金额 {inp.contract_amount_cents} = {claw_total} 分"
                        f"（{rs.refund_round_mode}）")
    if claw_total:
        claw_primary, claw_coop = _split(claw_total, inp.primary_ratio_bp)

    # 7 应发
    net_cap = capped - claw_total
    net_primary = max(primary_cap - claw_primary, 0)
    net_coop = max(net_cap - net_primary, 0)

    steps = [
        {"step": "选版本", "formula": f"签约日 {inp.contract_sign_date} → 版本 v{rs.version_no}（{rs.effective_from} 生效）"},
        {"step": "计提基数", "formula": f"{inp.received_cents} - {inp.deposit_cents} - {inp.pass_through_cents} = {base} 分", "cents": base},
    ]
    for t in tiers:
        steps.append({"step": f"阶梯第{t['row_no']}行", "formula": t["formula"], "cents": t["fee_cents"]})
    steps += [
        {"step": "阶梯提成合计", "formula": " + ".join(str(t["fee_cents"]) for t in tiers) + f" = {tier_fee} 分", "cents": tier_fee},
        {"step": "折扣系数", "formula": f"{tier_fee} × {factor_bp} ÷ 10000 = {quota} 分", "cents": quota},
        {"step": "单合同封顶", "formula": (f"min({quota}, {cap}) = {capped} 分" if cap is not None else f"未配置封顶，额度维持 {quota} 分"), "cents": capped},
        {"step": "主协分配", "formula": split_formula(capped, inp.primary_ratio_bp, primary_cap, coop_cap), "cents": capped},
        {"step": "扣回", "formula": claw_formula, "cents": claw_total},
        {"step": "应发", "formula": f"应发 = {capped} - {claw_total} = {net_cap} 分（主谈 {net_primary} 分 + 协谈 {net_coop} 分）", "cents": net_cap},
    ]

    return {
        "case_id": inp.case_id,
        "version_no": rs.version_no,
        "effective_from": rs.effective_from,
        "base_cents": base,
        "tier_fee_cents": tier_fee,
        "factor_bp": factor_bp,
        "quota_cents": quota,
        "cap_hit": cap_hit,
        "capped_cents": capped,
        "primary_cents": primary_cap,
        "coop_cents": coop_cap,
        "clawback_kind": claw_kind,
        "clawback_cents": claw_total,
        "claw_primary_cents": claw_primary,
        "claw_coop_cents": claw_coop,
        "net_cents": net_cap,
        "net_primary_cents": net_primary,
        "net_coop_cents": net_coop,
        "tiers": tiers,
        "steps": steps,
        "net_yuan": fmt_cents(net_cap),
    }
