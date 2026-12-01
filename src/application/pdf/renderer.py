"""
CÓMO se dibuja el PDF: recorre los bloques de un `Document` (document.py) y dibuja cada uno con fpdf2.

Todo se hace en memoria (el resultado son bytes); nunca se escribe un archivo en disco.

Decisiones:
- Página A4 horizontal y unidades en puntos (1 pt = 1/72 de pulgada). Horizontal porque el tableau de
  un 20×20 necesita el ancho (decisión 17).
- Con matplotlib (with_math=True): el texto usa DejaVu Sans, una fuente que viene dentro de matplotlib
  y tiene ≤, ÷, —, subíndices, etc. Las fórmulas se escriben con las fuentes de LaTeX (math_layout.py).
- Sin matplotlib (with_math=False): se usa Helvetica, que trae fpdf2 pero solo tiene los caracteres de
  latin-1; por eso los símbolos se traducen (≤ -> <=, ÷ -> /, ...) con to_latin1, las fórmulas van en
  texto plano y la figura del método gráfico se reemplaza por un aviso.
"""
import io
import os

from application.pdf.document import Bullets, Document, Figure, Heading, Paragraph, Table, Tableau
from application.pdf.rich_text import RichTextWriter
from application.pdf.tableau_pdf import draw_tableau, first_block_height

MARGIN = 36.0                 # margen de la página en puntos (media pulgada)
BODY_SIZE = 9.0               # tamaño de letra del texto normal
ACCENT = (184, 50, 128)       # color de los títulos de sección (el rosado de la app)
TEXT = (36, 17, 43)           # color del texto (casi negro)
_HEADING_SIZES = {0: 16.0, 1: 13.0, 2: 10.5}   # tamaño de letra según el nivel del título
MIN_FIGURE_HEIGHT = 260.0     # con menos espacio que esto, la figura pasa a la página siguiente

# Traducción de símbolos que no existen en latin-1 (solo para el modo sin matplotlib)
_LATIN1 = str.maketrans({
    "≤": "<=", "≥": ">=", "÷": "/", "∞": "inf", "∈": "en", "λ": "lambda", "−": "-",
    "—": "-", "–": "-", "←": "<-", "→": "->", "•": "-", "★": "*",
    **{chr(0x2080 + d): str(d) for d in range(10)},   # subíndices ₀..₉ -> 0..9
})


def to_latin1(text: str) -> str:
    """
    Convierte un texto para que lo acepten las fuentes base de fpdf2 (Helvetica), que solo tienen
    los caracteres de latin-1. Primero traduce los símbolos conocidos (≤ -> <=) y lo que aún no
    exista se reemplaza por "?", para que fpdf2 nunca lance un error.
    """
    return text.translate(_LATIN1).encode("latin-1", "replace").decode("latin-1")


def render_pdf(document: Document, with_math: bool = True) -> bytes:
    """
    Dibuja el documento y devuelve el PDF como bytes (listo para st.download_button).

    Parámetros:
        document: el contenido armado por document.build_document().
        with_math: True para fórmulas con fuentes de LaTeX y la figura (requiere matplotlib);
            False para la versión de respaldo en texto plano.
    """
    from fpdf import FPDF

    class _PDF(FPDF):
        """FPDF con pie de página: "<título>  ·  página n", en gris y alineado a la derecha."""

        def footer(self):
            """Pie de página. fpdf2 llama a footer() sola al cerrar cada página."""
            self.set_y(-24)
            self.set_font(font, "", 7)
            self.set_text_color(130, 130, 130)
            self.cell(0, 10, sanitize(f"{document.title}  ·  página {self.page_no()}"), align="R")
            self.set_text_color(*TEXT)

    pdf = _PDF(orientation="L", unit="pt", format="A4")
    pdf.set_margins(MARGIN, MARGIN, MARGIN)
    pdf.set_auto_page_break(True, margin=MARGIN)   # salto de página automático al llegar al margen
    pdf.set_title(document.title)
    pdf.set_creator("Solver de Programación Lineal")

    # font: nombre de la fuente; sanitize: función que adapta cada texto a esa fuente
    font, sanitize = _setup_font(pdf, with_math)
    pdf.add_page()
    pdf.set_text_color(*TEXT)
    usable = pdf.w - 2 * MARGIN          # ancho disponible para escribir
    writer = RichTextWriter(pdf, font, BODY_SIZE, with_math, sanitize,
                            bullet="•" if with_math else "-")

    blocks = document.blocks
    for index, block in enumerate(blocks):
        if isinstance(block, Heading):
            following = blocks[index + 1] if index + 1 < len(blocks) else None
            if isinstance(following, Tableau):
                # El título de una iteración no debe quedar solo al pie de la página y su tableau en la
                # siguiente: si no cabe el título + el primer bloque del tableau, se salta de página antes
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
    """
    Elige y registra la fuente del texto.

    Devuelve (nombre_de_fuente, sanitize). Con matplotlib usa DejaVu Sans (regular y negrita), que se
    toma de la carpeta de fuentes de matplotlib, y sanitize no cambia nada. Si no se puede (no hay
    matplotlib o falta el archivo), usa Helvetica y sanitize = to_latin1.
    """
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
    """
    Dibuja un título. Los de sección (nivel 1) van en rosado con una línea debajo y, si están muy
    cerca del final de la página (menos de 90 pt), empiezan en una página nueva.
    """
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
    """
    Dibuja una tabla pequeña (vértices, holguras, solución, sensibilidad) con pdf.table() de fpdf2,
    que parte en renglones el texto que no cabe en la celda.

    El ancho de cada columna es proporcional al texto más largo de esa columna (encabezado incluido),
    así las columnas de números quedan angostas y las de expresiones anchas.
    """
    if not block.rows:
        return
    from fpdf.fonts import FontFace

    headers = list(block.rows[0].keys())
    weights = [max(len(str(r[h])) for r in block.rows + ({h: h},)) + 4 for h in headers]
    pdf.set_font(font, "", 8)
    # Fondo blanco y texto normal explícitos: si un dibujo anterior dejó otro color de relleno, la
    # tabla lo heredaría (así salieron una vez las filas en negro)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_text_color(*TEXT)
    style = FontFace(emphasis="BOLD", fill_color=(252, 238, 245))   # encabezado en negrita, fondo rosado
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
    """
    Inserta la figura del método gráfico como imagen vectorial (SVG hecho con matplotlib).

    Tamaño base: 9 × 5,4 pulgadas, sin pasar del ancho disponible. Si no cabe en lo que queda de la
    página, se achica para aprovechar ese espacio cuando quedan al menos MIN_FIGURE_HEIGHT puntos
    (así no queda media página en blanco); si queda menos, pasa a la página siguiente.
    Sin matplotlib escribe un aviso en lugar de la figura.
    """
    if not with_math:
        writer.write("**Figura omitida**: para dibujarla en el PDF instala matplotlib "
                     "(pip install -r requirements.txt).", MARGIN, usable)
        return
    from application.pdf.plot_pdf import graphical_svg

    width_in, height_in = 9.0, 5.4
    width = min(usable, width_in * 72)           # 72 pt por pulgada
    height = width * height_in / width_in        # se conserva la proporción
    room = pdf.page_break_trigger - pdf.get_y()  # espacio que queda en la página
    if height > room:
        if room >= MIN_FIGURE_HEIGHT:       # se achica para usar el espacio que queda en la página
            width, height = width * room / height, room
        else:
            pdf.add_page()
    svg = graphical_svg(block.result, block.sense, block.number_format, (width_in, height_in))
    pdf.image(io.BytesIO(svg), x=MARGIN, y=pdf.get_y(), w=width, h=height)
    pdf.set_y(pdf.get_y() + height + 6)
