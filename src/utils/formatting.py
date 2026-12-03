"""
Formato compartido de números y expresiones (Fracción / Decimal).

El modo de formato lo decide quien llama (la UI lo lee de `st.session_state.number_format`).
"""
import re

from fractions import Fraction
from typing import Sequence, Tuple, Union

from domain.solver.symbolic import ValorM

FRACTION_MODE = "Fracción"
DECIMAL_MODE = "Decimal"

_SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def subscript(n: int) -> str:
    """1 -> '₁', 12 -> '₁₂'."""
    return str(n).translate(_SUBSCRIPTS)


def format_number(value: Fraction, mode: str = FRACTION_MODE) -> str:
    """
    Fracción: '3/2' o '4'.
    Decimal: hasta 4 decimales sin ceros sobrantes ('1.5', '4', '0.3333').
    """
    value = Fraction(value)
    if mode == DECIMAL_MODE:
        if value.denominator == 1:
            return str(value.numerator)
        text = f"{float(value):.4f}".rstrip("0").rstrip(".")
        return "0" if text in ("-0", "") else text
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def format_value(value: Union[int, Fraction, ValorM], mode: str = FRACTION_MODE) -> str:
    """
    Como format_number, pero también acepta ValorM (a + bM), que aparece en la
    fila 0 del tableau de Gran M. La M va primero, como en clase:
    Fracción: '2M + 3', '-11/10 M + 2/5', '-M', 'M - 5' (igual que str(ValorM)).
    Decimal:  '2M + 3', '-1.1M + 0.4', '-M', 'M - 5'.
    """
    if not isinstance(value, ValorM):
        return format_number(value, mode)
    a, b = value.constant, value.m_coeff
    if b == 0:
        return format_number(a, mode)

    # Término de la M: "M" si el coeficiente es ±1; si no, "2M", "1.1M" o "11/10 M"
    magnitude = abs(b)
    if magnitude == 1:
        m_term = "M"
    elif mode == FRACTION_MODE and magnitude.denominator != 1:
        m_term = f"{format_number(magnitude, mode)} M"   # '11/10 M': el espacio evita leer 10M
    else:
        m_term = f"{format_number(magnitude, mode)}M"
    if b < 0:
        m_term = "-" + m_term

    if a == 0:
        return m_term
    if a > 0:
        return f"{m_term} + {format_number(a, mode)}"
    return f"{m_term} - {format_number(-a, mode)}"


def format_point(point: Tuple[Fraction, Fraction], mode: str = FRACTION_MODE) -> str:
    """(2, 6) o (0, 5/2)."""
    return f"({format_number(point[0], mode)}, {format_number(point[1], mode)})"


def format_linear_expression(
    coefficients: Sequence[Fraction], mode: str = FRACTION_MODE
) -> str:
    """
    'x₁ + 5·x₂'; negativos con ' − '. Se omiten los coeficientes 0 y el 1
    (decisión 12: sin '0·x' ni '1·x'). Si todos son 0, devuelve '0'.
    """
    pieces = []
    for index, coefficient in enumerate(coefficients, start=1):
        coefficient = Fraction(coefficient)
        if coefficient == 0:
            continue
        magnitude = abs(coefficient)
        variable = f"x{subscript(index)}"
        term = variable if magnitude == 1 else f"{format_number(magnitude, mode)}·{variable}"
        if not pieces:
            pieces.append(f"−{term}" if coefficient < 0 else term)
        else:
            pieces.append(f"{'−' if coefficient < 0 else '+'} {term}")
    return " ".join(pieces) if pieces else "0"


_RELATION_SYMBOL = {"<=": "≤", ">=": "≥", "=": "="}


def format_constraint(
    coefficients: Sequence[Fraction],
    relation_value: str,
    rhs: Fraction,
    mode: str = FRACTION_MODE,
) -> str:
    """'3·x₁ + 2·x₂ ≤ 18'. `relation_value` es `Relation.<X>.value`."""
    symbol = _RELATION_SYMBOL.get(relation_value, relation_value)
    return f"{format_linear_expression(coefficients, mode)} {symbol} {format_number(rhs, mode)}"


# LaTeX (decisión 12)
# ===================
# Funciones puras que devuelven texto en LaTeX (sin los $). Reciben números ya
# convertidos (Fraction / ValorM), nunca el texto que escribió el usuario, así que
# no hay nada que escapar. En la pantalla se muestran con st.latex o con $...$
# dentro de st.markdown / st.info (Streamlit usa KaTeX); el PDF las convierte con
# application/pdf/math_layout. Las celdas del tableau, Plotly y st.dataframe
# siguen en texto plano (no entienden LaTeX).
#
# Recordatorio de LaTeX: \frac{a}{b} es una fracción, x_{1} un subíndice, \le y
# \ge son ≤ y ≥, y \text{...} escribe texto normal dentro de una fórmula.

# Símbolo de relación en LaTeX (acepta tanto "<=" como "≤")
_LATEX_RELATION = {
    "<=": r"\le", ">=": r"\ge", "=": "=",
    "≤": r"\le", "≥": r"\ge",
}
MAX_INLINE_TERMS = 8      # con más términos la expresión se parte en líneas
MAX_INLINE_WEIGHT = 64    # ...o si, aun con menos términos, el ancho estimado supera esto
TERMS_PER_LINE = 6        # tope de términos por línea cuando se parte
MAX_LINE_WEIGHT = 48      # ancho estimado máximo por línea
UNKNOWN = r"\text{?}"     # (esta ya existe; déjala como está)

_FRAC = re.compile(r"\\frac\{(\d+)\}\{(\d+)\}")
_LATEX_NOISE = re.compile(r"\\(?:left|right|text)|[{}\\_]")


def _term_weight(term: str) -> int:
    """
    Ancho aproximado de un término, en "caracteres". Una fracción pesa como su número más largo
    (+1) y los comandos de LaTeX (\\left, llaves, subíndices) no cuentan. Es una estimación para
    decidir dónde partir la línea, no una medida exacta.
    """
    flat = _FRAC.sub(lambda m: "0" * (max(len(m.group(1)), len(m.group(2))) + 1), term)
    return len(_LATEX_NOISE.sub("", flat)) + 1


def _split_lines(terms: list) -> list:
    """Agrupa los términos en líneas: máximo TERMS_PER_LINE por línea y MAX_LINE_WEIGHT de ancho."""
    lines, current, weight = [], [], 0
    for term in terms:
        w = _term_weight(term)
        if current and (len(current) >= TERMS_PER_LINE or weight + w > MAX_LINE_WEIGHT):
            lines.append(current)
            current, weight = [], 0
        current.append(term)
        weight += w
    if current:
        lines.append(current)
    return lines


def _join_terms(terms: list, tail: str = "") -> str:
    """
    Une los términos y le agrega `tail` al final (por ejemplo ' \\le 4').

    Va en una sola línea si hay pocos términos Y no son demasiado anchos (fracciones, paréntesis
    con M...). Si no, se parte con el entorno aligned: las líneas se separan con \\\\ y se alinean
    en el &. Sin términos, la expresión es '0'.
    """
    if not terms:
        terms = ["0"]
    total = sum(_term_weight(t) for t in terms)
    if len(terms) <= MAX_INLINE_TERMS and total <= MAX_INLINE_WEIGHT:
        return " ".join(terms) + tail
    lines = [" ".join(line) for line in _split_lines(terms)]
    body = r" \\ &".join(lines)
    return rf"\begin{{aligned}} &{body}{tail} \end{{aligned}}"

UNKNOWN = r"\text{?}"   # coeficiente que aún no es un número válido (vista previa)


def latex_number(value, mode: str = FRACTION_MODE) -> str:
    """
    Un número en LaTeX.
    Fracción: 3/2 -> '\\frac{3}{2}', -3/2 -> '-\\frac{3}{2}' (el signo va fuera), 4 -> '4'.
    Decimal: 3/2 -> '1.5' (igual que format_number).
    """
    value = Fraction(value)
    if mode == DECIMAL_MODE or value.denominator == 1:
        return format_number(value, mode)
    sign = "-" if value < 0 else ""
    return rf"{sign}\frac{{{abs(value.numerator)}}}{{{value.denominator}}}"


def latex_value(value, mode: str = FRACTION_MODE) -> str:
    """
    Como latex_number, pero también acepta ValorM (a + bM, de la fila 0 del Gran M), con la M primero
    como en clase. Ejemplos: '2M + 3', '-M', '-\\frac{11}{10}M + \\frac{2}{5}'.
    """
    if not isinstance(value, ValorM):
        return latex_number(value, mode)
    a, b = value.constant, value.m_coeff
    if b == 0:
        return latex_number(a, mode)
    magnitude = abs(b)
    m_term = "M" if magnitude == 1 else f"{latex_number(magnitude, mode)}M"
    if b < 0:
        m_term = "-" + m_term
    if a == 0:
        return m_term
    sign = "+" if a > 0 else "-"
    return f"{m_term} {sign} {latex_number(abs(a), mode)}"


def latex_var(name: str) -> str:
    """
    Nombre de variable con subíndice: 'x12' -> 'x_{12}', 'S3' -> 'S_{3}', 'Z' -> 'Z'.
    Separa las letras del número final. Siempre usa llaves: sin ellas, 'x_12' se leería como x₁2.
    """
    letters = name.rstrip("0123456789")
    digits = name[len(letters):]
    return f"{letters}_{{{digits}}}" if letters and digits else name


def _is_negative(value) -> bool:
    """True si el valor es negativo; para ValorM compara a + bM con 0 (M se toma como muy grande)."""
    if isinstance(value, ValorM):
        return value < ValorM(0)
    return Fraction(value) < 0


def _latex_terms(coefficients, names, mode: str) -> list:
    """
    Convierte coeficientes y nombres en términos con su signo: ['3x_{1}', '- x_{2}', '+ MR_{2}', ...].

    Reglas (forma compacta, como se escribe a mano):
    - Los coeficientes 0 se omiten.
    - El coeficiente 1 no se escribe: 'x_{2}' y no '1x_{2}'.
    - El primer término lleva el signo pegado ('-x_{1}'); los demás, separado ('- x_{2}', '+ x_{3}').
    - Un ValorM con M y parte numérica va entre paréntesis: '\\left(M + 2\\right)x_{1}'.
    - None = coeficiente desconocido (texto todavía inválido en la vista previa del formulario): '?x_{1}'.
    """
    terms = []
    for coefficient, name in zip(coefficients, names):
        var = latex_var(name)
        if coefficient is None:
            body, negative = f"{UNKNOWN}{var}", False
        else:
            if isinstance(coefficient, ValorM) and coefficient.m_coeff == 0:
                coefficient = coefficient.constant
            if coefficient == 0:
                continue
            mixed = isinstance(coefficient, ValorM) and coefficient.constant != 0
            if mixed:
                body, negative = rf"\left({latex_value(coefficient, mode)}\right){var}", False
            else:
                negative = _is_negative(coefficient)
                magnitude = -coefficient if negative else coefficient
                text = latex_value(magnitude, mode)
                body = var if text == "1" else f"{text}{var}"
        if not terms:
            terms.append(f"-{body}" if negative else body)
        else:
            terms.append(f"{'-' if negative else '+'} {body}")
    return terms

def _default_names(n: int) -> list:
    """Nombres por defecto de las variables de decisión: ['x1', 'x2', ..., 'xn']."""
    return [f"x{i}" for i in range(1, n + 1)]


def latex_linear_expression(coefficients, mode: str = FRACTION_MODE, names=None) -> str:
    """
    Expresión lineal en LaTeX: [3, -1, 0, 1/2] -> '3x_{1} - x_{2} + \\frac{1}{2}x_{4}'.
    `names` son los nombres de las variables; por defecto x1..xn.
    """
    names = names or _default_names(len(coefficients))
    return _join_terms(_latex_terms(coefficients, names, mode))


def latex_constraint(coefficients, relation: str, rhs, mode: str = FRACTION_MODE, names=None) -> str:
    """
    Restricción en LaTeX: ([1, 2], '<=', 4) -> 'x_{1} + 2x_{2} \\le 4'.
    `relation` puede ser '<=', '>=', '=' (o ≤, ≥). Si el lado derecho aún no es válido (None), se
    muestra '?'. `names` permite usar otras variables (holguras, artificiales) en la forma estándar.
    """
    names = names or _default_names(len(coefficients))
    symbol = _LATEX_RELATION.get(relation, relation)
    right = UNKNOWN if rhs is None else latex_value(rhs, mode)
    return _join_terms(_latex_terms(coefficients, names, mode), f" {symbol} {right}")


def latex_objective(sense: str, coefficients, mode: str = FRACTION_MODE) -> str:
    """
    Función objetivo en LaTeX: ('max', [3, 5]) -> '\\text{Max } Z = 3x_{1} + 5x_{2}'.
    `sense` puede ser 'max'/'maximizar' o 'min'/'minimizar' (solo se mira cómo empieza).
    """
    label = "Max" if str(sense).lower().startswith("max") else "Min"
    terms = _latex_terms(coefficients, _default_names(len(coefficients)), mode)
    return rf"\text{{{label} }} Z = " + _join_terms(terms)
