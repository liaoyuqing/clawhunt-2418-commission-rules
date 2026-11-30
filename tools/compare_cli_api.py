"""AC2 核心比对：CLI --json 结果与接口预览结果逐字段比较，打印每个样例的字段比对行。

读取 docs/checks/samples.json（CLI）与 docs/checks/api/<CASE>.json（接口），
对关键字段逐个输出『CLI=… API=… OK/DIFF』；有任何 DIFF 则退出码 1。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "docs" / "checks"
FIELDS = ["version_no", "base_cents", "tier_fee_cents", "factor_bp", "quota_cents",
          "cap_hit", "capped_cents", "primary_cents", "coop_cents", "clawback_cents",
          "net_cents", "net_primary_cents", "net_coop_cents"]


def main() -> int:
    cli = {r["case_id"]: r for r in json.loads((CHECKS / "samples.json").read_text(encoding="utf-8"))}
    diffs = 0
    for cid in sorted(cli):
        api = json.loads((CHECKS / "api" / f"{cid}.json").read_text(encoding="utf-8"))
        same_case = cli[cid] == api
        print(f"[{cid}] 全量 JSON 相等={same_case}")
        if not same_case:
            diffs += 1
        for f in FIELDS:
            a, b = cli[cid].get(f), api.get(f)
            flag = "OK" if a == b else "DIFF"
            if a != b:
                diffs += 1
            print(f"  {f:<20} CLI={a!s:<12} API={b!s:<12} {flag}")
        print(f"  逐步计算行数 CLI={len(cli[cid]['steps'])} API={len(api['steps'])} "
              f"{'' if len(cli[cid]['steps']) == len(api['steps']) else 'DIFF'}")
    total = len(cli)
    print(f"cases={total} field_diffs={diffs}")
    print(f"RESULT={'PASS' if diffs == 0 else 'FAIL'}")
    return 0 if diffs == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
