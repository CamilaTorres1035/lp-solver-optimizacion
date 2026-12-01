"""
Fórmulas del PDF (decisión 16).

Las fórmulas se escriben UNA sola vez, en el mismo LaTeX que usa la pantalla (utils/formatting), y aquí
se convierten a dos salidas posibles:
1. Fórmula "de verdad" (si matplotlib está instalado): matplotlib.mathtext calcula dónde va cada
   símbolo y aquí se escribe cada uno como texto con su fuente de LaTeX (Computer Modern). El
   resultado es vectorial (se ve nítido con zoom) y queda alineado con el texto por la línea base.
2. Texto plano legible (respaldo sin matplotlib): "\\frac{3}{2}x_{1} \\le 4" -> "3/2x1 ≤ 4".

Funciones principales:
- latex_to_mathtext: adapta el LaTeX de la pantalla a lo que entiende mathtext (que es más limitado).
- latex_to_plain: LaTeX -> texto plano.
- layout_math: LaTeX -> MathLayout (los glifos con su posición y las medidas de la fórmula).
- draw_math: dibuja un MathLayout en el PDF sobre una línea base dada.

Sistema de coordenadas de MathLayout: en puntos, con x hacia la derecha desde el inicio de la fórmula
e y hacia ARRIBA desde la línea base (como en matemáticas). En el PDF la y crece hacia ABAJO, por eso
draw_math resta: y_en_pdf = base - y.
"""
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Tuple

# \le y \ge (pero no \left, \geq...): el (?![a-zA-Z]) exige que no siga otra letra
_LE = re.compile(r"\\le(?![a-zA-Z])")
_GE = re.compile(r"\\ge(?![a-zA-Z])")
_ALIGNED = re.compile(r"\\begin\{aligned\}(.*?)\\end\{aligned\}", re.S)

# mathtext redondea las posiciones a píxeles enteros. Midiendo a 10 veces la resolución (720 dpi en
# lugar de 72) y dividiendo después entre 10, las posiciones quedan con décimas de punto de precisión.
_MEASURE_SCALE = 10


def math_available() -> bool:
    """True si matplotlib está instalado (sin él, el PDF sale con fórmulas en texto plano y sin figura)."""
    try:
        import matplotlib  # noqa: F401
        return True
    except ImportError:
        return False


def latex_to_mathtext(latex: str) -> List[str]:
    """
    Adapta el LaTeX de la pantalla (KaTeX) a mathtext, que entiende menos comandos.

    - \\le -> \\leq y \\ge -> \\geq (mathtext no conoce las formas cortas), sin tocar \\left.
    - \\begin{aligned} a \\\\ b \\end{aligned} -> ['a', 'b']: mathtext no tiene "aligned", así que se
      devuelve un tramo por renglón, sin los '&' de alineación. Lo que esté antes o después del
      aligned se pega al primer o al último tramo.

    Devuelve una lista de tramos; si no había aligned, la lista tiene un solo elemento.

    Ejemplo: "Z = \\begin{aligned}&3x_{1}\\\\&+ x_{2}\\end{aligned}" -> ["Z = 3x_{1}", "+ x_{2}"]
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


# Reemplazos de comandos LaTeX por su símbolo Unicode, para el texto plano. El orden importa:
# \infty va antes que \in para no dejar "∈fty".
_PLAIN_REPLACEMENTS = (
    (r"\leq", "≤"), (r"\geq", "≥"), (r"\div", "÷"), (r"\infty", "∞"), (r"\in", "∈"),
    (r"\lambda", "λ"), (r"\max", "max"), (r"\left(", "("), (r"\right)", ")"),
    (r"\ ", " "), (r"\,", " "), ("&", ""),
)
_FRAC = re.compile(r"\\frac\{([^{}]*)\}\{([^{}]*)\}")       # \frac{a}{b} -> a/b
_SUB = re.compile(r"_\{([^{}]*)\}")                          # x_{1} -> x1
_TEXT = re.compile(r"\\(?:text|mathrm)\{([^{}]*)\}")         # \text{hola} -> hola


def latex_to_plain(latex: str) -> str:
    """
    Convierte LaTeX en texto plano legible, para el PDF sin matplotlib.

    Ejemplo: '\\frac{3}{2}x_{1} \\le 4' -> '3/2x1 ≤ 4'.
    Al final quita las llaves y barras invertidas que hayan quedado y deja un solo espacio entre palabras.
    """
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
    Una fórmula ya "compuesta" por matplotlib.mathtext: sabemos qué símbolo va dónde.

    width: ancho total de la fórmula, en puntos.
    height: cuánto sube sobre la línea base.
    depth: cuánto baja bajo la línea base (por ejemplo, el denominador de una fracción).
    glyphs: cada símbolo como (archivo de la fuente, tamaño, carácter, x, y).
    rects: rectángulos rellenos, que son las rayas de las fracciones: (x, y inferior, ancho, alto).
    Todas las posiciones van en puntos, con y hacia ARRIBA desde la línea base.
    """
    width: float
    height: float
    depth: float
    glyphs: Tuple[Tuple[str, float, str, float, float], ...]
    rects: Tuple[Tuple[float, float, float, float], ...]


# matplotlib NO es seguro entre hilos: su lector de fórmulas comparte un estado interno. Streamlit genera
# cada PDF en un hilo aparte (el del botón de descarga), así que con dos usuarios descargando a la vez
# las fórmulas fallaban y el PDF salía en texto plano. Todo uso de matplotlib pasa por este candado
# para que solo un hilo lo use a la vez. Es RLock (reentrante) para que el mismo hilo pueda volver a
# tomarlo sin bloquearse.
MATPLOTLIB_LOCK = threading.RLock()


def configure_matplotlib() -> None:
    """
    Ajustes globales de matplotlib para el PDF. Se fijan directamente (no con rc_context, que los
    restaura al salir) porque entre hilos esas restauraciones se pisan unas a otras. No afecta al
    resto de la app: matplotlib solo se usa para el PDF.

    - backend "Agg": dibuja en memoria, sin abrir ventanas.
    - mathtext.fontset "cm": fuente Computer Modern, la misma de LaTeX y KaTeX.
    - svg.fonttype "path": el texto de la figura se guarda como trazos, así no depende de qué fuentes
      tenga instaladas quien abre el PDF.
    """
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["mathtext.fontset"] = "cm"     # Computer Modern, como LaTeX/KaTeX
    matplotlib.rcParams["svg.fonttype"] = "path"       # la figura no depende de fuentes del lector


@lru_cache(maxsize=4096)
def layout_math(latex_line: str, size: float = 9.0) -> MathLayout:
    """
    Compone una fórmula (un tramo de mathtext) con las fuentes Computer Modern que trae matplotlib.

    Parámetros:
        latex_line: un tramo de latex_to_mathtext (sin los '$').
        size: tamaño de letra en puntos.

    Devuelve:
        El MathLayout con las medidas y los glifos en puntos.

    Tiene caché (lru_cache) por (latex, tamaño): en un PDF las mismas fórmulas se repiten mucho
    (x_{1}, los mismos números...) y componer cada una cuesta varios milisegundos.

    Por qué glifos y no imágenes SVG: fpdf2 vuelve a leer y dibujar cada SVG como trazos, sin
    reutilizarlos; un 20×20 tardaba entre 13 y 18 s y pesaba hasta 4 MB. Escribiendo cada símbolo como texto con su
    fuente (la fuente se incrusta una sola vez) el resultado sigue siendo vectorial, tarda unos pocos
    segundos y pesa cientos de KB.
    """
    from matplotlib.font_manager import FontProperties
    from matplotlib.mathtext import MathTextParser

    dpi = 72 * _MEASURE_SCALE                       # a 72 dpi mathtext redondea a puntos enteros
    with MATPLOTLIB_LOCK:
        configure_matplotlib()
        # El parser "path" devuelve: ancho, alto total, profundidad, glifos y rectángulos, en píxeles
        # a la resolución pedida. Cada glifo es (fuente, tamaño, código del carácter, ..., x, y).
        width, height, depth, glyphs, rects = MathTextParser("path").parse(
            f"${latex_line}$", dpi=dpi, prop=FontProperties(size=size))
    k = _MEASURE_SCALE
    return MathLayout(
        width=width / k,
        height=(height - depth) / k,     # matplotlib da el alto total; aquí se guarda solo lo que sube
        depth=depth / k,
        glyphs=tuple((g[0].fname, float(g[1]), chr(g[2]), float(g[-2]) / k, float(g[-1]) / k)
                     for g in glyphs),
        rects=tuple(tuple(float(v) / k for v in r) for r in rects),
    )


def draw_math(pdf, layout: MathLayout, x: float, base: float, scale: float = 1.0,
              color: Tuple[int, int, int] = (36, 17, 43)) -> None:
    """
    Dibuja una fórmula en el PDF.

    Parámetros:
        pdf: el documento fpdf2.
        layout: la fórmula compuesta por layout_math.
        x: dónde empieza la fórmula (borde izquierdo).
        base: la línea base del renglón (la misma del texto que la rodea).
        scale: 1 = tamaño normal; menor que 1 si hubo que achicarla para que cupiera.
        color: color de los símbolos y de las rayas de fracción.

    Cada archivo de fuente Computer Modern (cmr10, cmmi10, cmsy10, cmex10) se registra en el PDF una
    sola vez; fpdf2 incrusta solo los símbolos que se usan, por eso el archivo pesa poco.
    """
    import os

    import logging
    # Las fuentes BaKoMa (Computer Modern) traen fechas de 1997 en su cabecera y fontTools muestra un
    # aviso por cada una; no afecta en nada, así que se silencia
    logging.getLogger("fontTools.ttLib.tables._h_e_a_d").setLevel(logging.ERROR)
    # Las fuentes ya registradas se recuerdan en el propio objeto pdf (un conjunto por documento)
    registered = pdf.__dict__.setdefault("_math_fonts", set())
    for font_file in {g[0] for g in layout.glyphs}:
        family = "MT" + os.path.splitext(os.path.basename(font_file))[0]   # p. ej. "MTcmmi10"
        if family not in registered:
            pdf.add_font(family, "", font_file)
            registered.add(family)
    # local_context restaura fuente y colores al salir: si el color de relleno de las rayas de
    # fracción se quedaba puesto, las tablas que venían después salían con las filas en negro
    with pdf.local_context(text_color=color, fill_color=color):
        for font_file, size, char, gx, gy in layout.glyphs:
            family = "MT" + os.path.splitext(os.path.basename(font_file))[0]
            pdf.set_font(family, "", size * scale)
            pdf.text(x + gx * scale, base - gy * scale, char)   # y hacia arriba -> se resta de la base
        for rx, ry, rw, rh in layout.rects:
            # Raya de fracción: fpdf2 ubica el rectángulo por su esquina SUPERIOR izquierda
            pdf.rect(x + rx * scale, base - (ry + rh) * scale, rw * scale, rh * scale, style="F")
