"""生成 docs/checks/ac-states.log：固定五列（AC编号｜状态项｜期望值｜实测值｜证据文件）。

实测值全部现算：截图字节数与 PNG 尺寸从文件读取，样例应发金额从试算器计算，
手册字数/问题条数从 Markdown 现读，PDF 页数用 pypdf 读回。
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from commission.calculator import SettlementInput, calculate  # noqa: E402
from commission.store import load_versions  # noqa: E402

import json  # noqa: E402

CHECKS = ROOT / "docs" / "checks"
SHOTS = CHECKS / "shots"
MD = ROOT / "docs" / "commission-rules-handbook.md"
PDF = ROOT / "docs" / "commission-rules-handbook.pdf"


def png_size(p: Path) -> tuple[int, int]:
    with p.open("rb") as fh:
        head = fh.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{p} 不是 PNG"
    width, height = struct.unpack(">II", head[16:24])
    return width, height


def main() -> int:
    versions = load_versions(str(ROOT / "data" / "rule_versions.json"))
    cases = [SettlementInput(**c) for c in json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))]
    results = {c.case_id: calculate(c, versions) for c in cases}
    md = MD.read_text(encoding="utf-8")
    from pypdf import PdfReader
    pages = len(PdfReader(str(PDF)).pages)

    rows = []
    rows.append(("AC1", "手册章节数（一级二级标题）", "5", str(len(re.findall(r"^## ", md, re.M))), "docs/commission-rules-handbook.md"))
    rows.append(("AC1", "口径小节 1.1-1.9 齐全", "9", str(len(re.findall(r"^### 1\.\d ", md, re.M))), "docs/commission-rules-handbook.md"))
    rows.append(("AC1", "计算样例数", "6", str(len(re.findall(r"^#### N0\d ", md, re.M))), "docs/commission-rules-handbook.md"))
    rows.append(("AC1", "样例逐步计算行数（>6 步的表格行）", ">=48", str(len(re.findall(r"^\| (选版本|计提基数|阶梯第\d行|阶梯提成合计|折扣系数|单合同封顶|主协分配|扣回|应发) ", md, re.M))), "docs/commission-rules-handbook.md"))
    rows.append(("AC1", "PDF 页数（pypdf 读回）", ">=6", str(pages), "docs/commission-rules-handbook.pdf"))
    rows.append(("AC1", "PDF 字节数", ">0", str(PDF.stat().st_size), "docs/commission-rules-handbook.pdf"))
    for cid in [c for c in results if c.startswith("N") and c != "N07"][:6]:
        p = SHOTS / f"{cid}.png"
        wpx, hpx = png_size(p)
        rows.append(("AC1", f"样例 {cid} 试算截图", "PNG 可解析", f"{wpx}x{hpx} {p.stat().st_size} B", f"docs/checks/shots/{cid}.png"))
        rows.append(("AC2", f"{cid} 应发（手册 vs 试算器）", str(results[cid]["net_cents"]),
                     "一致" if str(results[cid]["net_cents"]) in md else "不一致",
                     f"docs/checks/shots/{cid}.png; docs/checks/samples.json"))
    # N05 主协分配尾差证据：主谈四舍五入后比截断多出的分由协谈吸收，A+B=T
    n05 = results["N05"]
    n05_floor = n05["capped_cents"] * 7000 // 10000
    n05_tail = n05["primary_cents"] - n05_floor
    rows.append(("AC1", "N05 主协分配产生非零尾差（主谈 ≠ floor(额度×比例/10000)）", "尾差 >=1 分且 A+B=T",
                 (f"主谈 {n05['primary_cents']} 分 - 截断 {n05_floor} 分 = 尾差 {n05_tail} 分；"
                  f"协谈 {n05['coop_cents']} 分；{n05['primary_cents']}+{n05['coop_cents']}={n05['capped_cents']} 分"),
                 "docs/checks/samples-steps.log; docs/checks/samples.json"))
    # 这两项的实测值必须从证据文件现算，不能写死成「见日志」
    cmp_log = (CHECKS / "compare-cli-vs-api.log").read_text(encoding="utf-8")
    m = re.search(r"cases=(\d+) field_diffs=(\d+)", cmp_log)
    cmp_val = (m.group(1) + " 个样例，差异 " + m.group(2) + " 处") if m else "compare 日志缺少汇总行"
    pytest_log = (CHECKS / "pytest.log").read_text(encoding="utf-8", errors="replace")
    m2 = re.search(r"(\d+) passed", pytest_log)
    pytest_val = (m2.group(1) + " 个用例通过") if m2 else "pytest 日志缺少汇总行"
    rows.append(("AC2", "接口与 CLI 逐样例 JSON 相等", "7 个样例，差异 0 处", cmp_val, "docs/checks/compare-cli-vs-api.log"))
    rows.append(("AC2", "pytest 通过用例数", ">=30 个用例通过", pytest_val, "docs/checks/pytest.log"))

    out = ["AC编号｜状态项｜期望值｜实测值｜证据文件"]
    out += ["｜".join(r) for r in rows]
    (CHECKS / "ac-states.log").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))
    print(f"rows={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())