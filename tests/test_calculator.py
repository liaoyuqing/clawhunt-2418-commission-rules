"""试算器单元测试：覆盖口径 7 个环节与 7 个样例的固定期望值。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from commission.calculator import SettlementInput, calculate, fmt_cents, rule_half_up, tier_breakdown
from commission.rules import DiscountTier, RuleRow, RuleSet, select_version, validate_ruleset
from commission.store import load_versions

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = load_versions(str(ROOT / "data" / "rule_versions.json"))
CASES = [SettlementInput(**c) for c in json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))]


def test_rule_half_up_boundaries():
    assert rule_half_up(1050, 2) == 525
    assert rule_half_up(1051, 2) == 526      # 525.5 进位，不是 banker's 的 526/526 之争
    assert rule_half_up(1053, 2) == 527
    assert rule_half_up(-1051, 2) == -526    # 远离 0
    assert rule_half_up(0, 7) == 0
    with pytest.raises(ValueError):
        rule_half_up(1, 0)


def test_fmt_cents():
    assert fmt_cents(0) == "0.00 元"
    assert fmt_cents(5) == "0.05 元"
    assert fmt_cents(123456789) == "1234567.89 元"
    assert fmt_cents(-1234) == "-12.34 元"


def test_select_version_by_sign_date():
    assert select_version(VERSIONS, "2026-09-30").version_no == 1
    assert select_version(VERSIONS, "2026-10-01").version_no == 2   # 生效日当天即用新版本
    with pytest.raises(LookupError):
        select_version(VERSIONS, "2026-06-30")


def test_tier_breakdown_cross_tier():
    rs = select_version(VERSIONS, "2026-08-10")
    total, detail = tier_breakdown(25000000, rs)
    assert [d["width_cents"] for d in detail] == [10000000, 15000000]
    assert total == 300000 + 300000


def test_validate_ruleset_catches_gaps():
    good = select_version(VERSIONS, "2026-08-10")
    assert validate_ruleset(good) == []
    bad = RuleSet(
        version_no=9, effective_from="2026-12-01", status="draft",
        rows=(RuleRow(1, 0, 10000000, 300), RuleRow(2, 12000000, None, 200)),
        discount_tiers=(DiscountTier(10000, 10000),),
        cap_per_contract_cents=-1, primary_share_bp=7000,
    )
    codes = [e[:3] for e in validate_ruleset(bad)]
    assert "E06" in codes and "E13" in codes


EXPECTED = {
    "N01": dict(version_no=1, base=20000000, tier=500000, quota=500000, capped=500000, net=500000),
    "N02": dict(version_no=2, base=39700000, tier=707000, quota=707000, capped=707000, net=707000),
    "N03": dict(version_no=1, base=30000000, tier=700000, quota=630000, capped=630000, net=630000),
    "N04": dict(version_no=1, base=120000000, tier=1600000, quota=1600000, capped=1500000, net=1500000),
    "N05": dict(version_no=2, base=8000040, tier=200001, quota=200001, capped=200001, net=200001),
    "N06": dict(version_no=1, base=60000000, tier=1000000, quota=1000000, capped=1000000, net=600000),
    "N07": dict(version_no=1, base=20000000, tier=500000, quota=475000, capped=475000, net=403750),
}


@pytest.mark.parametrize("case_id", list(EXPECTED))
def test_samples_named_expected(case_id):
    inp = next(c for c in CASES if c.case_id == case_id)
    res = calculate(inp, VERSIONS)
    exp = EXPECTED[case_id]
    assert res["version_no"] == exp["version_no"]
    assert res["base_cents"] == exp["base"]
    assert res["tier_fee_cents"] == exp["tier"]
    assert res["quota_cents"] == exp["quota"]
    assert res["capped_cents"] == exp["capped"]
    assert res["net_cents"] == exp["net"]


def test_n04_cap_triggered():
    inp = next(c for c in CASES if c.case_id == "N04")
    res = calculate(inp, VERSIONS)
    assert res["cap_hit"] is True
    assert res["quota_cents"] - res["capped_cents"] == 100000


def test_n05_primary_coop_split_sums_to_total():
    inp = next(c for c in CASES if c.case_id == "N05")
    res = calculate(inp, VERSIONS)
    # 主谈 200001 × 7000 ÷ 10000 = 140000.7 四舍五入 = 140001（截断 140000，尾差 1 分归协谈）
    assert res["primary_cents"] == 140001
    assert res["coop_cents"] == 60000
    assert res["primary_cents"] + res["coop_cents"] == res["capped_cents"]


def test_exists_nonzero_tail_sample():
    """至少存在一个文档样例：主谈+协谈=额度、协谈≥1、且主谈≠floor(额度×比例/10000)（确实产生非零尾差）。"""
    docs_cases = [c for c in CASES if c.case_id in ("N01", "N02", "N03", "N04", "N05", "N06")]
    tail_cases = []
    for inp in docs_cases:
        res = calculate(inp, VERSIONS)
        total = res["capped_cents"]
        primary = res["primary_cents"]
        coop = res["coop_cents"]
        floor_part = total * inp.primary_ratio_bp // 10000
        if primary + coop == total and coop >= 1 and primary != floor_part:
            tail_cases.append(inp.case_id)
    assert tail_cases, "没有任何样例产生非零尾差"
    assert "N05" in tail_cases
    # N05 的尾差正好是 1 分，且「主协分配」这一步把四舍五入与尾差写进了算式
    n05 = calculate(next(c for c in CASES if c.case_id == "N05"), VERSIONS)
    assert n05["primary_cents"] - (n05["capped_cents"] * 7000 // 10000) == 1
    step = next(s for s in n05["steps"] if s["step"] == "主协分配")
    assert "尾差 1 分由协谈吸收" in step["formula"]
    assert "140001 + 60000 = 200001" in step["formula"]


def test_tail_formula_absent_when_exact():
    """整除的样例不额外打印尾差说明，避免逐步计算表噪音。"""
    n01 = calculate(next(c for c in CASES if c.case_id == "N01"), VERSIONS)
    step = next(s for s in n01["steps"] if s["step"] == "主协分配")
    assert "尾差" not in step["formula"]


def test_n07_ratio_clawback_odd_cents():
    inp = next(c for c in CASES if c.case_id == "N07")
    res = calculate(inp, VERSIONS)
    assert res["quota_cents"] == 475000
    assert res["clawback_cents"] == 71250
    # 71250 × 7000 ÷ 10000 = 49875 整除，无尾差；用 3333 档位验证尾差归协谈
    inp2 = SettlementInput(case_id="TAIL", contract_sign_date="2026-12-02",
                           contract_amount_cents=100, received_cents=10000,
                           discount_bp=10000, primary_ratio_bp=3333)
    res2 = calculate(inp2, VERSIONS)
    assert res2["primary_cents"] + res2["coop_cents"] == res2["capped_cents"]
    assert res2["primary_cents"] == rule_half_up(res2["capped_cents"] * 3333, 10000)


def test_early_termination_full_clawback():
    inp = SettlementInput(case_id="TERM", contract_sign_date="2026-11-20",
                          contract_amount_cents=30000000, received_cents=15000000,
                          terminate_date="2027-01-15")   # 56 天，<= 90
    res = calculate(inp, VERSIONS)
    assert res["clawback_kind"] == "early_termination"
    assert res["clawback_cents"] == res["capped_cents"]
    assert res["net_cents"] == 0
    inp_late = SettlementInput(case_id="TERM2", contract_sign_date="2026-11-20",
                               contract_amount_cents=30000000, received_cents=15000000,
                               terminate_date="2027-03-01")  # 101 天，> 90，无退款则零扣回
    res_late = calculate(inp_late, VERSIONS)
    assert res_late["clawback_cents"] == 0


def test_deposit_and_pass_through_excluded():
    a = SettlementInput(case_id="A", contract_sign_date="2026-08-10",
                        contract_amount_cents=40000000, received_cents=20000000)
    b = SettlementInput(case_id="B", contract_sign_date="2026-08-10",
                        contract_amount_cents=40000000, received_cents=20000000 + 500000 + 30000,
                        deposit_cents=500000, pass_through_cents=30000)
    assert calculate(a, VERSIONS)["net_cents"] == calculate(b, VERSIONS)["net_cents"]


def test_zero_receipt_gives_zero():
    inp = SettlementInput(case_id="Z", contract_sign_date="2026-08-10",
                          contract_amount_cents=40000000, received_cents=0, deposit_cents=100)
    res = calculate(inp, VERSIONS)
    assert res["base_cents"] == 0 and res["net_cents"] == 0


def test_deterministic_same_input_same_output():
    inp = CASES[1]
    a = calculate(inp, VERSIONS)
    b = calculate(inp, VERSIONS)
    assert json.dumps(a, ensure_ascii=False, sort_keys=True) == json.dumps(b, ensure_ascii=False, sort_keys=True)
