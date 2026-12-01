"""
Escribe en el PDF líneas que mezclan texto, **negrita** y $fórmulas$, alineadas por la línea base
(decisión 16).

La línea base es la línea imaginaria sobre la que "se apoyan" las letras (la parte de abajo de una "x").
Si texto y fórmulas no comparten la misma línea base, las fórmulas se ven saltadas hacia arriba o
hacia abajo respecto a las palabras.

Entrada: una línea con el mismo Markdown mínimo que usa la pantalla, por ejemplo
    "- **Entra $x_{2}$**: es la de coeficiente más negativo"     (viñeta de primer nivel)
    "  - Ec 2: $\\frac{12}{2} = 6$"                                (viñeta de segundo nivel)

Cómo se escribe (método write):
1. Se quita la viñeta y se calcula la sangría según el nivel.
2. La línea se parte en piezas: cada palabra, cada espacio y cada fórmula es una pieza con su ancho,
   cuánto sube sobre la línea base (ascent) y cuánto baja (depth).
3. Las piezas se acomodan en renglones que caben en el ancho (como un procesador de texto: si la
   siguiente pieza no cabe, empieza un renglón nuevo).
4. Cada renglón se dibuja con todas sus piezas sobre la misma línea base:
   - texto: pdf.text(x, base, palabra)  (fpdf2 ubica el texto por su línea base)
   - fórmula: math_layout.draw_math(), que dibuja los glifos sobre esa misma línea base.

Sin matplotlib, las fórmulas se escriben como texto plano (latex_to_plain).
"""
import re
from dataclasses import dataclass
from typing import Callable, List, Optional

from application.pdf.math_layout import MathLayout, draw_math, latex_to_mathtext, latex_to_plain, layout_math

_BULLET = re.compile(r"^(\s*)- ")   # "- " o "  - " al inicio: viñeta (el número de espacios da el nivel)
INDENT = 14.0          # sangría en puntos por cada nivel de viñeta
MATH_SCALE = 1.15      # la fuente de LaTeX (Computer Modern) se ve más pequeña que DejaVu al mismo tamaño;
                       # se agranda un 15 % para que combinen (KaTeX hace lo mismo en la pantalla)
LINE_GAP = 2.5         # espacio extra entre renglones, en puntos


@dataclass
class _Piece:
    """
    Una pieza de un renglón: una palabra, un espacio o una fórmula.

    kind: "text" o "math".
    text: el texto (o el LaTeX de la fórmula).
    bold: si va en negrita.
    width: ancho que ocupa, en puntos.
    ascent / depth: cuánto sube sobre la línea base y cuánto baja de ella (sirven para calcular la
        altura del renglón: una fracción sube y baja más que una palabra).
    layout: solo en fórmulas, los glifos ya posicionados (MathLayout).
    scale: solo en fórmulas; menor que 1 si la fórmula se achicó para caber en el ancho de la página.
    """
    kind: str
    text: str = ""
    bold: bool = False
    width: float = 0.0
    ascent: float = 0.0
    depth: float = 0.0
    layout: Optional[MathLayout] = None
    scale: float = 1.0


def split_segments(line: str):
    """
    Separa una línea en segmentos de texto y de fórmula, recordando si van en negrita.

    Los '$' separan texto y fórmula: lo que queda entre un par de '$' es fórmula (posición impar al
    partir por '$'). Los '**' encienden y apagan la negrita, y el estado se mantiene aunque haya
    fórmulas en medio.

    Ejemplo:
        'Hola **$x$ y** fin' -> [('text', 'Hola ', False), ('math', 'x', True),
                                 ('text', ' y', True), ('text', ' fin', False)]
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
                bold = not bold   # cada "**" cambia el estado de la negrita
            if part:
                segments.append(("text", part, bold))
    return segments


class RichTextWriter:
    """
    Escribe líneas de Markdown mínimo en un FPDF.

    Parámetros del constructor:
        pdf: el documento fpdf2 donde se escribe.
        font: nombre de la fuente del texto ("DejaVu" o "Helvetica").
        size: tamaño de letra en puntos.
        with_math: True para dibujar fórmulas con glifos de LaTeX; False para escribirlas en texto plano.
        sanitize: función que adapta cada texto a la fuente (to_latin1 con Helvetica; nada con DejaVu).
        bullet: símbolo de la viñeta de primer nivel ("•", o "-" sin fuente Unicode).
        color: color de las fórmulas (el mismo del texto).
    """

    def __init__(self, pdf, font: str, size: float, with_math: bool,
                 sanitize: Callable[[str], str] = lambda s: s, bullet: str = "•",
                 color=(36, 17, 43)):
        """Guarda la configuración; los parámetros se explican en la documentación de la clase."""
        self.pdf = pdf
        self.font = font
        self.size = size
        self.with_math = with_math
        self.sanitize = sanitize
        self.bullet = bullet
        self.color = color

    def _text_metrics(self):
        """
        (ascent, depth) del texto normal. fpdf2 no da estas medidas, así que se usan las proporciones
        típicas de una fuente sans: sube ~78 % del tamaño y baja ~24 % (por la "g", la "p"...).
        """
        return self.size * 0.78, self.size * 0.24

    def _text_piece(self, text: str, bold: bool) -> _Piece:
        """Crea la pieza de una palabra o un espacio, midiendo su ancho con la fuente actual."""
        text = self.sanitize(text)
        self.pdf.set_font(self.font, "B" if bold else "", self.size)
        ascent, depth = self._text_metrics()
        return _Piece("text", text, bold, self.pdf.get_string_width(text), ascent, depth)

    def _pieces(self, line: str) -> List[_Piece]:
        """
        Convierte una línea (ya sin viñeta) en la lista de piezas que se van a acomodar en renglones.
        El texto se parte en palabras y espacios para poder cortar el renglón entre palabras.
        """
        pieces: List[_Piece] = []
        for kind, content, bold in split_segments(line):
            if kind == "math":
                if self.with_math:
                    # Una expresión larga llega partida en un "aligned" (6 términos por renglón,
                    # pensado para la pantalla). En el PDF horizontal caben más, así que cada tramo
                    # es una pieza y se acomodan seguidos; entre tramos va un espacio, que es donde
                    # se puede cortar el renglón si hace falta.
                    for r, row in enumerate(latex_to_mathtext(content)):
                        if r > 0:
                            pieces.append(self._text_piece(" ", False))   # punto de corte entre tramos
                        layout = layout_math(row, round(self.size * MATH_SCALE, 2))
                        pieces.append(_Piece("math", row, bold, layout.width, layout.height,
                                             layout.depth, layout))
                    continue
                # Sin matplotlib: la fórmula se vuelve texto plano y se escribe como palabras normales
                content, bold = latex_to_plain(content), False
            for token in re.findall(r"\S+|\s+", content):   # palabras y espacios por separado
                pieces.append(self._text_piece(token, bold))
        return pieces

    def write(self, line: str, x0: float, max_width: float) -> None:
        """
        Dibuja una línea completa (con su viñeta, si la tiene) desde la posición vertical actual
        y deja el cursor debajo del último renglón.

        Parámetros:
            line: la línea en Markdown mínimo.
            x0: borde izquierdo (normalmente el margen).
            max_width: ancho disponible; lo que no quepa pasa al renglón siguiente.
        """
        # 1. Viñeta y sangría
        match = _BULLET.match(line)
        indent = 0.0
        bullet = None
        if match:
            level = len(match.group(1)) // 2          # 0 espacios = nivel 0, 2 espacios = nivel 1
            indent = INDENT * (level + 1)
            line = line[match.end():]
            # (x de la viñeta, símbolo): "•" en el primer nivel y "–" en el segundo
            bullet = (x0 + indent - INDENT * 0.7, self.bullet if level == 0 else "–")
        left = x0 + indent
        width = max_width - indent

        # 2 y 3. Piezas acomodadas en renglones
        rows: List[List[_Piece]] = [[]]
        used = 0.0                                    # ancho ya ocupado en el renglón actual
        for piece in self._pieces(line):
            if piece.kind == "math" and piece.width > width:   # fórmula más ancha que la página: se reduce
                piece.scale = width / piece.width
                piece.width, piece.ascent, piece.depth = (
                    width, piece.ascent * piece.scale, piece.depth * piece.scale)
            # Si no cabe, empieza renglón nuevo (un espacio nunca provoca el salto)
            if rows[-1] and used + piece.width > width and not piece.text.isspace():
                rows.append([])
                used = 0.0
            if not rows[-1] and piece.kind == "text" and piece.text.isspace():
                continue                                          # sin espacios al inicio del renglón
            rows[-1].append(piece)
            used += piece.width

        # 4. Dibujo: cada renglón es tan alto como su pieza más alta (una fracción lo agranda)
        text_ascent, text_depth = self._text_metrics()
        for index, row in enumerate(rows):
            ascent = max([p.ascent for p in row] + [text_ascent])
            depth = max([p.depth for p in row] + [text_depth])
            height = ascent + depth + LINE_GAP
            if self.pdf.get_y() + height > self.pdf.page_break_trigger:
                self.pdf.add_page()                   # el renglón no cabe: página nueva
            base = self.pdf.get_y() + ascent          # línea base común del renglón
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
