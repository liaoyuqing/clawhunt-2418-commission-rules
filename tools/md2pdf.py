"""把手册 Markdown（由 docsrc.py 生成）渲染成 PDF。

只支持本手册用到的子集：标题 # ~ ####、段落、表格、有序/无序列表、引用（>）、粗体 **x**、代码 `x`。
表格按字数估算列宽，单元格可自动换行；不做分页断表优化，保证内容完整可读即可。
"""
from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

FONT_PATHS = {"HanSans": r"C:\Windows\Fonts\simhei.ttf", "HanSerif": r"C:\Windows\Fonts\simsun.ttc"}


def register_fonts() -> str:
    for name, path in FONT_PATHS.items():
        if Path(path).exists() and name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0) if path.endswith('.ttc') else TTFont(name, path))
    return "HanSans" if "HanSans" in pdfmetrics.getRegisteredFontNames() else "Helvetica"


def inline(text: str, font: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.+?)`", r"<font name='%s'>\1</font>" % font, text)
    return text


def build(md_path: Path, pdf_path: Path) -> dict:
    font = register_fonts()
    styles = {
        "h1": ParagraphStyle("h1", fontName=font, fontSize=17, leading=24, spaceAfter=8, spaceBefore=10, textColor=colors.HexColor("#1f2937")),
        "h2": ParagraphStyle("h2", fontName=font, fontSize=13.5, leading=20, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#0052d9")),
        "h3": ParagraphStyle("h3", fontName=font, fontSize=11.5, leading=17, spaceBefore=9, spaceAfter=4, textColor=colors.HexColor("#1f2937")),
        "h4": ParagraphStyle("h4", fontName=font, fontSize=10.5, leading=16, spaceBefore=8, spaceAfter=3),
        "body": ParagraphStyle("body", fontName=font, fontSize=9, leading=14.5, spaceAfter=4),
        "cell": ParagraphStyle("cell", fontName=font, fontSize=8, leading=11.5),
        "quote": ParagraphStyle("quote", fontName=font, fontSize=8.5, leading=13.5, leftIndent=8, textColor=colors.HexColor("#4b5563"), spaceAfter=4),
        "li": ParagraphStyle("li", fontName=font, fontSize=9, leading=14.5, leftIndent=10, spaceAfter=2),
    }
    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm,
                            title="提成规则表配置手册与计算口径说明", author="delivery")
    flow = []
    lines = md_path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            text = line[level:].strip()
            flow.append(Paragraph(inline(text, font), styles[f"h{min(level, 4)}"]))
            i += 1
            continue
        if line.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(lines[i].lstrip(">").strip())
                i += 1
            flow.append(Paragraph(inline(" ".join(buf), font), styles["quote"]))
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            ncol = max(len(r) for r in rows)
            data = [[Paragraph(inline(c, font), styles["cell"]) for c in r] for r in rows]
            avail = A4[0] - 32 * mm
            weights = []
            for c in range(ncol):
                wsum = sum(len(r[c]) if c < len(r) else 0 for r in rows)
                weights.append(max(wsum, 6))
            total = sum(weights)
            widths = [avail * w_ / total for w_ in weights]
            t = Table(data, colWidths=widths, repeatRows=1)
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            flow.append(t)
            flow.append(Spacer(1, 5))
            continue
        m = re.match(r"^(\d+)\. (.+)$", line)
        if m:
            flow.append(Paragraph(f"{m.group(1)}. {inline(m.group(2), font)}", styles["li"]))
            i += 1
            continue
        flow.append(Paragraph(inline(line.strip(), font), styles["body"]))
        i += 1
    doc.build(flow)
    return {"pages_hint": len(flow)}
