"""把手册 PDF 的前几页渲染成 PNG（pypdfium2 可用时），用于肉眼核对 PDF 中文排版。

若未安装 pypdfium2 则跳过并打印 SKIP（不影响 PDF 可解析性验证，后者由 build_docs.py 用 pypdf 完成）。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "docs" / "commission-rules-handbook.pdf"
OUT = ROOT / "docs" / "checks" / "shots"


def main() -> int:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        print("SKIP pypdfium2 未安装，PDF 页渲染跳过")
        return 0
    doc = pdfium.PdfDocument(str(PDF))
    OUT.mkdir(parents=True, exist_ok=True)
    n = min(3, len(doc))
    for i in range(n):
        page = doc[i]
        img = page.render(scale=2.0).to_pil()
        p = OUT / f"handbook-page{i + 1}.png"
        img.save(p)
        print(f"page{i + 1} -> {p.relative_to(ROOT).as_posix()} bytes={p.stat().st_size}")
    print(f"pdf_pages={len(doc)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
