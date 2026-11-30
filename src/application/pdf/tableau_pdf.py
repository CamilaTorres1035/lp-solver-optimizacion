"""
Tableau en el PDF (decisión 17): A4 apaisado, fuente fija de 7 pt (nunca menor), columnas partidas en bloques que caben junto a Ec # y VB, que se repiten en cada bloque con el rótulo "bloque k de N".

Usa la misma `TableauView` que la pantalla (application/step_navigation), así el resaltado es idéntico: columna pivote roja, fila pivote azul, elemento pivote amarillo y razón mínima con borde. Los colores son los de tableau_view.py ya mezclados con blanco (el PDF no usa transparencias). Se dibuja con celdas de fpdf2 (más rápido que pdf.table()).
"""
from typing import Callable, List, Sequence

from application.step_navigation import (
    MIN_RATIO,
    PIVOT_COLUMN,
    PIVOT_ELEMENT,
    PIVOT_ROW,
    TableauView,
)

FONT_SIZE = 7.0          # nunca menor (decisión 17)
PADDING = 3.0
ROW_HEIGHT = 11.0
FIXED_COLUMNS = (0, 1)   # Ec #, VB

HEADER_FILL = (252, 238, 245)
COLUMN_FILL = (245, 190, 190)    # rgba(220, 38, 38, 0.30) sobre blanco
ROW_FILL = (220, 230, 252)       # rgba(37, 99, 235, 0.16) sobre blanco
ELEMENT_FILL = (253, 224, 71)
MIN_RATIO_BORDER = (29, 78, 216)
GRID = (243, 209, 228)
ACCENT = (184, 50, 128)


def split_columns(widths: Sequence[float], usable: float,
                  fixed: Sequence[int] = FIXED_COLUMNS) -> List[List[int]]:
    """
    Reparte las columnas móviles en bloques que caben en `usable` junto a las fijas. Cada bloque es una lista de índices (sin las fijas). Una columna que sola no cabe va en su propio bloque.
    """
    fixed_width = sum(widths[i] for i in fixed)
    available = usable - fixed_width
    blocks: List[List[int]] = [[]]
    used = 0.0
    for j, w in enumerate(widths):
        if j in fixed:
            continue
        if blocks[-1] and used + w > available:
            blocks.append([])
            used = 0.0
        blocks[-1].append(j)
        used += w
    return blocks


def first_block_height(view: TableauView) -> float:
    """Alto aproximado del primer bloque (para no dejar el título de la iteración solo al pie)."""
    return (len(view.rows) + 2) * ROW_HEIGHT + 4


def column_widths(view: TableauView, measure: Callable[[str, bool], float]) -> List[float]:
    """Ancho de cada columna: el texto más ancho (encabezado en negrita) + relleno."""
    widths = []
    for j, head in enumerate(view.header):
        texts = [(head.text, True)] + [(row[j].text, j in FIXED_COLUMNS) for row in view.rows]
        widths.append(max(measure(t, b) for t, b in texts) + 2 * PADDING)
    return widths


def _fill(roles, header: bool):
    if PIVOT_ELEMENT in roles:
        return ELEMENT_FILL
    if PIVOT_ROW in roles:
        return ROW_FILL
    if PIVOT_COLUMN in roles:
        return COLUMN_FILL
    return HEADER_FILL if header else (255, 255, 255)


def draw_tableau(pdf, view: TableauView, font: str, sanitize=lambda s: s) -> int:
    """Dibuja el tableau en bloques; devuelve cuántos bloques usó."""
    def measure(text: str, bold: bool) -> float:
        pdf.set_font(font, "B" if bold else "", FONT_SIZE)
        return pdf.get_string_width(sanitize(text))

    widths = column_widths(view, measure)
    usable = pdf.w - pdf.l_margin - pdf.r_margin
    blocks = split_columns(widths, usable)
    total = len(blocks)
    for k, block in enumerate(blocks, start=1):
        columns = list(FIXED_COLUMNS) + block
        needed = (len(view.rows) + 1) * ROW_HEIGHT + (ROW_HEIGHT if total > 1 else 0) + 4
        if pdf.get_y() + needed > pdf.page_break_trigger:
            pdf.add_page()
        if total > 1:
            pdf.set_font(font, "", FONT_SIZE)
            pdf.set_text_color(110, 110, 110)
            pdf.cell(0, ROW_HEIGHT, sanitize(f"bloque {k} de {total}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0, 0, 0)
        _draw_row(pdf, view.header, columns, widths, font, sanitize, header=True)
        separator_y = None
        for i, row in enumerate(view.rows):
            _draw_row(pdf, row, columns, widths, font, sanitize, header=False)
            if i == 0:
                separator_y = pdf.get_y()
        if separator_y is not None:
            # separador bajo la fila 0, como en clase; se dibuja al final para que el relleno de la fila 1 no lo tape
            pdf.set_draw_color(*ACCENT)
            pdf.set_line_width(1.0)
            x0 = pdf.l_margin
            pdf.line(x0, separator_y, x0 + sum(widths[j] for j in columns), separator_y)
        pdf.ln(4)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.2)
    return total


def _draw_row(pdf, cells, columns, widths, font, sanitize, header: bool) -> None:
    pdf.set_x(pdf.l_margin)
    y = pdf.get_y()
    min_ratio_box = None
    for j in columns:
        cell = cells[j]
        bold = header or j in FIXED_COLUMNS or PIVOT_ELEMENT in cell.roles or MIN_RATIO in cell.roles
        pdf.set_font(font, "B" if bold else "", FONT_SIZE)
        pdf.set_fill_color(*_fill(cell.roles, header))
        pdf.set_draw_color(*GRID)
        pdf.set_line_width(0.4)
        x = pdf.get_x()
        pdf.cell(widths[j], ROW_HEIGHT, sanitize(cell.text), border=1, align="C", fill=True)
        if MIN_RATIO in cell.roles:
            min_ratio_box = (x, y, widths[j])
    if min_ratio_box is not None:
        x, y0, w = min_ratio_box
        pdf.set_draw_color(*MIN_RATIO_BORDER)
        pdf.set_line_width(1.2)
        pdf.rect(x + 0.6, y0 + 0.6, w - 1.2, ROW_HEIGHT - 1.2)
    pdf.ln(ROW_HEIGHT)
