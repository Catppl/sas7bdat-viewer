from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
DOCS_OUTPUT = ROOT / "docs" / "shells" / "efficacy-categorical-analysis-shell.docx"
ASSET_OUTPUT = (
    ROOT
    / "clinical_data_viewer"
    / "assets"
    / "shells"
    / "efficacy_categorical.docx"
)


def _set_cell_shading(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)


def _set_cell_border(cell, *, top: int | None = None, bottom: int | None = None) -> None:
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


def _set_cell_margins(cell, top: int = 55, bottom: int = 55) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = properties.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        properties.append(margins)
    for name, value in (("top", top), ("start", 85), ("bottom", bottom), ("end", 85)):
        node = margins.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def _remove_paragraph_borders(paragraph) -> None:
    properties = paragraph._p.get_or_add_pPr()
    borders = properties.find(qn("w:pBdr"))
    if borders is not None:
        properties.remove(borders)


def _remove_style_borders(style) -> None:
    properties = style._element.get_or_add_pPr()
    borders = properties.find(qn("w:pBdr"))
    if borders is not None:
        properties.remove(borders)


def _write_cell(
    cell,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    align=WD_ALIGN_PARAGRAPH.LEFT,
    size: float = 8.5,
) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    paragraph.alignment = align
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.font.name = "Arial"
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:ascii"), "Arial")
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:hAnsi"), "Arial")
    run.font.size = Pt(size)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    _set_cell_margins(cell)


def _build_document() -> Document:
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    section.top_margin = Inches(0.42)
    section.bottom_margin = Inches(0.42)
    section.left_margin = Inches(0.52)
    section.right_margin = Inches(0.52)

    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(8.5)

    title_style = document.styles["Title"]
    title_style.font.name = "Arial"
    title_style.font.color.rgb = RGBColor(0, 0, 0)
    _remove_style_borders(title_style)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(2)
    _remove_paragraph_borders(title)
    title_run = title.add_run("Efficacy Table Categorical Data Analysis")
    title_run.bold = True
    title_run.font.name = "Arial"
    title_run.font.color.rgb = RGBColor(0, 0, 0)
    title_run.font.size = Pt(14)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(7)
    subtitle_run = subtitle.add_run("Two Treatment Groups")
    subtitle_run.italic = True
    subtitle_run.font.name = "Arial"
    subtitle_run.font.size = Pt(9)

    rows = [
        ("Variable", "", "", "", "variable"),
        ("Time Point / Subgroup", "", "", "", "context"),
        ("Participant status", "", "", "", "section"),
        ("   Number of participants", "xx", "xx", "", "body"),
        ("   Level 1 - n (%)", "xx (xx.x)", "xx (xx.x)", "xx.x", "level"),
        ("      Level 2", "xx (xx.x)", "xx (xx.x)", "", "body"),
        ("      Level 3", "xx (xx.x)", "xx (xx.x)", "", "body"),
        ("      Level n", "xx (xx.x)", "xx (xx.x)", "", "body"),
        ("Unstratified odds", "", "", "", "section"),
        ("   Odds", "xx.x", "xx.x", "xx.x", "body"),
        ("   n", "xx", "xx", "", "body"),
        ("   80% CI", "(xx.x, xx.x)", "(xx.x, xx.x)", "(xx.x, xx.x)", "body"),
        ("   95% CI", "(xx.x, xx.x)", "(xx.x, xx.x)", "(xx.x, xx.x)", "body"),
        ("   p-value", "", "", "x.xxxx", "body"),
        ("Stratified odds", "", "", "", "section"),
        ("   Odds", "xx.x", "xx.x", "xx.x", "body"),
        ("   n", "xx", "xx", "", "body"),
        ("   80% CI", "(xx.x, xx.x)", "(xx.x, xx.x)", "(xx.x, xx.x)", "body"),
        ("   95% CI", "(xx.x, xx.x)", "(xx.x, xx.x)", "(xx.x, xx.x)", "body"),
        ("   p-value", "", "", "x.xxxx", "body"),
        ("   p-value interaction", "", "", "x.xxxx", "body"),
    ]

    table = document.add_table(rows=len(rows) + 1, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = (Inches(3.25), Inches(1.78), Inches(1.78), Inches(2.15))
    headers = (
        "Variable / Time Point / Statistic",
        "Control\n(N=xx)",
        "Treatment\n(N=xx)",
        "Treatment Difference",
    )
    for index, cell in enumerate(table.rows[0].cells):
        cell.width = widths[index]
        _write_cell(
            cell,
            headers[index],
            bold=True,
            align=WD_ALIGN_PARAGRAPH.LEFT if index == 0 else WD_ALIGN_PARAGRAPH.CENTER,
            size=8.5,
        )
        _set_cell_border(cell, top=12, bottom=12)

    for row_index, (label, control, treatment, difference, kind) in enumerate(rows, 1):
        for column, value in enumerate((label, control, treatment, difference)):
            cell = table.rows[row_index].cells[column]
            cell.width = widths[column]
            _write_cell(
                cell,
                value,
                bold=kind in {"variable", "section"},
                italic=kind == "context",
                align=WD_ALIGN_PARAGRAPH.LEFT if column == 0 else WD_ALIGN_PARAGRAPH.CENTER,
            )
            _set_cell_border(cell)
            if kind == "section":
                _set_cell_shading(cell, "DCE6F2")
            elif kind == "level":
                _set_cell_shading(cell, "EEF3F8")
            elif row_index % 2 == 0:
                _set_cell_shading(cell, "F7F9FC")
    for cell in table.rows[-1].cells:
        _set_cell_border(cell, bottom=12)

    footnote = document.add_paragraph()
    footnote.paragraph_format.space_before = Pt(6)
    footnote.paragraph_format.space_after = Pt(0)
    footnote.paragraph_format.line_spacing = 1.0
    text = (
        "N = population count; n = participants with an observed outcome. "
        "Treatment Difference shows Treatment minus Control risk difference for the selected event and "
        "Treatment divided by Control odds ratio for model rows. The selected Pearson chi-square or "
        "two-sided Fisher exact test is applied without automatic switching. Odds and odds ratios are "
        "estimated using a binomial logistic model; stratified analyses include the selected categorical "
        "strata as fixed effects. Model outputs that cannot be estimated are displayed as NE."
    )
    run = footnote.add_run(text)
    run.font.name = "Arial"
    run.font.size = Pt(7.5)

    document.core_properties.title = "Efficacy Categorical Data Analysis Shell"
    document.core_properties.subject = "Two-group categorical efficacy analysis"
    document.core_properties.author = "SASDataViewer"
    return document


def main() -> None:
    document = _build_document()
    for output in (DOCS_OUTPUT, ASSET_OUTPUT):
        output.parent.mkdir(parents=True, exist_ok=True)
        document.save(output)


if __name__ == "__main__":
    main()
