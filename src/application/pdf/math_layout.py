"""
Fórmulas del PDF (decisión 16): una sola fuente (el mismo LaTeX de la pantalla) y dos salidas
- fórmula vectorial compuesta con matplotlib.mathtext (si matplotlib está instalado): glifos Computer Modern escritos como texto, alineados por la línea base
- texto plano legible (respaldo sin matplotlib)

mathtext no reconoce \\le ni \\ge, ni el entorno aligned: `latex_to_mathtext` los traduce y devuelve una línea por renglón del aligned.

`layout_math` devuelve la fórmula compuesta y sus medidas en puntos (ancho, alto sobre la línea base, profundidad bajo ella); `draw_math` la dibuja sobre la línea base del renglón, así queda alineada con el texto
"""
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Tuple

_LE = re.compile(r"\\le(?![a-zA-Z])")
_GE = re.compile(r"\\ge(?![a-zA-Z])")
_ALIGNED = re.compile(r"\\begin\{aligned\}(.*?)\\end\{aligned\}", re.S)

# Escala para medir: mathtext redondea a píxeles enteros; a 10x la medida es precisa
_MEASURE_SCALE = 10


def math_available() -> bool:
    try:
        import matplotlib  # noqa: F401
        return True
    except ImportError:
        return False


def latex_to_mathtext(latex: str) -> List[str]:
    """
    LaTeX de pantalla -> líneas aptas para mathtext.
    - \\le -> \\leq, \\ge -> \\geq (sin tocar \\left)
    - \\begin{aligned} a \\\\ b \\end{aligned} -> ['a', 'b'] (sin los '&')
    """
    text = _GE.sub(r"\\geq", _LE.sub(r"\\leq", latex))
    match = _ALIGNED.search(text)
    if match is None:
        return [text.strip()]
    before, inner, after = text[:match.start()], match.group(1), text[match.end():]
    rows = [row.replace("&", "").strip() for row in inner.split(r"\\")]
    rows = [row for row in rows if row]
    rows[0] = f"{before.strip()} {rows[0]}".strip()
    rows[-1] = f"{rows[-1]} {after.strip()}".strip()
    return rows


_PLAIN_REPLACEMENTS = (
    (r"\leq", "≤"), (r"\geq", "≥"), (r"\div", "÷"), (r"\infty", "∞"), (r"\in", "∈"),
    (r"\lambda", "λ"), (r"\max", "max"), (r"\left(", "("), (r"\right)", ")"),
    (r"\ ", " "), (r"\,", " "), ("&", ""),
)
_FRAC = re.compile(r"\\frac\{([^{}]*)\}\{([^{}]*)\}")
_SUB = re.compile(r"_\{([^{}]*)\}")
_TEXT = re.compile(r"\\(?:text|mathrm)\{([^{}]*)\}")


def latex_to_plain(latex: str) -> str:
    """LaTeX -> texto plano: '\\frac{3}{2}x_{1} \\le 4' -> '3/2x1 ≤ 4'. Para el PDF sin matplotlib."""
    lines = latex_to_mathtext(latex)
    text = "  ".join(lines)
    text = _TEXT.sub(r"\1", text)
    text = _FRAC.sub(r"\1/\2", text)
    text = _SUB.sub(r"\1", text)
    for old, new in _PLAIN_REPLACEMENTS:
        text = text.replace(old, new)
    text = text.replace("{", "").replace("}", "").replace("\\", "")
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class MathLayout:
    """
    Fórmula ya compuesta por matplotlib.mathtext: cada glifo con su fuente, tamaño y posición, y los rectángulos (barras de fracción). Todo en puntos, con y hacia ARRIBA desde la línea base.
    """
    width: float
    height: float      # alto sobre la línea base
    depth: float       # profundidad bajo la línea base
    glyphs: Tuple[Tuple[str, float, str, float, float], ...]   # (archivo de fuente, tamaño, carácter, x, y)
    rects: Tuple[Tuple[float, float, float, float], ...]       # (x, y inferior, ancho, alto)


# matplotlib no es seguro entre hilos (el parser de mathtext comparte una pila de estado) y Streamlit genera cada PDF en un hilo aparte: con dos usuarios descargando a la vez las fórmulas fallaban. Todo uso de matplotlib pasa por este candado
MATPLOTLIB_LOCK = threading.RLock()


def configure_matplotlib() -> None:
    """
    Ajustes globales de matplotlib para el PDF, fijados una vez (no rc_context: entre hilos se pisan al restaurar). La app no usa matplotlib para nada más.
    """
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["mathtext.fontset"] = "cm"     # Computer Modern, como LaTeX/KaTeX
    matplotlib.rcParams["svg.fonttype"] = "path"       # la figura no depende de fuentes del lector


@lru_cache(maxsize=4096)
def layout_math(latex_line: str, size: float = 9.0) -> MathLayout:
    """
    Compone una línea de mathtext con fuentes Computer Modern (las trae matplotlib). Caché LRU por (latex, tamaño): en un PDF las mismas fórmulas se repiten mucho.

    Por qué glifos y no SVG: fpdf2 vuelve a leer y dibujar cada SVG como trazos sin reutilizarlos; un 20×20 tardaba 18 s y pesaba hasta 4 MB. Escribiendo cada glifo como texto con su fuente (embebida una sola vez) el resultado sigue siendo vectorial, sale en menos de un segundo y pesa cientos de KB
    """
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import MathTextParser

    dpi = 72 * _MEASURE_SCALE                       # a 72 dpi mathtext redondea a puntos enteros
    with MATPLOTLIB_LOCK:
        configure_matplotlib()
        width, height, depth, glyphs, rects = MathTextParser("path").parse(
            f"${latex_line}$", dpi=dpi, prop=FontProperties(size=size))
    k = _MEASURE_SCALE
    return MathLayout(
        width=width / k,
        height=(height - depth) / k,
        depth=depth / k,
        glyphs=tuple((g[0].fname, float(g[1]), chr(g[2]), float(g[-2]) / k, float(g[-1]) / k)
                     for g in glyphs),
        rects=tuple(tuple(float(v) / k for v in r) for r in rects),
    )


def draw_math(pdf, layout: MathLayout, x: float, base: float, scale: float = 1.0,
              color: Tuple[int, int, int] = (36, 17, 43)) -> None:
    """
    Dibuja la fórmula con su línea base en `base`. Cada fuente Computer Modern se registra una sola vez por documento (fpdf2 la incrusta solo con los glifos usados). Glifos y rectángulos van en `color`.
    """
    import os

    import logging
    # Las fuentes BaKoMa (Computer Modern) traen fechas de 1997 en su cabecera: fontTools avisa por cada una sin que importe
    logging.getLogger("fontTools.ttLib.tables._h_e_a_d").setLevel(logging.ERROR)
    registered = pdf.__dict__.setdefault("_math_fonts", set())
    for font_file in {g[0] for g in layout.glyphs}:
        family = "MT" + os.path.splitext(os.path.basename(font_file))[0]
        if family not in registered:
            pdf.add_font(family, "", font_file)
            registered.add(family)
    # local_context restaura fuente y colores al salir: si el color de relleno de las rayas de
    # fracción se quedaba puesto, las tablas que venían después salían con las filas en negro
    with pdf.local_context(text_color=color, fill_color=color):
        for font_file, size, char, gx, gy in layout.glyphs:
            family = "MT" + os.path.splitext(os.path.basename(font_file))[0]
            pdf.set_font(family, "", size * scale)
            pdf.text(x + gx * scale, base - gy * scale, char)
        for rx, ry, rw, rh in layout.rects:
            pdf.rect(x + rx * scale, base - (ry + rh) * scale, rw * scale, rh * scale, style="F")
