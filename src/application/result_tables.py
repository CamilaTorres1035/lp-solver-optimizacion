"""
Filas de las tablas de resultados. Las usan la pantalla (presentation) y el PDF (application/pdf), así
los dos muestran exactamente lo mismo.

Funciones:
- build_slack_rows      : holgura o exceso de cada restricción (HU-15).
- build_solution_rows   : vector solución en tabla (Variable, Valor), cuando hay más de 6 variables.
- uses_table            : decide si el vector va en tabla (más de 6 variables) o en una línea de LaTeX.
- latex_solution_vector : vector solución en LaTeX, cuando hay 6 variables o menos.
- build_vertices_rows   : tabla de vértices del método gráfico (HU-04).

Cada fila es un diccionario {encabezado: texto}; así se pasa directo a st.table o al bloque Table del PDF.

Los valores de holgura vienen de Solution.slacks, que el dominio calcula sobre el modelo ORIGINAL
(lado derecho − lado izquierdo en ≤, lado izquierdo − lado derecho en ≥, 0 en =). Por eso el valor es
correcto aunque el solver haya multiplicado una restricción por −1. El tipo sale de la relación original.

Se escribe "Restricción i" y no "Ri" para no confundir con las variables artificiales R_i
(decisión 4 del documento de diseño).

Antes estas funciones vivían en presentation/components; se movieron aquí porque el PDF también las
necesita y application no puede importar de presentation (las capas solo dependen hacia adentro).
"""
from typing import Dict, List

from domain.model.enums import Relation
from domain.model.lp_model import LPModel
from domain.solver.solution import GraphicalResult, Solution
from utils.formatting import FRACTION_MODE, format_constraint, format_number, latex_number, latex_var, subscript

# Nombre que se muestra según el tipo de restricción
_KIND = {
    Relation.LESS_EQUAL: "Holgura",
    Relation.GREAT_EQUAL: "Exceso",
    Relation.EQUAL: "Igualdad (sin holgura)",
}


def build_slack_rows(
    model: LPModel, solution: Solution, number_format: str = FRACTION_MODE
) -> List[Dict[str, str]]:
    """
    Tabla de holgura/exceso: una fila por restricción.

    Columnas: "Restricción" (Restricción 1, 2...), "Expresión" (la restricción como la escribió el
    usuario), "Tipo" (Holgura, Exceso o Igualdad) y "Valor".

    Ejemplo (Wyndor, restricción 1: x₁ ≤ 4 con x₁ = 2):
        {"Restricción": "Restricción 1", "Expresión": "x₁ ≤ 4", "Tipo": "Holgura", "Valor": "2"}
    """
    return [
        {
            "Restricción": f"Restricción {constraint.original_index}",
            "Expresión": format_constraint(
                constraint.coefficients, constraint.relation.value,
                constraint.rhs, number_format,
            ),
            "Tipo": _KIND[constraint.relation],
            "Valor": format_number(slack, number_format),
        }
        for constraint, slack in zip(model.constraints, solution.slacks)
    ]

def build_solution_rows(
    values, number_format: str = FRACTION_MODE
) -> List[Dict[str, str]]:
    """
    Vector solución en tabla, con columnas "Variable" y "Valor".

    `values` son pares (nombre, valor), por ejemplo [("x1", 2), ("x2", 6)]. Los nombres x1, x2... se
    muestran con subíndice (x₁, x₂); cualquier otro nombre se deja tal cual.
    """
    rows = []
    for name, value in values:
        shown = f"x{subscript(int(name[1:]))}" if len(name) > 1 and name[1:].isdigit() else name
        rows.append({
            "Variable": shown,
            "Valor": format_number(value, number_format),
        })
    return rows


# Con más de 6 variables el vector solución va en tabla; con 6 o menos, en LaTeX dentro de la tarjeta (HU-15, decisión 14)
TABLE_THRESHOLD = 6


def uses_table(values) -> bool:
    """True si el vector solución tiene más de 6 variables y por eso se muestra en tabla."""
    return len(values) > TABLE_THRESHOLD


def latex_solution_vector(values, number_format: str = FRACTION_MODE) -> str:
    """
    Vector solución en LaTeX, por ejemplo '$x_{1} = 2$, $x_{2} = 6$'.

    Cada variable es una fórmula separada (y no una sola fórmula con todas) para que el texto pueda
    saltar de línea entre variables y nunca se corte una fórmula a la mitad.
    """
    return ", ".join(
        f"${latex_var(name)} = {latex_number(value, number_format)}$" for name, value in values
    )


def build_vertices_rows(
    result: GraphicalResult, number_format: str = FRACTION_MODE
) -> List[Dict[str, str]]:
    """
    Tabla de vértices del método gráfico: una fila por vértice (V1, V2...).

    Columnas: "Vértice", "x₁", "x₂", "Tipo" y "Z".
    - Tipo es "FEV" (vértice factible), "FEV (óptimo)" o "No factible".
    - Z solo se muestra en los factibles; en los no factibles va "—", porque su valor de Z no
      tiene sentido (no cumplen las restricciones).
    """
    optimal = set(result.optimal_vertices)
    rows: List[Dict[str, str]] = []
    for index, vertex in enumerate(result.vertices, start=1):
        if vertex.is_feasible:
            kind = "FEV (óptimo)" if vertex.point in optimal else "FEV"
            z_text = format_number(vertex.z_value, number_format)
        else:
            kind, z_text = "No factible", "—"
        rows.append({
            "Vértice": f"V{index}",
            "x₁": format_number(vertex.point[0], number_format),
            "x₂": format_number(vertex.point[1], number_format),
            "Tipo": kind,
            "Z": z_text,
        })
    return rows
