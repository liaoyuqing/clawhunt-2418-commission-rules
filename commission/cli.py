"""命令行试算器：python -m commission.cli calc --case CASE_ID，输出每个样例的逐行计算表。

用法：
  python -m commission.cli versions                 列出规则版本
  python -m commission.cli calc --case N02          只算一个样例
  python -m commission.cli calc --all --json        全部样例，输出 JSON（AC2 比对用）
  python -m commission.cli calc --all --steps       全部样例，输出逐步计算表（文档/日志用）
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys

from .calculator import SettlementInput, calculate
from .store import load_versions

DEFAULT_VERSIONS = "data/rule_versions.json"
DEFAULT_CASES = "data/samples.json"


def _load_cases(path: str) -> list[SettlementInput]:
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return [SettlementInput(**c) for c in raw]


def _print_steps(inp: SettlementInput, result: dict) -> None:
    print(f"## {inp.case_id}  版本 v{result['version_no']}（{result['effective_from']} 生效）")
    print(f"   输入：签约日 {inp.contract_sign_date} / 合同金额 {inp.contract_amount_cents} 分 / 回款 {inp.received_cents} 分")
    for step in result["steps"]:
        name = step["step"]
        if name.startswith("阶梯第"):
            print(f"   {name}：{step['formula']}")
        elif "formula" in step:
            print(f"   {name}：{step['formula']}")
        else:
            print(f"   {name}：{step}")
    print(f"   合计：应发 {result['net_cents']} 分（{result['net_yuan']}）")
    print()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="commission")
    ap.add_argument("--versions", default=DEFAULT_VERSIONS)
    ap.add_argument("--cases", default=DEFAULT_CASES)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("versions")
    pc = sub.add_parser("calc")
    pc.add_argument("--case", default=None)
    pc.add_argument("--all", action="store_true")
    pc.add_argument("--json", action="store_true")
    pc.add_argument("--steps", action="store_true")
    ns = ap.parse_args(argv)

    versions = load_versions(ns.versions)
    if ns.cmd == "versions":
        for v in versions:
            print(f"v{v.version_no}  生效 {v.effective_from}  状态 {v.status}  "
                  f"阶梯 {len(v.rows)} 档  封顶 {v.cap_per_contract_cents} 分  主谈 {v.primary_share_bp}bp")
        return 0

    cases = _load_cases(ns.cases)
    if ns.case:
        cases = [c for c in cases if c.case_id == ns.case]
        if not cases:
            print(f"未找到样例 {ns.case}", file=sys.stderr)
            return 2
    elif not ns.all:
        print("必须指定 --case 或 --all", file=sys.stderr)
        return 2
    results = [calculate(c, versions) for c in cases]
    if ns.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    for inp, res in zip(cases, results):
        if ns.steps:
            _print_steps(inp, res)
        else:
            print(json.dumps(dataclasses.asdict(inp), ensure_ascii=False), "->", res["net_cents"], "分")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
