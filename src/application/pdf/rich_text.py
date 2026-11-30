"""
Líneas con texto, **negrita** y $fórmulas$ en el PDF, alineadas por la línea base (decisión 16).

Entrada: una línea del mismo Markdown mínimo que usa la pantalla ("- **Entra $x_{2}$**: ...", "  - Ec 2: ..."). Se parte en piezas (palabras y fórmulas), se acomodan en renglones que caben en el ancho y cada renglón se dibuja con todas sus piezas sobre la misma línea base:
- texto: pdf.text(x, base, palabra)  (fpdf2 ubica el texto por su línea base)
- fórmula: glifos compuestos por mathtext sobre la misma línea base (math_layout.draw_math)

Sin matplotlib, las fórmulas se escriben como texto plano (latex_to_plain).
"""
import re
from dataclasses import dataclass
from typing import Callable, List, Optional

from application.pdf.math_layout import MathLayout, draw_math, latex_to_mathtext, latex_to_plain, layout_math

_BULLET = re.compile(r"^(\s*)- ")
INDENT = 14.0          # puntos por nivel de viñeta
MATH_SCALE = 1.15      # Computer Modern se ve más pequeña que DejaVu al mismo tamaño (KaTeX hace lo mismo)
LINE_GAP = 2.5         # espacio extra entre renglones


@dataclass
class _Piece:
    kind: str                      # "text" | "math"
    text: str = ""
    bold: bool = False
    width: float = 0.0
    ascent: float = 0.0
    depth: float = 0.0
    layout: Optional[MathLayout] = None
    scale: float = 1.0


def split_segments(line: str):
    """
    'Hola **$x$ y** fin' -> [('text','Hola ',False), ('math','x',True), ('text',' y',True), ('text',' fin',False)].
    Los '$' separan texto y fórmula; los '**' alternan la negrita (también a través de fórmulas).
    """
    segments = []
    bold = False
    for index, chunk in enumerate(line.split("$")):
        if index % 2 == 1:
            segments.append(("math", chunk, bold))
            continue
        parts = chunk.split("**")
        for j, part in enumerate(parts):
            if j > 0:
                bold = not bold
            if part:
                segments.append(("text", part, bold))
    return segments


class RichTextWriter:
    """Escribe líneas de Markdown mínimo en un FPDF. `sanitize` adapta el texto a la fuente (latin-1 sin fuente Unicode)."""

    def __init__(self, pdf, font: str, size: float, with_math: bool,
                 sanitize: Callable[[str], str] = lambda s: s, bullet: str = "•",
                 color=(36, 17, 43)):
        self.pdf = pdf
        self.font = font
        self.size = size
        self.with_math = with_math
        self.sanitize = sanitize
        self.bullet = bullet
        self.color = color

    # Medidas de texto: proporciones típicas de una fuente sans
    def _text_metrics(self):
        return self.size * 0.78, self.size * 0.24

    def _text_piece(self, text: str, bold: bool) -> _Piece:
        text = self.sanitize(text)
        self.pdf.set_font(self.font, "B" if bold else "", self.size)
        ascent, depth = self._text_metrics()
        return _Piece("text", text, bold, self.pdf.get_string_width(text), ascent, depth)

    def _pieces(self, line: str) -> List[_Piece]:
        pieces: List[_Piece] = []
        for kind, content, bold in split_segments(line):
            if kind == "math":
                if self.with_math:
                    # Los renglones de un aligned (cada 6 términos, pensado para la pantalla) se
                    # acomodan seguidos: en la página apaisada caben más términos por renglón
                    for r, row in enumerate(latex_to_mathtext(content)):
                        if r > 0:
                            pieces.append(self._text_piece(" ", False))   # punto de corte entre tramos
                        layout = layout_math(row, round(self.size * MATH_SCALE, 2))
                        pieces.append(_Piece("math", row, bold, layout.width, layout.height,
                                             layout.depth, layout))
                    continue
                content, bold = latex_to_plain(content), False
            for token in re.findall(r"\S+|\s+", content):
                pieces.append(self._text_piece(token, bold))
        return pieces

    def write(self, line: str, x0: float, max_width: float) -> None:
        """Dibuja una línea (con su viñeta, si la tiene) desde la posición vertical actual."""
        match = _BULLET.match(line)
        indent = 0.0
        bullet = None
        if match:
            level = len(match.group(1)) // 2
            indent = INDENT * (level + 1)
            line = line[match.end():]
            bullet = (x0 + indent - INDENT * 0.7, self.bullet if level == 0 else "–")
        left = x0 + indent
        width = max_width - indent

        rows: List[List[_Piece]] = [[]]
        used = 0.0
        for piece in self._pieces(line):
            if piece.kind == "math" and piece.width > width:   # fórmula más ancha que la página: se reduce
                piece.scale = width / piece.width
                piece.width, piece.ascent, piece.depth = (
                    width, piece.ascent * piece.scale, piece.depth * piece.scale)
            if rows[-1] and used + piece.width > width and not piece.text.isspace():
                rows.append([])
                used = 0.0
            if not rows[-1] and piece.kind == "text" and piece.text.isspace():
                continue                                          # sin espacios al inicio del renglón
            rows[-1].append(piece)
            used += piece.width

        text_ascent, text_depth = self._text_metrics()
        for index, row in enumerate(rows):
            ascent = max([p.ascent for p in row] + [text_ascent])
            depth = max([p.depth for p in row] + [text_depth])
            height = ascent + depth + LINE_GAP
            if self.pdf.get_y() + height > self.pdf.page_break_trigger:
                self.pdf.add_page()
            base = self.pdf.get_y() + ascent
            if bullet is not None and index == 0:       # la viñeta va en la línea base del primer renglón
                self.pdf.set_font(self.font, "", self.size)
                self.pdf.text(bullet[0], base, self.sanitize(bullet[1]))
            x = left
            for p in row:
                if p.kind == "math":
                    draw_math(self.pdf, p.layout, x, base, p.scale, self.color)
                else:
                    self.pdf.set_font(self.font, "B" if p.bold else "", self.size)
                    if not p.text.isspace():
                        self.pdf.text(x, base, p.text)
                x += p.width
            self.pdf.set_y(self.pdf.get_y() + height)
