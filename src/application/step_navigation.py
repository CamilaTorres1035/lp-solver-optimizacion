"""
Navegación por iteraciones (HU-08) y resaltado del tableau (HU-09).

Navegación (decisión 7 del documento): la iteración que se ve es un número entero guardado en
st.session_state. clamp_step lo mantiene siempre entre 0 y N−1, y los botones (anterior/siguiente) y el
deslizador leen y escriben ese mismo número, así nunca se desincronizan.

Resaltado: build_tableau_view convierte un Step del dominio en un TableauView, que es el tableau ya
listo para mostrar (textos con el formato elegido) y con los "roles" de cada celda (columna pivote,
fila pivote, elemento pivote, razón mínima). Este módulo decide QUÉ se resalta; los colores los decide
quien dibuja: presentation/components/tableau_view.py en la pantalla y application/pdf/tableau_pdf.py
en el PDF. Así los dos resaltan exactamente lo mismo.

No usa Streamlit, por eso se prueba con unittest directamente.
"""
from dataclasses import dataclass
from typing import FrozenSet, Optional, Tuple

from domain.solver.step import Step
from utils.formatting import FRACTION_MODE, format_value

# Roles que puede tener una celda. Se acumulan: el elemento pivote tiene los tres primeros
# (está en la columna pivote, en la fila pivote y además es el elemento pivote)
PIVOT_COLUMN = "columna_pivote"
PIVOT_ROW = "fila_pivote"
PIVOT_ELEMENT = "elemento_pivote"
MIN_RATIO = "razon_minima"

_NO_ROLES: FrozenSet[str] = frozenset()   # celda sin resaltar


def clamp_step(index: int, n_steps: int) -> int:
    """
    Ajusta un índice de iteración para que siempre sea válido: entre 0 y n_steps − 1.
    Si no hay iteraciones devuelve 0. Ejemplos con 3 pasos: -1 -> 0, 1 -> 1, 7 -> 2.
    """
    if n_steps <= 0:
        return 0
    return max(0, min(int(index), n_steps - 1))


@dataclass(frozen=True)
class TableauCell:
    """Una celda del tableau: el texto que se muestra y sus roles de resaltado (puede no tener ninguno)."""
    text: str
    roles: FrozenSet[str] = _NO_ROLES


@dataclass(frozen=True)
class TableauView:
    """
    Tableau listo para dibujar.

    title: lo que pasa en la iteración, por ejemplo "Iteración 1: entra x2, sale S2".
    header: las celdas del encabezado (Ec #, VB, Z, variables..., Lado derecho, Razón).
    rows: una tupla de celdas por fila; la primera es la fila 0 (la de Z).
    """
    title: str
    header: Tuple[TableauCell, ...]
    rows: Tuple[Tuple[TableauCell, ...], ...]


def entering_column(step: Step) -> Optional[int]:
    """
    Índice de la columna de la variable que entra.
    Si hubo pivote, es su columna; si no hubo (por ejemplo, problema no acotado), es la columna que
    intentó entrar. None si no entra ninguna (tableau final).
    """
    if step.pivot is not None:
        return step.pivot.column
    return step.entering_column


def iteration_title(step: Step) -> str:
    """
    Título de la iteración. Tres casos:
    - hubo pivote:                   "Iteración 1: entra x1, sale S3"
    - alguien entra pero no hay pivote (no acotado, límite): "Iteración 4: entra x2, pero no se pivotea"
    - no entra nadie:                "Iteración 3: tableau final"
    """
    entering = entering_column(step)
    head = f"Iteración {step.iteration}"
    if step.pivot is not None:
        leaving = step.basic_variables[step.pivot.row - 1]
        return f"{head}: entra {step.column_labels[entering]}, sale {leaving}"
    if entering is not None:
        return f"{head}: entra {step.column_labels[entering]}, pero no se pivotea"
    return f"{head}: tableau final"


def build_tableau_view(
    step: Step,
    *,
    minimize: bool = False,
    number_format: str = FRACTION_MODE,
) -> TableauView:
    """
    Convierte un paso del simplex en un tableau con el formato de clase:
    columnas Ec #, VB, Z, variables, Lado derecho y Razón.

    Parámetros:
        step: el paso del dominio (tableau con valores, variables básicas, pivote y razones).
        minimize: True si el problema original es de minimización.
        number_format: "Fracción" o "Decimal" para los textos de las celdas.

    Reglas:
    - Fila 0: su VB es "Z", o "−Z" si se minimiza (en ese caso la fila 0 es la de −Z y su lado derecho
      muestra −Z). Su razón queda vacía.
    - Razón de la fila i: step.ratios[i−1]; "—" si en esa fila el coeficiente de la columna que entra
      es ≤ 0 (no se puede dividir).
    - Si no entra ninguna variable (tableau final), toda la columna Razón queda vacía: no hay prueba
      de razón mínima que mostrar.
    - Roles: la columna que entra (también su encabezado), la fila pivote (también Ec # y VB), el
      elemento pivote y la razón mínima (si hay empate, todas las filas empatadas).
    """
    entering = entering_column(step)
    pivot_row = step.pivot.row if step.pivot is not None else None
    show_ratios = entering is not None

    valid = [r for r in step.ratios if r is not None]
    r_min = min(valid) if show_ratios and valid else None     # razón mínima (None si no hay)

    def roles_for(row: int, col: int) -> FrozenSet[str]:
        """Roles de una celda de valores según su fila y su columna."""
        roles = set()
        if col == entering:
            roles.add(PIVOT_COLUMN)
        if row == pivot_row:
            roles.add(PIVOT_ROW)
        if col == entering and row == pivot_row:
            roles.add(PIVOT_ELEMENT)
        return frozenset(roles)

    def row_header_roles(row: int) -> FrozenSet[str]:
        """Ec # y VB se pintan como fila pivote si su fila es la pivote."""
        return frozenset({PIVOT_ROW}) if row == pivot_row else _NO_ROLES

    # El dominio llama "RHS" a la última columna; en pantalla se muestra "Lado derecho"
    header_labels = [
        "Lado derecho" if label == "RHS" else label for label in step.column_labels
    ]
    header = (
        (TableauCell("Ec #"), TableauCell("VB"))
        + tuple(
            TableauCell(label, frozenset({PIVOT_COLUMN}) if j == entering else _NO_ROLES)
            for j, label in enumerate(header_labels)
        )
        + (TableauCell("Razón"),)
    )

    rows = []
    for i, values in enumerate(step.tableau):
        if i == 0:
            basic = "−Z" if minimize else "Z"
            ratio = TableauCell("")
        else:
            basic = step.basic_variables[i - 1]
            ratio = _ratio_cell(step.ratios[i - 1], show_ratios, r_min, i == pivot_row, number_format)
        label = step.row_labels[i] if i < len(step.row_labels) else str(i)   # "Ec #" de la fila
        rows.append(
            (TableauCell(label, row_header_roles(i)), TableauCell(basic, row_header_roles(i)))
            + tuple(
                TableauCell(format_value(v, number_format), roles_for(i, j))
                for j, v in enumerate(values)
            )
            + (ratio,)
        )

    return TableauView(
        title=iteration_title(step), header=header, rows=tuple(rows)
    )


def _ratio_cell(ratio, show: bool, r_min, is_pivot_row: bool, number_format: str) -> TableauCell:
    """
    Celda de la columna Razón para una fila (desde la 1):
    vacía si no hay prueba de razón (show=False); "—" si la razón no aplica (ratio None); y si no, el
    valor, marcado como razón mínima cuando es igual a la mínima (pueden ser varias si hay empate).
    """
    if not show:
        return TableauCell("")
    if ratio is None:
        return TableauCell("—", frozenset({PIVOT_ROW}) if is_pivot_row else _NO_ROLES)
    roles = set()
    if is_pivot_row:
        roles.add(PIVOT_ROW)
    if r_min is not None and ratio == r_min:
        roles.add(MIN_RATIO)
    return TableauCell(format_value(ratio, number_format), frozenset(roles))
