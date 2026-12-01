"""
Dibuja un tableau del simplex en el PDF (decisión 17).

Reglas:
- Página A4 horizontal y letra fija de 7 pt, que nunca se reduce (si no, en un 20×20 no se leería).
- Si el tableau no cabe a lo ancho, sus columnas se reparten en "bloques" que se dibujan uno debajo
  del otro. Las columnas "Ec #" y "VB" se repiten en cada bloque para saber siempre de qué fila se
  trata, y cada bloque lleva el rótulo "bloque k de N".

Usa el mismo TableauView que la pantalla (application/step_navigation), así que el resaltado es
idéntico: columna pivote en rojo, fila pivote en azul, elemento pivote en amarillo y la razón mínima
con un borde azul. Los colores son los de tableau_view.py ya mezclados con blanco, porque aquí no se
usan transparencias.

Se dibuja celda por celda con pdf.cell() en lugar de pdf.table(): es más rápido para tablas grandes.
"""
from typing import Callable, List, Sequence

from application.step_navigation import (
    MIN_RATIO,
    PIVOT_COLUMN,
    PIVOT_ELEMENT,
    PIVOT_ROW,
    TableauView,
)

FONT_SIZE = 7.0          # tamaño de letra del tableau; nunca menor (decisión 17)
PADDING = 3.0            # espacio entre el texto y el borde de la celda, a cada lado
ROW_HEIGHT = 11.0        # alto de cada fila, en puntos
FIXED_COLUMNS = (0, 1)   # índices de "Ec #" y "VB": se repiten en todos los bloques

# Colores RGB
HEADER_FILL = (252, 238, 245)    # fondo del encabezado (rosado claro)
COLUMN_FILL = (245, 190, 190)    # columna pivote: rgba(220, 38, 38, 0.30) sobre blanco
ROW_FILL = (220, 230, 252)       # fila pivote: rgba(37, 99, 235, 0.16) sobre blanco
ELEMENT_FILL = (253, 224, 71)    # elemento pivote (amarillo)
MIN_RATIO_BORDER = (29, 78, 216) # borde de la celda con la razón mínima (azul)
GRID = (243, 209, 228)           # líneas de la cuadrícula
ACCENT = (184, 50, 128)          # línea gruesa bajo la fila 0 (la de Z)


def split_columns(widths: Sequence[float], usable: float,
                  fixed: Sequence[int] = FIXED_COLUMNS) -> List[List[int]]:
    """
    Reparte las columnas en bloques que caben a lo ancho de la página.

    Método voraz: recorre las columnas en orden y las va metiendo en el bloque actual; cuando la
    siguiente ya no cabe, abre un bloque nuevo. El espacio disponible para cada bloque es el ancho
    útil menos lo que ocupan las columnas fijas, porque estas se repiten en todos.

    Parámetros:
        widths: ancho de cada columna (incluidas las fijas).
        usable: ancho útil de la página.
        fixed: índices de las columnas que se repiten (Ec # y VB).

    Devuelve:
        Una lista de bloques; cada bloque es la lista de índices de sus columnas, sin las fijas.
        Ejemplo con 2 fijas y 5 móviles que caben de a 3: [[2, 3, 4], [5, 6]].
        Una columna que sola no cabe queda en su propio bloque (nunca se pierde).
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
    """
    Alto aproximado del primer bloque del tableau (filas + encabezado + rótulo). renderer.py lo usa
    para no dejar el título de una iteración solo al pie de una página.
    """
    return (len(view.rows) + 2) * ROW_HEIGHT + 4


def column_widths(view: TableauView, measure: Callable[[str, bool], float]) -> List[float]:
    """
    Ancho de cada columna: el de su texto más ancho más el relleno de los dos lados.

    El encabezado se mide en negrita, igual que las columnas fijas (Ec #, VB), porque así se dibujan.
    `measure(texto, negrita)` devuelve el ancho de un texto con la fuente del tableau.
    """
    widths = []
    for j, head in enumerate(view.header):
        texts = [(head.text, True)] + [(row[j].text, j in FIXED_COLUMNS) for row in view.rows]
        widths.append(max(measure(t, b) for t, b in texts) + 2 * PADDING)
    return widths


def _fill(roles, header: bool):
    """
    Color de fondo de una celda según su papel en el pivote. Si una celda tiene varios papeles
    (el elemento pivote está en la fila y en la columna pivote), gana el de mayor prioridad:
    elemento pivote > fila pivote > columna pivote > normal.
    """
    if PIVOT_ELEMENT in roles:
        return ELEMENT_FILL
    if PIVOT_ROW in roles:
        return ROW_FILL
    if PIVOT_COLUMN in roles:
        return COLUMN_FILL
    return HEADER_FILL if header else (255, 255, 255)


def draw_tableau(pdf, view: TableauView, font: str, sanitize=lambda s: s) -> int:
    """
    Dibuja el tableau completo, partido en bloques si hace falta.

    Parámetros:
        pdf: el documento fpdf2.
        view: el tableau preparado por step_navigation.build_tableau_view (textos y papeles).
        font: fuente del texto.
        sanitize: adapta los textos a la fuente (ver renderer.to_latin1).

    Devuelve:
        Cuántos bloques usó (1 si cupo entero). Lo usan las pruebas.
    """
    def measure(text: str, bold: bool) -> float:
        """Ancho de un texto con la letra del tableau (en negrita o no)."""
        pdf.set_font(font, "B" if bold else "", FONT_SIZE)
        return pdf.get_string_width(sanitize(text))

    widths = column_widths(view, measure)
    usable = pdf.w - pdf.l_margin - pdf.r_margin
    blocks = split_columns(widths, usable)
    total = len(blocks)
    for k, block in enumerate(blocks, start=1):
        columns = list(FIXED_COLUMNS) + block          # Ec # y VB primero, luego las del bloque
        # Si el bloque no cabe entero en lo que queda de la página, empieza en una nueva
        # (un bloque nunca se parte entre dos páginas)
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
    # Se dejan el color y el grosor de línea por defecto para lo que se dibuje después
    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.2)
    return total


def _draw_row(pdf, cells, columns, widths, font, sanitize, header: bool) -> None:
    """
    Dibuja una fila del tableau (solo las columnas indicadas) y baja a la fila siguiente.

    Van en negrita: el encabezado, las columnas fijas, el elemento pivote y la razón mínima.
    La razón mínima lleva además un borde azul grueso, que se dibuja después de toda la fila para que
    las celdas vecinas no lo tapen.
    """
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
        pdf.rect(x + 0.6, y0 + 0.6, w - 1.2, ROW_HEIGHT - 1.2)   # un poco hacia adentro de la celda
    pdf.ln(ROW_HEIGHT)
