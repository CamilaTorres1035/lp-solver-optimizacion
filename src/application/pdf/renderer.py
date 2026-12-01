"""
Dibuja un `Document` (document.py) con fpdf2, en memoria (BytesIO), sin escribir nada en disco.

- Página A4 apaisada (el tableau de 20×20 necesita el ancho; decisión 17), unidades en puntos.
- Con matplotlib: fórmulas en SVG vectorial y fuente DejaVu Sans (viene con matplotlib, cubre ≤, ÷, —, subíndices).
- Sin matplotlib (with_math=False): fuente Helvetica de fpdf2 y fórmulas en texto plano; los símbolos fuera de latin-1 se traducen (≤ -> <=, ÷ -> /, ...). La figura del método gráfico se omite con un aviso.
"""
import io
import os

from application.pdf.document import Bullets, Document, Figure, Heading, Paragraph, Table, Tableau
from application.pdf.rich_text import RichTextWriter
from application.pdf.tableau_pdf import draw_tableau, first_block_height

MARGIN = 36.0
BODY_SIZE = 9.0
ACCENT = (184, 50, 128)
TEXT = (36, 17, 43)
_HEADING_SIZES = {0: 16.0, 1: 13.0, 2: 10.5}
MIN_FIGURE_HEIGHT = 260.0   # con menos espacio la figura pasa a la página siguiente

_LATIN1 = str.maketrans({
    "≤": "<=", "≥": ">=", "÷": "/", "∞": "inf", "∈": "en", "λ": "lambda", "−": "-",
    "—": "-", "–": "-", "←": "<-", "→": "->", "•": "-", "★": "*",
    **{chr(0x2080 + d): str(d) for d in range(10)},
})


def to_latin1(text: str) -> str:
    """Texto apto para las fuentes base de fpdf2 (latin-1)."""
    return text.translate(_LATIN1).encode("latin-1", "replace").decode("latin-1")


def render_pdf(document: Document, with_math: bool = True) -> bytes:
    from fpdf import FPDF

    class _PDF(FPDF):
        def footer(self):
            self.set_y(-24)
            self.set_font(font, "", 7)
            self.set_text_color(130, 130, 130)
            self.cell(0, 10, sanitize(f"{document.title}  ·  página {self.page_no()}"), align="R")
            self.set_text_color(*TEXT)

    pdf = _PDF(orientation="L", unit="pt", format="A4")
    pdf.set_margins(MARGIN, MARGIN, MARGIN)
    pdf.set_auto_page_break(True, margin=MARGIN)
    pdf.set_title(document.title)
    pdf.set_creator("Solver de Programación Lineal")

    font, sanitize = _setup_font(pdf, with_math)
    pdf.add_page()
    pdf.set_text_color(*TEXT)
    usable = pdf.w - 2 * MARGIN
    writer = RichTextWriter(pdf, font, BODY_SIZE, with_math, sanitize,
                            bullet="•" if with_math else "-")

    blocks = document.blocks
    for index, block in enumerate(blocks):
        if isinstance(block, Heading):
            following = blocks[index + 1] if index + 1 < len(blocks) else None
            if isinstance(following, Tableau):   # el título de la iteración no se separa de su tableau
                needed = 40 + first_block_height(following.view)
                if pdf.get_y() + needed > pdf.page_break_trigger:
                    pdf.add_page()
            _heading(pdf, block, font, sanitize)
        elif isinstance(block, Paragraph):
            writer.write(block.text, MARGIN, usable)
            pdf.ln(2)
        elif isinstance(block, Bullets):
            for line in block.lines:
                writer.write(line, MARGIN, usable)
            pdf.ln(3)
        elif isinstance(block, Tableau):
            draw_tableau(pdf, block.view, font, sanitize)
        elif isinstance(block, Table):
            _table(pdf, block, font, sanitize)
        elif isinstance(block, Figure):
            _figure(pdf, block, writer, with_math, usable)
    return bytes(pdf.output())


def _setup_font(pdf, with_math: bool):
    if with_math:
        try:
            import matplotlib
            folder = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
            pdf.add_font("DejaVu", "", os.path.join(folder, "DejaVuSans.ttf"))
            pdf.add_font("DejaVu", "B", os.path.join(folder, "DejaVuSans-Bold.ttf"))
            return "DejaVu", (lambda s: s)
        except (ImportError, OSError, RuntimeError):
            pass
    return "Helvetica", to_latin1


def _heading(pdf, block: Heading, font: str, sanitize) -> None:
    size = _HEADING_SIZES.get(block.level, 10.0)
    if block.level <= 1 and pdf.get_y() > pdf.page_break_trigger - 90:
        pdf.add_page()                      # una sección no empieza al pie de la página
    pdf.ln(6 if block.level <= 1 else 3)
    pdf.set_font(font, "B", size)
    pdf.set_text_color(*(ACCENT if block.level == 1 else TEXT))
    pdf.multi_cell(0, size * 1.3, sanitize(block.text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*TEXT)
    if block.level == 1:
        pdf.set_draw_color(*ACCENT)
        pdf.set_line_width(0.6)
        pdf.line(MARGIN, pdf.get_y() + 1, pdf.w - MARGIN, pdf.get_y() + 1)
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.2)
    pdf.ln(4)


def _table(pdf, block: Table, font: str, sanitize) -> None:
    """Tablas pequeñas (vértices, holguras, solución): pdf.table() parte el texto largo en renglones."""
    if not block.rows:
        return
    from fpdf.fonts import FontFace

    headers = list(block.rows[0].keys())
    weights = [max(len(str(r[h])) for r in block.rows + ({h: h},)) + 4 for h in headers]
    pdf.set_font(font, "", 8)
    pdf.set_fill_color(255, 255, 255)     # filas en blanco aunque antes se haya dibujado algo con relleno
    pdf.set_text_color(*TEXT)
    style = FontFace(emphasis="BOLD", fill_color=(252, 238, 245))
    with pdf.table(col_widths=weights, text_align="LEFT", line_height=11,
                   headings_style=style, borders_layout="SINGLE_TOP_LINE",
                   padding=3) as table:
        heading = table.row()
        for h in headers:
            heading.cell(sanitize(h))
        for data in block.rows:
            row = table.row()
            for h in headers:
                row.cell(sanitize(str(data[h])))
    pdf.ln(6)


def _figure(pdf, block: Figure, writer: RichTextWriter, with_math: bool, usable: float) -> None:
    if not with_math:
        writer.write("**Figura omitida**: para dibujarla en el PDF instala matplotlib "
                     "(pip install -r requirements.txt).", MARGIN, usable)
        return
    from application.pdf.plot_pdf import graphical_svg

    width_in, height_in = 9.0, 5.4
    width = min(usable, width_in * 72)
    height = width * height_in / width_in
    room = pdf.page_break_trigger - pdf.get_y()
    if height > room:
        if room >= MIN_FIGURE_HEIGHT:       # se achica para usar el espacio que queda en la página
            width, height = width * room / height, room
        else:
            pdf.add_page()
    svg = graphical_svg(block.result, block.sense, block.number_format, (width_in, height_in))
    pdf.image(io.BytesIO(svg), x=MARGIN, y=pdf.get_y(), w=width, h=height)
    pdf.set_y(pdf.get_y() + height + 6)
