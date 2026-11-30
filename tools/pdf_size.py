"""打印 PDF 与全部截图的字节数（供正文引用），并校验 PDF 可解析。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    pdf = ROOT / "docs" / "commission-rules-handbook.pdf"
    from pypdf import PdfReader
    r = PdfReader(str(pdf))
    print(f"docs/commission-rules-handbook.pdf bytes={pdf.stat().st_size} pages={len(r.pages)} title={r.metadata.title}")
    md = ROOT / "docs" / "commission-rules-handbook.md"
    print(f"docs/commission-rules-handbook.md bytes={md.stat().st_size} chars={len(md.read_text(encoding='utf-8'))}")
    for p in sorted((ROOT / "docs" / "checks" / "shots").glob("*.png")):
        print(f"{p.relative_to(ROOT).as_posix()} bytes={p.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
