"""
Descripción de cada paso en viñetas con LaTeX (decisión 13, HU-09 y forma estándar).

El dominio entrega datos estructurados (`PivotReason`, `StandardForm`) y aquí se convierten en viñetas de Markdown con fórmulas `$...$`, respetando el selector Fracción/Decimal. `Step.justification` (texto plano) no se toca: lo siguen usando las pruebas y, más adelante, el PDF.

Las funciones devuelven una lista de líneas de Markdown ya con su viñeta ("- " o "  - " para sub-viñetas); la interfaz solo las une con saltos de línea.

Formato de la justificación (orden del documento):
    Entra -> Razones (una sub-viñeta por razón calculada, las que no aplican juntas) -> Sale -> Pivote -> Avisos (empates, Bland)
"""
from fractions import Fraction
from typing import List, Optional

from domain.solver import big_m_simplex
from domain.solver.solution import SolutionStatus
from domain.solver.step import PivotReason, RatioRow, StandardForm, Step
from domain.solver.symbolic import ValorM
from utils.formatting import (
    DECIMAL_MODE,
    FRACTION_MODE,
    latex_constraint,
    latex_number,
    latex_value,
    latex_var,
)


def _m(latex: str) -> str:
    """Fórmula en línea para Markdown/KaTeX."""
    return f"${latex}$"


def _var(name: str) -> str:
    return _m(latex_var(name))


def _is_zero(value) -> bool:
    if isinstance(value, ValorM):
        return value.m_coeff == 0 and value.constant == 0
    return value == 0


# Razones
# =======

def ratio_latex(row: RatioRow, mode: str = FRACTION_MODE) -> str:
    """
    LaTeX de una razón: '\\frac{12}{2} = 6'. Reglas del documento:
    - coeficiente 1: solo el valor ('6', no '6/1 = 6')
    - si el lado derecho o el coeficiente no es entero: '\\frac{209}{4} \\div 4 = \\frac{209}{16}', nunca '209/4/4'
    - modo Decimal: '52.25 \\div 4 = 13.0625'
    """
    rhs, coef, ratio = Fraction(row.rhs), Fraction(row.coefficient), Fraction(row.ratio)
    result = latex_number(ratio, mode)
    if coef == 1:
        return result
    integers = rhs.denominator == 1 and coef.denominator == 1
    if mode == FRACTION_MODE and integers:
        written = rf"\frac{{{rhs.numerator}}}{{{coef.numerator}}}"
        # 5/2 ya está simplificada: '\frac{5}{2}', no '\frac{5}{2} = \frac{5}{2}' (el caso '35/8 = 35/8')
        return written if written == result else f"{written} = {result}"
    return rf"{latex_number(rhs, mode)} \div {latex_number(coef, mode)} = {result}"


def _ratio_lines(reason: PivotReason, entering: str, mode: str) -> List[str]:
    applicable = [r for r in reason.ratio_rows if r.ratio is not None]
    skipped = [r for r in reason.ratio_rows if r.ratio is None]
    if not applicable:
        return [f"- **Razones**: ninguna ecuación tiene coeficiente positivo en la "
                f"columna de {entering} (todos $\\le 0$)."]
    minimum = min(r.ratio for r in applicable)
    lines = ["- **Razones** (lado derecho $\\div$ coeficiente positivo):"]
    for r in applicable:
        mark = " ← **mínima**" if r.ratio == minimum else ""
        lines.append(f"  - Ec {r.equation}: {_m(ratio_latex(r, mode))}{mark}")
    if skipped:
        eqs = ", ".join(f"Ec {r.equation}" for r in skipped)
        lines.append(f"  - No aplican (coef. $\\le 0$): {eqs}")
    return lines


# Justificación de un paso
# ========================

def describe_pivot(
    step: Step,
    minimize: bool = False,
    mode: str = FRACTION_MODE,
    final_status: Optional[SolutionStatus] = None,
) -> List[str]:
    """
    Viñetas de la decisión tomada en `step`.

    `final_status`: el estado de la solución, SOLO si `step` es el último paso (si no, None). Hace falta porque un paso sin fila que sale puede ser no acotado, no factible o el límite de iteraciones, y los datos del paso por sí solos no los distinguen.
    """
    reason = step.reason
    if reason is None:
        return _describe_final_tableau(step, minimize, mode, final_status)

    labels = step.column_labels
    entering = _var(labels[reason.entering_column])
    coefficient = _m(latex_value(reason.entering_coefficient, mode))
    lines: List[str] = []

    extra_pivot = _is_zero(reason.entering_coefficient)
    if extra_pivot:
        lines.append(f"- **Entra {entering}** (pivote extra): es no básica con coeficiente "
                     "$0$ en la fila 0, así que hay óptimos alternativos; $Z$ no cambia.")
    elif reason.bland:
        lines.append(f"- **Entra {entering}**: regla de Bland (menor índice con coeficiente "
                     f"negativo en la fila 0), {coefficient}.")
    else:
        lines.append(f"- **Entra {entering}**: coeficiente más negativo de la fila 0, {coefficient}.")

    lines += _ratio_lines(reason, entering, mode)

    if reason.leaving_row is not None:
        row = reason.leaving_row
        leaving = _var(step.basic_variables[row - 1])
        minimum = step.ratios[row - 1]
        lines.append(f"- **Sale {leaving}**: razón mínima {_m(latex_number(minimum, mode))} en la Ec {row}.")
        lines.append(f"- **Pivote** {_m('= ' + latex_value(reason.pivot_value, mode))} "
                     f"(fila Ec {row}, columna {entering}).")
    else:
        lines.append(_no_leaving_line(step, entering, mode, final_status))

    # Avisos
    if len(reason.tied_columns) > 1 and not reason.bland:
        names = " y ".join(_var(labels[c]) for c in reason.tied_columns)
        lines.append(f"- **Empate al entrar** entre {names}: entra {entering} por la regla del menor índice.")
    if len(reason.tied_rows) > 1 and reason.leaving_row is not None:
        eqs = " y ".join(f"Ec {r}" for r in reason.tied_rows)
        others = ", ".join(_var(step.basic_variables[r - 1])
                           for r in reason.tied_rows if r != reason.leaving_row)
        lines.append(f"- **Empate al salir (degeneración)** en {eqs}: sale "
                     f"{_var(step.basic_variables[reason.leaving_row - 1])} por la regla del "
                     f"menor índice; {others} queda en la base con valor $0$.")
    if reason.bland:
        lines.append("- **Regla de Bland activa**: se detectó ciclado y desde entonces entra la "
                     "variable de menor índice.")
    return lines


def _no_leaving_line(step: Step, entering: str, mode: str, final_status) -> str:
    if final_status == SolutionStatus.LIMITE_ITERACIONES:
        return (f"- **Límite de iteraciones**: se alcanzó el máximo de {big_m_simplex.MAX_ITERATIONS}; "
                "no se pivotea.")
    if final_status == SolutionStatus.NO_FACTIBLE:
        return "- **No factible**: " + _positive_artificial_text(step, mode)
    return (f"- **Sale**: ninguna. {entering} puede crecer sin límite, así que la solución "
            "es **no acotada**.")


def _positive_artificial_text(step: Step, mode: str) -> str:
    for i, name in enumerate(step.basic_variables, start=1):
        value = step.tableau[i][-1]
        if name.startswith("R") and value > 0:
            return (f"la artificial {_var(name)} sigue en la base con valor "
                    f"{_m(latex_value(value, mode) + ' > 0')}: la suma de artificiales no "
                    "se puede reducir.")
    return "una artificial sigue en la base con valor positivo."


def _describe_final_tableau(step: Step, minimize: bool, mode: str, final_status) -> List[str]:
    if final_status == SolutionStatus.NO_FACTIBLE:
        return ["- Ningún coeficiente negativo en la fila 0, pero " + _positive_artificial_text(step, mode)
                + " El modelo es **no factible**."]
    if final_status == SolutionStatus.OPTIMA:
        rhs0 = step.tableau[0][-1]
        z = rhs0.to_fraction() if isinstance(rhs0, ValorM) else Fraction(rhs0)
        if minimize:
            z = -z      # la fila 0 es la de −Z
        basics = ", ".join(
            _m(f"{latex_var(name)} = {latex_value(step.tableau[i][-1], mode)}")
            for i, name in enumerate(step.basic_variables, start=1)
        )
        return [
            "- **Óptima**: ningún coeficiente negativo en la fila 0.",
            f"- {_m('Z = ' + latex_number(z, mode))}; variables básicas: {basics}.",
        ]
    return [f"- {step.justification}"]   # no debería ocurrir; se muestra el texto del dominio


# Forma estándar
# ==============

def describe_standard_form(step: Step, minimize: bool = False, mode: str = FRACTION_MODE) -> List[str]:
    """
    Viñetas de la forma estándar del paso 0: nota de minimización, restricciones multiplicadas por −1, una ecuación aumentada por restricción y la fila 0 (inicial y preparada) solo con los términos distintos de cero.
    """
    sf: Optional[StandardForm] = step.standard_form
    if sf is None:
        return [f"- {note}" for note in step.setup_notes]

    n = len(sf.equations[0].coefficients) if sf.equations else 0
    decision = [f"x{j}" for j in range(1, n + 1)]
    lines: List[str] = []

    if minimize:
        lines.append("- **Minimización**: se resuelve $\\max W = -Z$; la fila 0 es la de $-Z$.")
    for f in sf.flipped:
        before = latex_constraint(f.original_coefficients, f.original_relation, f.original_rhs, mode)
        after = latex_constraint(f.transformed_coefficients, f.transformed_relation, f.transformed_rhs, mode)
        lines.append(f"- **Restricción {f.index}** con lado derecho negativo: {_m(before)} se "
                     f"multiplicó por $-1$ → {_m(after)}")
    for eq in sf.equations:
        names = decision + [name for name, _ in eq.added]
        coefs = list(eq.coefficients) + [c for _, c in eq.added]
        lines.append(f"- Ec {eq.index}: {_m(latex_constraint(coefs, '=', eq.rhs, mode, names))}")

    labels = list(step.column_labels[:-1])           # Z, x…, S…, R… (sin RHS)
    lines.append("- **Fila 0 inicial**: " + _m(_row0(sf.row0_initial, labels, mode)))
    if sf.row0_prepared is not None:
        artificial_eqs = [eq.index for eq in sf.equations
                          if any(name.startswith("R") for name, _ in eq.added)]
        eqs = " y ".join(f"Ec {i}" for i in artificial_eqs)
        lines.append(f"- **Preparación de la fila 0**: se resta $M$ veces {eqs} para que las "
                     "artificiales básicas queden con coeficiente $0$: "
                     + _m(_row0(sf.row0_prepared, labels, mode)))
    return lines


def _row0(row, labels, mode: str) -> str:
    """'Z - 3x_{1} - 5x_{2} + MR_{2} = 0': solo términos distintos de cero."""
    return latex_constraint(list(row[:-1]), "=", row[-1], mode, labels)


__all__ = ["describe_pivot", "describe_standard_form", "ratio_latex", "DECIMAL_MODE"]
