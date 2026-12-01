"""
Filas y textos del análisis de sensibilidad (HU-11/12) listos para mostrar, sin Streamlit.

Los usa el PDF (HU-13). Tienen los mismos encabezados que la pestaña Sensibilidad, pero respetan el formato Fracción/Decimal también en las interpretaciones: las del informe se generan siempre en fracción, así que aquí se vuelven a escribir con el formato elegido.
"""
from fractions import Fraction
from typing import Dict, List, Optional, Tuple

from domain.model.enums import Relation
from domain.model.lp_model import LPModel
from domain.sensitivity.analyzer import SensitivityReport
from domain.sensitivity.interpretation import interpret_constraint, interpret_variable
from utils.formatting import FRACTION_MODE, format_number

# Mismo contenido que la "Síntesis de efectos" de la pestaña
EFFECTS_ROWS: Tuple[Dict[str, str], ...] = (
    {"Cambio en": "cⱼ de una VNB", "Base (VB)": "Permanece",
     "Solución (X*)": "Permanece", "FO (Z*)": "Permanece"},
    {"Cambio en": "cⱼ de una VB", "Base (VB)": "Permanece",
     "Solución (X*)": "Permanece", "FO (Z*)": "Cambia"},
    {"Cambio en": "bᵢ (recurso o requerimiento)", "Base (VB)": "Permanece",
     "Solución (X*)": "Cambia", "FO (Z*)": "Cambia"},
)


def _limit(value: Optional[Fraction], is_lower: bool, number_format: str) -> str:
    if value is None:
        return "-∞" if is_lower else "+∞"
    return format_number(value, number_format)


def variable_rows(report: SensitivityReport, number_format: str = FRACTION_MODE) -> List[Dict[str, str]]:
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
    """(holgura | exceso, valor), con la misma regla que el analizador."""
    if relation == Relation.LESS_EQUAL:
        return "holgura", rhs - final_value
    if relation == Relation.GREAT_EQUAL:
        return "exceso", final_value - rhs
    return "exceso", abs(final_value - rhs)


def active_summary(report: SensitivityReport, model: LPModel,
                   number_format: str = FRACTION_MODE) -> Tuple[List[str], List[str]]:
    """(['R1', ...], ['R2 (holgura: 3)', ...]): restricciones activas e inactivas."""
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
    """Interpretaciones (variables, restricciones) con el formato numérico elegido."""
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
