"""按 data/mock_pages.json 渲染 6 个流程的 mock 页面截图（不连真实后台，纯静态）。

用途：配置手册的『页面路径 + 截图位』。截图只展示页面骨架与字段清单，
不代表任何真实环境；机器可读的页面契约以 mock_pages.json 为准。
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "data" / "mock_pages.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs" / "checks" / "shots"

CSS = """
body{font-family:'Microsoft YaHei',sans-serif;margin:0;background:#f5f7fa;color:#1f2937}
.bar{background:#0052d9;color:#fff;padding:12px 24px;font-size:15px}
.wrap{padding:20px 24px}
.crumb{font-size:12px;color:#6b7280;margin-bottom:10px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:6px;padding:18px 20px;max-width:820px}
h1{font-size:18px;margin:0 0 6px}
.path{font-family:Consolas,monospace;font-size:12px;color:#0052d9;margin-bottom:14px}
table{border-collapse:collapse;width:100%;font-size:13px;margin-bottom:12px}
th,td{border:1px solid #e5e7eb;padding:6px 8px;text-align:left}th{background:#f3f4f6}
.chip{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;margin-right:6px}
.draft{background:#fff1e6;color:#ad4e00}.pending{background:#e3f2fd;color:#0052d9}
.active{background:#e8f8f2;color:#00534c}.retired{background:#eef0f3;color:#6b7280}
.tag{display:inline-block;border:1px solid #d1d5db;border-radius:4px;padding:2px 6px;font-size:12px;margin:0 6px 6px 0;background:#fafafa}
.slot{border:1px dashed #0052d9;color:#0052d9;font-size:12px;padding:6px 10px;display:inline-block;margin-top:8px}
"""


def page_html(flow: dict, page: dict) -> str:
    chips = "<span class='chip draft'>草稿</span><span class='chip pending'>待审批</span><span class='chip active'>已生效</span><span class='chip retired'>已停用</span>"
    fields = "".join(f"<span class='tag'>{html.escape(f)}</span>" for f in page["fields"])
    actions = "".join(f"<span class='tag'>{html.escape(a)}</span>" for a in page["actions"])
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{html.escape(f)}</td><td>示例值</td></tr>"
        for i, f in enumerate(page["fields"]))
    return f"""<!doctype html><html lang='zh'><head><meta charset='utf-8'><style>{CSS}</style></head><body>
<div class='bar'>{SPEC['system']}</div>
<div class='wrap'>
  <div class='crumb'>管理驾驶舱 / 提成规则表 / {html.escape(flow['name'])}</div>
  <div class='card'>
    <h1>流程 {flow['id']} · {html.escape(flow['name'])} —— {html.escape(page['title'])}</h1>
    <div class='path'>GET {page['path']}</div>
    <div>{chips}</div><br>
    <table><thead><tr><th style='width:44px'>#</th><th>字段 / 列</th><th>验收核对</th></tr></thead><tbody>{rows}</tbody></table>
    <div><b>可操作按钮：</b>{actions}</div>
    <div><b>必填字段：</b>{fields}</div>
    <div class='slot'>截图位 {flow['screenshotSlot']}：{flow['shot']}</div>
  </div>
</div></body></html>"""


def main() -> int:
    pages = {p["id"]: p for p in SPEC["pages"]}
    flow_page = {"F1": "rule-draft", "F2": "rule-edit", "F3": "rule-submit", "F4": "rule-approve", "F5": "rule-list", "F6": "rule-history"}
    OUT.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 900, "height": 760}, device_scale_factor=2)
        for flow in SPEC["flows"]:
            target = pages[flow_page[flow["id"]]]
            hp = OUT / f"flow-{flow['id']}.html"
            hp.write_text(page_html(flow, target), encoding="utf-8")
            page.goto(hp.as_uri())
            png = OUT / Path(flow["shot"]).name
            page.screenshot(path=str(png), full_page=True)
            print(f"{flow['id']} {flow['name']} {target['path']} png={png.relative_to(ROOT).as_posix()} bytes={png.stat().st_size}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
