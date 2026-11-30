"""生成手册 Markdown 与 PDF，并校验二者一致性、PDF 可解析性与关键字段落盘。

步骤：docsrc.build_markdown() -> docs/commission-rules-handbook.md -> tools/md2pdf.build -> pypdf 读回页数
      -> 逐节比对 md 与 pdf 抽取文本的章节标题；打印字节数与页数。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import md2pdf  # noqa: E402
from commission.calculator import fmt_cents  # noqa: E402
from docsrc import RESULTS, build_markdown  # noqa: E402

DOCS = ROOT / "docs"
MD = DOCS / "commission-rules-handbook.md"
PDF = DOCS / "commission-rules-handbook.pdf"


def main() -> int:
    md = build_markdown()
    MD.parent.mkdir(parents=True, exist_ok=True)
    MD.write_text(md, encoding="utf-8")
    md_bytes = MD.stat().st_size
    md_sha = hashlib.sha256(MD.read_bytes()).hexdigest()[:16]
    print(f"MD  {MD.relative_to(ROOT).as_posix()} bytes={md_bytes} sha256_16={md_sha} chars={len(md)}")

    md2pdf.build(MD, PDF)
    pdf_bytes = PDF.stat().st_size
    print(f"PDF {PDF.relative_to(ROOT).as_posix()} bytes={pdf_bytes}")

    from pypdf import PdfReader
    reader = PdfReader(str(PDF))
    pages = len(reader.pages)
    text = "".join((p.extract_text() or "") for p in reader.pages)
    print(f"PDF pages={pages} text_chars={len(text)}")

    heads = [ln for ln in md.splitlines() if ln.startswith("## ")]
    missing = [h[3:] for h in heads if h[3:].strip().replace(" ", "") not in text.replace(" ", "")]
    print(f"章节数={len(heads)} PDF 缺失章节={missing if missing else '无'}")

    checks = []
    for cid, res in list(RESULTS.items())[:6]:
        token = str(res["net_cents"])
        checks.append((cid, token, token in text))
    print("样例应发金额在 PDF 中出现：" + ", ".join(f"{c}={ok}" for c, _, ok in checks))
    ok = not missing and all(x[2] for x in checks) and pages > 0
    print(f"RESULT={'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
