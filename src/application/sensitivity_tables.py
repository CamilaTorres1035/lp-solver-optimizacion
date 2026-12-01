"""
Filas y textos del análisis de sensibilidad (HU-11/12) listos para mostrar, sin Streamlit.

Los usa el PDF (HU-13). Tienen los mismos encabezados que la pestaña Sensibilidad (hecha por otro
integrante del equipo), con una diferencia: aquí todo respeta el formato Fracción/Decimal, también las
interpretaciones. Las interpretaciones que trae el informe (SensitivityReport) se generan siempre en
fracción, así que aquí se vuelven a escribir con el formato elegido.

Funciones:
- variable_rows   : tabla de variables (valor final, costo reducido, coeficiente y su rango).
- constraint_rows : tabla de restricciones (valor final, precio sombra, lado derecho y su rango).
- active_summary  : qué restricciones están activas y cuáles no (con su holgura o exceso).
- interpretations : las frases de interpretación, en el formato elegido.
- EFFECTS_ROWS    : la tabla fija de "Síntesis de efectos".

Un límite que no existe (rango abierto) llega como None y se muestra como -∞ o +∞.
"""
from fractions import Fraction
from typing import Dict, List, Optional, Tuple

from domain.model.enums import Relation
from domain.model.lp_model import LPModel
from domain.sensitivity.analyzer import SensitivityReport
from domain.sensitivity.interpretation import interpret_constraint, interpret_variable
from utils.formatting import FRACTION_MODE, format_number

# Tabla fija con el mismo contenido que la "Síntesis de efectos" de la pestaña:
# qué pasa con la base, la solución y Z cuando cambia un parámetro DENTRO de su rango.
# VNB = variable no básica; VB = variable básica.
EFFECTS_ROWS: Tuple[Dict[str, str], ...] = (
    {"Cambio en": "cⱼ de una VNB", "Base (VB)": "Permanece",
     "Solución (X*)": "Permanece", "FO (Z*)": "Permanece"},
    {"Cambio en": "cⱼ de una VB", "Base (VB)": "Permanece",
     "Solución (X*)": "Permanece", "FO (Z*)": "Cambia"},
    {"Cambio en": "bᵢ (recurso o requerimiento)", "Base (VB)": "Permanece",
     "Solución (X*)": "Cambia", "FO (Z*)": "Cambia"},
)


def _limit(value: Optional[Fraction], is_lower: bool, number_format: str) -> str:
    """Extremo de un rango: el número, o -∞ / +∞ si el rango no tiene límite por ese lado (None)."""
    if value is None:
        return "-∞" if is_lower else "+∞"
    return format_number(value, number_format)


def variable_rows(report: SensitivityReport, number_format: str = FRACTION_MODE) -> List[Dict[str, str]]:
    """
    Tabla de variables: una fila por variable de decisión.

    Columnas: Variable, Valor Final, Costo Reducido, Coeficiente Objetivo y el rango del coeficiente
    (Límite Inferior / Límite Superior) dentro del cual la solución óptima no cambia.
    Ejemplo (Wyndor, x1): Valor Final 2, Costo Reducido 0, Coeficiente 3, rango [0, 15/2].
    """
    return [
        {
            "Variable": row.name,
            "Valor Final": format_number(row.final_value, number_format),
            "Costo Reducido": format_number(row.reduced_cost, number_format),
            "Coeficiente Objetivo": format_number(row.objective_coefficient, number_format),
            "Límite Inferior": _limit(row.lower_limit, True, number_format),
            "Límite Superior": _limit(row.upper_limit, False, number_format),
        }
        for row in report.variables
    ]


def constraint_rows(report: SensitivityReport, number_format: str = FRACTION_MODE) -> List[Dict[str, str]]:
    """
    Tabla de restricciones: una fila por restricción.

    Columnas: Restricción, Valor Final (el lado izquierdo evaluado en la solución), Precio Sombra,
    Lado Derecho y el rango del lado derecho (Límite Inferior / Límite Superior) dentro del cual el
    precio sombra sigue valiendo.
    """
    return [
        {
            "Restricción": row.name,
            "Valor Final": format_number(row.final_value, number_format),
            "Precio Sombra": format_number(row.shadow_price, number_format),
            "Lado Derecho": format_number(row.rhs, number_format),
            "Límite Inferior": _limit(row.lower_limit, True, number_format),
            "Límite Superior": _limit(row.upper_limit, False, number_format),
        }
        for row in report.constraints
    ]


def _margin(relation: Relation, rhs: Fraction, final_value: Fraction) -> Tuple[str, Fraction]:
    """
    Cuánto le sobra a una restricción en la solución, con la misma regla que el analizador:
    - ≤ : holgura = lado derecho − valor final (lo que no se usó del recurso).
    - ≥ : exceso  = valor final − lado derecho (lo que se pasó del requerimiento).
    - = : diferencia en valor absoluto (normalmente 0).
    Devuelve (nombre, valor), por ejemplo ("holgura", 2).
    """
    if relation == Relation.LESS_EQUAL:
        return "holgura", rhs - final_value
    if relation == Relation.GREAT_EQUAL:
        return "exceso", final_value - rhs
    return "exceso", abs(final_value - rhs)


def active_summary(report: SensitivityReport, model: LPModel,
                   number_format: str = FRACTION_MODE) -> Tuple[List[str], List[str]]:
    """
    Separa las restricciones en activas e inactivas.

    Activa: se cumple con igualdad en la solución (no le sobra nada; limita el óptimo).
    Inactiva: le sobra algo; se muestra con su holgura o exceso.

    Devuelve (activas, inactivas), por ejemplo (["R2", "R3"], ["R1 (holgura: 2)"]).
    report.constraints y model.constraints están en el mismo orden, por eso se recorren juntas con zip.
    """
    active, inactive = [], []
    for row, constraint in zip(report.constraints, model.constraints):
        if row.is_active:
            active.append(row.name)
        else:
            label, margin = _margin(constraint.relation, constraint.rhs, row.final_value)
            inactive.append(f"{row.name} ({label}: {format_number(margin, number_format)})")
    return active, inactive


def interpretations(report: SensitivityReport, model: LPModel,
                    number_format: str = FRACTION_MODE) -> Tuple[List[str], List[str]]:
    """
    Vuelve a escribir las frases de interpretación con el formato numérico elegido.

    Usa las mismas funciones del dominio que generan las frases de la pantalla (interpret_variable e
    interpret_constraint), pasándoles el formato. En Fracción el resultado es idéntico al de la pantalla.

    Devuelve (frases de las variables, frases de las restricciones).
    """
    variables = [
        interpret_variable(row.name, row.final_value, row.reduced_cost, row.objective_coefficient,
                           row.lower_limit, row.upper_limit, number_format)
        for row in report.variables
    ]
    constraints = []
    for row, constraint in zip(report.constraints, model.constraints):
        _, slack = _margin(constraint.relation, constraint.rhs, row.final_value)
        constraints.append(
            interpret_constraint(row.name, row.final_value, row.shadow_price, row.rhs,
                                 row.lower_limit, row.upper_limit, slack, row.is_active,
                                 number_format)
        )
    return variables, constraints
