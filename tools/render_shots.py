"""把 6 个样例的逐步计算渲染成 HTML 并截图（docs/checks/shots/*.png）。

HTML 每行格式：样例编号 | 步骤 | 公式（分） —— 与 cli.py --steps 输出逐行同源（都由 calculate() 产生），
截图只做展示，AC2 的机器可读证据是 docs/checks/samples.json 与 samples-steps.log。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from commission.calculator import SettlementInput, calculate  # noqa: E402
from commission.store import load_versions  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "checks" / "shots"
TITLES = {
    "N01": "新签单档",
    "N02": "跨档",
    "N03": "折扣降系数",
    "N04": "触发封顶",
    "N05": "主协分配",
    "N06": "部分退款扣回",
}


def render_html(inp: SettlementInput, res: dict) -> str:
    rows = "".join(
        f"<tr><td>{s['step']}</td><td>{s['formula']}</td><td class='c'>{s.get('cents', '')}</td></tr>"
        for s in res["steps"]
    )
    return f"""<!doctype html><html lang='zh'><head><meta charset='utf-8'>
<style>
body{{font-family:'Microsoft YaHei',sans-serif;margin:24px;color:#1f2937;background:#fff}}
h1{{font-size:20px;margin:0 0 4px}}h2{{font-size:14px;font-weight:normal;color:#4b5563;margin:0 0 16px}}
table{{border-collapse:collapse;width:760px;font-size:13px}}
th,td{{border:1px solid #d1d5db;padding:6px 8px;text-align:left}}
th{{background:#f3f4f6}}.c{{text-align:right;font-variant-numeric:tabular-nums}}
.sum{{margin-top:14px;font-size:15px;font-weight:bold;color:#065f46}}
</style></head><body>
<h1>提成试算：{inp.case_id} {TITLES.get(inp.case_id, '')}</h1>
<h2>规则版本 v{res['version_no']}（{res['effective_from']} 生效） · 金额单位：分（100 分 = 1 元）</h2>
<table><thead><tr><th style='width:120px'>步骤</th><th>公式</th><th style='width:110px'>结果（分）</th></tr></thead>
<tbody>{rows}</tbody></table>
<p class='sum'>应发 {res['net_cents']} 分 = {res['net_yuan']}（主谈 {res['net_primary_cents']} 分 + 协谈 {res['net_coop_cents']} 分）</p>
</body></html>"""


def main() -> int:
    versions = load_versions(str(ROOT / "data" / "rule_versions.json"))
    cases = [SettlementInput(**c) for c in json.loads((ROOT / "data" / "samples.json").read_text(encoding="utf-8"))]
    OUT.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 820, "height": 700}, device_scale_factor=2)
        for inp in cases:
            res = calculate(inp, versions)
            html = render_html(inp, res)
            html_path = OUT / f"{inp.case_id}.html"
            html_path.write_text(html, encoding="utf-8")
            page.goto(html_path.as_uri())
            png = OUT / f"{inp.case_id}.png"
            page.screenshot(path=str(png), full_page=True)
            print(f"{inp.case_id} net_cents={res['net_cents']} png={png.relative_to(ROOT).as_posix()} bytes={png.stat().st_size}")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
