from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "shells" / "efficacy-continuous-shell.docx"


def set_cell_shading(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)


def set_cell_border(cell, *, top=None, bottom=None) -> None:
    properties = cell._tc.get_or_add_tcPr()
    borders = properties.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        properties.append(borders)
    for edge, value in (("top", top), ("bottom", bottom)):
        element = borders.find(qn(f"w:{edge}"))
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        if value is None:
            element.set(qn("w:val"), "nil")
        else:
            element.set(qn("w:val"), "single")
            element.set(qn("w:sz"), str(value))
            element.set(qn("w:color"), "000000")


def set_cell_margins(cell, top=65, start=80, bottom=65, end=80) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = properties.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        properties.append(margins)
    for name, value in (
        ("top", top),
        ("start", start),
        ("bottom", bottom),
        ("end", end),
    ):
        node = margins.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def write_cell(
    cell, text: str, *, bold=False, italic=False, align=None, size=9
) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    paragraph.alignment = align or WD_ALIGN_PARAGRAPH.LEFT
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.name = "Arial"
    run.font.size = Pt(size)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    set_cell_margins(cell)


def main() -> None:
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    section.top_margin = Inches(0.45)
    section.bottom_margin = Inches(0.45)
    section.left_margin = Inches(0.55)
    section.right_margin = Inches(0.55)

    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(2)
    run = title.add_run("Efficacy Table - Continuous Data")
    run.bold = True
    run.font.name = "Arial"
    run.font.size = Pt(14)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(8)
    run = subtitle.add_run("Two Independent Groups - Unadjusted Analysis")
    run.italic = True
    run.font.name = "Arial"
    run.font.size = Pt(9)

    rows = [
        ("Variable", "", "", "", "header"),
        ("Time Point / Subgroup", "", "", "", "context"),
        ("Summary statistics (unit)", "", "", "", "section"),
        ("   n", "xx", "xx", "", "body"),
        ("   Mean", "xx.x", "xx.x", "", "body"),
        ("   SD", "xx.x", "xx.x", "", "body"),
        ("   SE", "xx.x", "xx.x", "", "body"),
        ("   80% CI (Mean)", "xx.x, xx.x", "xx.x, xx.x", "", "body"),
        ("   95% CI (Mean)", "xx.x, xx.x", "xx.x, xx.x", "", "body"),
        ("   Median", "xx.x", "xx.x", "", "body"),
        ("   Q1, Q3", "xx.x, xx.x", "xx.x, xx.x", "", "body"),
        ("   Min, Max", "xx.x, xx.x", "xx.x, xx.x", "", "body"),
        ("Unadjusted analysis", "", "", "", "section"),
        ("   n", "xx", "xx", "", "body"),
        ("   Estimate", "xx.x", "xx.x", "xx.x", "body"),
        ("   SE", "xx.x", "xx.x", "xx.x", "body"),
        ("   80% CI", "xx.x, xx.x", "xx.x, xx.x", "xx.x, xx.x", "body"),
        ("   95% CI", "xx.x, xx.x", "xx.x, xx.x", "xx.x, xx.x", "body"),
        ("   p-value", "", "", "x.xxx", "body"),
    ]
    table = document.add_table(rows=len(rows) + 1, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = (Inches(3.2), Inches(1.7), Inches(1.7), Inches(2.1))
    headers = (
        "Variable / Time Point / Statistic",
        "Control\n(N=xx)",
        "Treatment\n(N=xx)",
        "Treatment Difference",
    )
    for index, cell in enumerate(table.rows[0].cells):
        cell.width = widths[index]
        write_cell(
            cell,
            headers[index],
            bold=True,
            align=(
                WD_ALIGN_PARAGRAPH.LEFT if index == 0 else WD_ALIGN_PARAGRAPH.CENTER
            ),
        )
        set_cell_border(cell, top=12, bottom=12)

    for row_index, (label, control, treatment, difference, kind) in enumerate(
        rows, start=1
    ):
        values = (label, control, treatment, difference)
        for column, cell in enumerate(table.rows[row_index].cells):
            cell.width = widths[column]
            write_cell(
                cell,
                values[column],
                bold=kind in {"header", "section"},
                italic=kind == "context",
                align=(
                    WD_ALIGN_PARAGRAPH.LEFT
                    if column == 0
                    else WD_ALIGN_PARAGRAPH.CENTER
                ),
            )
            set_cell_border(cell)
            if kind == "section":
                set_cell_shading(cell, "E8EEF7")
            elif row_index % 2 == 0:
                set_cell_shading(cell, "F7F9FC")
    for cell in table.rows[-1].cells:
        set_cell_border(cell, bottom=12)

    footnote = document.add_paragraph()
    footnote.paragraph_format.space_before = Pt(7)
    footnote.paragraph_format.space_after = Pt(0)
    footnote.paragraph_format.line_spacing = 1.0
    run = footnote.add_run(
        "N = population count; n = participants with a nonmissing outcome. "
        "Treatment Difference = Treatment - Control. The selected Welch or pooled "
        "two-sample t-test is not changed automatically by diagnostic results."
    )
    run.font.name = "Arial"
    run.font.size = Pt(8)

    document.core_properties.title = "Efficacy Continuous Table Shell"
    document.core_properties.subject = "Two-group unadjusted continuous analysis"
    document.core_properties.author = "SASDataViewer"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUTPUT)


if __name__ == "__main__":
    main()
