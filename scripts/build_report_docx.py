"""Convert docs/RAPPORT.md into docs/Rapport_CryptoRAG_Agentic.docx (+ PDF through Microsoft Word).

Minimal Markdown support: headings, paragraphs with **bold** / *italic* / `code`, bullet and numbered
lists, tables, images, block quotes and code blocks. Requires python-docx (and pywin32 + Word for the PDF).

    python scripts/build_report_docx.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "RAPPORT.md"
OUT = ROOT / "docs" / "Rapport_CryptoRAG_Agentic.docx"
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def add_inline(par, text: str, size: float | None = None) -> None:
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            run = par.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`"):
            run = par.add_run(part[1:-1])
            run.font.name = "Consolas"
            run.font.color.rgb = RGBColor(0x33, 0x33, 0x99)
        elif part.startswith("[") and "](" in part:
            run = par.add_run(part[1:part.index("](")])
            run.font.color.rgb = RGBColor(0x1F, 0x5F, 0xBF)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            run = par.add_run(part[1:-1])
            run.italic = True
        else:
            run = par.add_run(part)
        if size:
            run.font.size = Pt(size)


def shade(cell, color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tc_pr.append(shd)


def add_table(doc, rows: list[list[str]]) -> None:
    header, body = rows[0], [r for r in rows[2:]]
    table = doc.add_table(rows=1 + len(body), cols=len(header))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    size = 7.5 if len(header) > 6 else 8.5
    # Column widths proportional to content length (square root, so long text columns get more room)
    lengths = [max(len(r[j]) if j < len(r) else 0 for r in [header] + body) for j in range(len(header))]
    weights = [max(3.0, n) ** 0.5 for n in lengths]
    table.autofit = False
    for j, wgt in enumerate(weights):
        width = Cm(16.5 * wgt / sum(weights))
        for row in table.rows:
            row.cells[j].width = width
    for i, row in enumerate([header] + body):
        for j, value in enumerate(row[:len(header)]):
            cell = table.rows[i].cells[j]
            cell.paragraphs[0].text = ""
            add_inline(cell.paragraphs[0], value.strip(), size)
            if i == 0:
                for run in cell.paragraphs[0].runs:
                    run.bold = True
                shade(cell, "DCE6F2")
    doc.add_paragraph()


def build() -> Path:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(1.8)

    lines = SRC.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            lang = line[3:].strip()
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            if lang == "mermaid":          # diagram already given as an image
                i += 1
                continue
            par = doc.add_paragraph()
            run = par.add_run("\n".join(block))
            run.font.name = "Consolas"
            run.font.size = Pt(7.5)
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c for c in lines[i].strip().strip("|").split("|")])
                i += 1
            add_table(doc, rows)
            continue
        elif m := re.match(r"!\[[^\]]*\]\(([^)]+)\)", line.strip()):
            img = (SRC.parent / m.group(1)).resolve()
            if img.exists():
                from PIL import Image
                w, h = Image.open(img).size
                doc.add_picture(str(img), width=Cm(min(16.5, 21.0 * w / h)))   # max ~21 cm high
        elif m := re.match(r"(#+)\s+(.*)", line):
            level = len(m.group(1))
            if level == 1:
                doc.add_heading(m.group(2), 0)
            else:
                doc.add_heading(m.group(2), min(level - 1, 3))
        elif re.match(r"\s*([-*]|\d+\.) ", line):
            numbered = bool(re.match(r"\s*\d+\. ", line))
            text = re.sub(r"^\s*([-*]|\d+\.) ", "", line)
            while i + 1 < len(lines) and re.match(r"\s{2,}\S", lines[i + 1]) and not re.match(
                    r"\s*([-*]|\d+\.) ", lines[i + 1]):
                i += 1
                text += " " + lines[i].strip()
            if numbered:   # keep the number written in the Markdown (Word's auto-numbering continues across lists)
                num = re.match(r"\s*(\d+)\.", line).group(1)
                par = doc.add_paragraph()
                par.paragraph_format.left_indent = Cm(0.9)
                par.paragraph_format.first_line_indent = Cm(-0.6)
                par.add_run(f"{num}.\t")
            else:
                par = doc.add_paragraph(style="List Bullet")
            add_inline(par, text)
        elif line.startswith(">"):
            par = doc.add_paragraph()
            par.paragraph_format.left_indent = Cm(0.8)
            add_inline(par, line.lstrip("> "))
        elif line.strip() in ("---", "") or line.startswith("<!--"):
            pass
        else:
            # Merge consecutive text lines into one paragraph.
            text = [line]
            while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(
                    r"(#|\||```|!\[|>|\s*[-*] |\s*\d+\. |---)", lines[i + 1]):
                i += 1
                text.append(lines[i])
            add_inline(doc.add_paragraph(), " ".join(t.strip() for t in text))
        i += 1
    doc.save(OUT)
    return OUT


def export_pdf(docx: Path) -> Path | None:
    try:
        import win32com.client
    except ImportError:
        return None
    pdf = docx.with_suffix(".pdf")
    word = win32com.client.Dispatch("Word.Application")
    try:
        document = word.Documents.Open(str(docx))
        document.SaveAs(str(pdf), FileFormat=17)
        document.Close()
    finally:
        word.Quit()
    return pdf


if __name__ == "__main__":
    out = build()
    print(f"Saved {out.relative_to(ROOT)}")
    pdf = export_pdf(out)
    if pdf:
        print(f"Saved {pdf.relative_to(ROOT)}")
    sys.exit(0)
