"""Render one of the guides to a Word file people can print or annotate.

A straight markdown dump would arrive as a wall of asterisks and pipes, which
is worse than the markdown. This handles the constructs the guides actually
use: headings, tables, lists, block quotes, fenced code, bold, inline code and
links.

Internal anchor links (#a-the-site-wont-load) become plain bold text — Word
has no equivalent and the documents read linearly anyway. Real URLs become
clickable hyperlinks.
"""
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

INK = RGBColor(0x1F, 0x23, 0x28)
MUTED = RGBColor(0x5A, 0x63, 0x6E)
ACCENT = RGBColor(0x1A, 0x4F, 0xA0)
CODE_BG = "F2F4F7"

INLINE = re.compile(
    r"(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|<https?://[^>]+>)")
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def _shade(el, hex_fill):
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:fill"), hex_fill)
    el.append(sh)


def _hyperlink(par, text, url):
    part = par.part
    r_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    colour = OxmlElement("w:color")
    colour.set(qn("w:val"), "1A4FA0")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    props.append(colour)
    props.append(underline)
    run.append(props)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    link.append(run)
    par._p.append(link)


def add_rich(par, text, *, bold=False, italic=False, size=None, colour=None):
    """Write `text` into `par`, honouring **bold**, `code`, and [links](url)."""
    for piece in INLINE.split(text):
        if not piece:
            continue
        if piece.startswith("<http") and piece.endswith(">"):
            _hyperlink(par, piece[1:-1], piece[1:-1])
            continue
        m = LINK.fullmatch(piece)
        if m:
            label, url = m.group(1), m.group(2)
            if url.startswith(("http://", "https://")):
                _hyperlink(par, label, url)
            else:                       # an internal anchor: Word has no match
                r = par.add_run(label)
                r.bold = True
            continue
        run = par.add_run()
        if piece.startswith("**") and piece.endswith("**"):
            run.text = piece[2:-2]
            run.bold = True
        elif piece.startswith("`") and piece.endswith("`"):
            run.text = piece[1:-1]
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
            _shade(run._r.get_or_add_rPr(), CODE_BG)
        else:
            run.text = piece
        if bold:
            run.bold = True
        if italic:
            run.italic = True
        if size:
            run.font.size = Pt(size)
        if colour is not None:
            run.font.color.rgb = colour
    return par


def strip_md(text):
    text = LINK.sub(r"\1", text)
    return text.replace("**", "").replace("`", "")


def build(md_path, out_path, title, subtitle):
    doc = Document()

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = INK
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.08

    for section in doc.sections:
        section.left_margin = section.right_margin = Inches(0.9)
        section.top_margin = section.bottom_margin = Inches(0.8)

    h = doc.add_paragraph()
    h.paragraph_format.space_after = Pt(2)
    add_rich(h, title, bold=True, size=24)
    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(16)
    add_rich(sub, subtitle, italic=True, size=11, colour=MUTED)

    lines = open(md_path, encoding="utf-8").read().split("\n")
    i = 0
    # the H1 is the title we already printed
    while i < len(lines) and not lines[i].startswith("# "):
        i += 1
    i += 1

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped in ("---", "***", "___"):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(10)
            border = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "6")
            bottom.set(qn("w:color"), "D5DAE1")
            border.append(bottom)
            p._p.get_or_add_pPr().append(border)
            i += 1
            continue

        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            text = stripped[level:].strip()
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14 if level <= 2 else 10)
            p.paragraph_format.space_after = Pt(4)
            add_rich(p, text, bold=True,
                     size={2: 15, 3: 12.5}.get(level, 11.5),
                     colour=ACCENT if level == 2 else INK)
            i += 1
            continue

        if stripped.startswith("```"):
            i += 1
            body = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.2)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(8)
            run = p.add_run("\n".join(body))
            run.font.name = "Consolas"
            run.font.size = Pt(9)
            _shade(p._p.get_or_add_pPr(), CODE_BG)
            continue

        if stripped.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(set(c) <= set("-: ") and c for c in cells):
                    rows.append(cells)
                i += 1
            if rows:
                width = max(len(r) for r in rows)
                table = doc.add_table(rows=0, cols=width)
                table.style = "Table Grid"
                table.alignment = WD_TABLE_ALIGNMENT.LEFT
                for n, row in enumerate(rows):
                    cells = table.add_row().cells
                    for c, text in enumerate(row[:width]):
                        cells[c].text = ""
                        par = cells[c].paragraphs[0]
                        par.paragraph_format.space_after = Pt(2)
                        add_rich(par, text, bold=(n == 0), size=9.5)
                        if n == 0:
                            _shade(cells[c]._tc.get_or_add_tcPr(), "EEF2F7")
                doc.add_paragraph().paragraph_format.space_after = Pt(2)
            continue

        if stripped.startswith(">"):
            body = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                body.append(lines[i].strip().lstrip(">").strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.25)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(8)
            border = OxmlElement("w:pBdr")
            left = OxmlElement("w:left")
            left.set(qn("w:val"), "single")
            left.set(qn("w:sz"), "18")
            left.set(qn("w:color"), "1A4FA0")
            left.set(qn("w:space"), "8")
            border.append(left)
            p._p.get_or_add_pPr().append(border)
            add_rich(p, " ".join(body), italic=True, colour=MUTED)
            continue

        bullet = re.match(r"^[-*]\s+(.*)", stripped)
        number = re.match(r"^(\d+)\.\s+(.*)", stripped)
        if bullet or number:
            style = "List Number" if number else "List Bullet"
            text = number.group(2) if number else bullet.group(1)
            i += 1
            while i < len(lines):
                nxt = lines[i].strip()
                if (not nxt or nxt.startswith(("#", "|", ">", "```", "- ", "* "))
                        or nxt in ("---", "***", "___")
                        or re.match(r"^\d+\.\s", nxt)):
                    break
                text += " " + nxt
                i += 1
            p = doc.add_paragraph(style=style)
            p.paragraph_format.space_after = Pt(3)
            add_rich(p, text)
            continue

        # Markdown wraps prose across source lines; a paragraph is the whole
        # run of them, or the Word file arrives as one line per line.
        body = []
        while i < len(lines):
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith(("#", "|", ">", "```", "- ", "* "))
                    or nxt in ("---", "***", "___")
                    or re.match(r"^\d+\.\s", nxt)):
                break
            body.append(nxt)
            i += 1
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        add_rich(p, " ".join(body))

    doc.save(out_path)
    return out_path


if __name__ == "__main__":
    print(build(*sys.argv[1:5]))
