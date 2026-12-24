"""Renders a report as a PDF."""

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos

FONTS = Path(__file__).parent / "fonts"

INK = (18, 20, 23)
MUTED = (110, 108, 100)
ACCENT = (36, 71, 63)

HEADING = re.compile(r"^#{1,6}\s+(.*)$")
BULLET = re.compile(r"^(\s*)[-*•]\s+(.*)$")
BOLD = re.compile(r"\*\*(.+?)\*\*")
# Control characters are not printable and may break the layout.
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


class _ReportPDF(FPDF):
    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("DejaVu", size=8)
        self.set_text_color(*MUTED)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}", align="C")


def render_report(report: dict[str, Any]) -> bytes:
    created = datetime.fromisoformat(report["created_at"])
    title = _clean(report["title"])

    pdf = _ReportPDF(format="A4")
    pdf.add_font("DejaVu", fname=FONTS / "DejaVuSans.ttf")
    pdf.add_font("DejaVu", style="B", fname=FONTS / "DejaVuSans-Bold.ttf")
    pdf.set_margins(20, 20)
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title(title)
    pdf.set_creator("LogicaAI")
    pdf.set_creation_date(created)
    pdf.add_page()

    _text(pdf, title, size=20, bold=True)
    pdf.ln(1)
    _text(
        pdf,
        f"LogicaAI research report, {created.day} {created:%B %Y}. Written by an AI model. Check important facts.",
        size=9,
        color=MUTED,
    )

    for section in report["sections"]:
        pdf.ln(7)
        _text(pdf, _clean(section["question"]), size=13, bold=True, color=ACCENT)
        pdf.ln(2)
        _answer(pdf, _clean(section["answer"]))
        if section["sources"]:
            pdf.ln(3)
            _text(pdf, "Sources", size=10, bold=True)
            for source in section["sources"]:
                label = f"[{source['id']}] {_clean(source['title'])}"
                _text(pdf, label, size=9, color=ACCENT, link=source["url"])
                _text(pdf, _clean(source["url"]), size=8, color=MUTED, link=source["url"])
    return bytes(pdf.output())


def _clean(text: str) -> str:
    return CONTROL.sub("", text.replace("\r\n", "\n").replace("\t", "    ")).strip()


def _text(
    pdf: FPDF,
    text: str,
    size: float,
    bold: bool = False,
    color: tuple[int, int, int] = INK,
    link: str = "",
) -> None:
    pdf.set_font("DejaVu", style="B" if bold else "", size=size)
    pdf.set_text_color(*color)
    pdf.multi_cell(0, size * 0.55, text, align="L", link=link, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _answer(pdf: FPDF, text: str) -> None:
    """Models often use a little Markdown even when asked not to: headings, bullets and bold."""
    left = pdf.l_margin
    for line in text.split("\n"):
        if not line.strip():
            pdf.ln(3)
            continue
        if heading := HEADING.match(line):
            pdf.ln(2)
            _text(pdf, heading[1].replace("**", ""), size=11.5, bold=True)
            continue
        if bullet := BULLET.match(line):
            indent = 4 + min(len(bullet[1]) // 2, 4) * 4
            line = f"• {bullet[2]}"
        else:
            indent = 0
        pdf.set_left_margin(left + indent)
        pdf.set_x(left + indent)
        pdf.set_text_color(*INK)
        for index, part in enumerate(BOLD.split(line)):
            if part:
                pdf.set_font("DejaVu", style="B" if index % 2 else "", size=10)
                pdf.write(5.8, part)
        pdf.ln(5.8)
        pdf.set_left_margin(left)
        pdf.set_x(left)
