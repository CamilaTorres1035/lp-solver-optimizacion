"""
QUÉ va en el PDF (HU-13), como una lista de bloques. Es puro: no usa fpdf2 ni matplotlib, así se prueba el contenido (modo Fracción/Decimal, secciones, casos especiales) sin abrir ningún PDF. renderer.py se encarga de CÓMO se dibuja.

Reutiliza exactamente lo que muestra la pantalla: el LaTeX de utils/formatting, las viñetas de application/step_description, el tableau de application/step_navigation y las tablas de application/result_tables. Así el PDF no es un tercer formato que diverge (decisión 16).

Orden: título y opciones -> modelo -> (gráfico: figura y vértices) -> (paso a paso: forma estándar e iteraciones) -> solución final -> notas.
El análisis de sensibilidad se agregará aquí cuando existan HU-11/12.
"""
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple, Union

from application.result_tables import (
    build_slack_rows,
    build_solution_rows,
    build_vertices_rows,
    latex_solution_vector,
    uses_table,
)
from application.sensitivity_tables import (
    EFFECTS_ROWS,
    active_summary,
    constraint_rows,
    interpretations,
    variable_rows,
)
from application.step_description import describe_pivot, describe_standard_form
from application.step_navigation import TableauView, build_tableau_view
from domain.model.enums import OptimizationSense
from domain.model.lp_model import LPModel
from domain.sensitivity.analyzer import SensitivityReport
from domain.solver.solution import GraphicalResult, Solution, SolutionStatus
from utils.formatting import FRACTION_MODE, latex_constraint, latex_number, latex_objective, latex_var

MODE_DIRECT = "Directa"
MODE_STEP_BY_STEP = "Paso a paso"


# Bloques
# =======

@dataclass(frozen=True)
class Heading:
    text: str
    level: int = 1          # 0 = título del documento, 1 = sección, 2 = subsección


@dataclass(frozen=True)
class Paragraph:
    text: str               # Markdown mínimo: **negrita** y $fórmula$


@dataclass(frozen=True)
class Bullets:
    lines: Tuple[str, ...]  # "- ..." y "  - ..." (mismo formato que la pantalla)


@dataclass(frozen=True)
class Table:
    rows: Tuple[dict, ...]  # filas con las mismas claves; las claves son los encabezados


@dataclass(frozen=True)
class Tableau:
    view: TableauView


@dataclass(frozen=True)
class Figure:
    result: GraphicalResult
    sense: OptimizationSense
    number_format: str = FRACTION_MODE


@dataclass(frozen=True)
class Document:
    blocks: Tuple[Union[Heading, Paragraph, Bullets, Table, Tableau, Figure], ...]
    title: str = "Procedimiento"
    file_name: str = "procedimiento.pdf"


# Construcción
# ============

def build_document(
    model: LPModel,
    solution: Solution,
    *,
    method_label: str,
    mode: Optional[str] = MODE_STEP_BY_STEP,
    number_format: str = FRACTION_MODE,
    sensitivity: Optional[SensitivityReport] = None,
) -> Document:
    """
    Arma el contenido del PDF. `mode` es "Paso a paso" (forma estándar + iteraciones) o "Directa" (solo el resultado); en el método gráfico no aplica (None).

    `sensitivity` (HU-11/12) se agrega después de la solución final, en cualquier modo: es un análisis del resultado, no del procedimiento. Solo aplica si la solución es óptima.
    """
    minimize = model.sense == OptimizationSense.MINIMIZE
    blocks = [
        Heading("Solver de Programación Lineal: procedimiento", 0),
        Paragraph(f"**Método**: {method_label}.   "
                  + (f"**Modo**: {mode}.   " if mode else "")
                  + f"**Números**: {number_format}."),
    ]
    blocks += _model_blocks(model, number_format)

    if solution.graphical is not None:
        blocks += [
            Heading("Método gráfico"),
            Figure(solution.graphical, model.sense, number_format),
            Heading("Vértices", 2),
            Table(tuple(build_vertices_rows(solution.graphical, number_format))),
        ]
    elif mode == MODE_STEP_BY_STEP and solution.steps:
        blocks += _step_by_step_blocks(model, solution, minimize, number_format)

    blocks += _final_solution_blocks(model, solution, minimize, number_format)
    if sensitivity is not None and solution.status == SolutionStatus.OPTIMA:
        blocks += _sensitivity_blocks(model, sensitivity, number_format)

    return Document(
        blocks=tuple(blocks),
        title=f"Procedimiento - {method_label}",
        file_name=document_file_name(method_label, None if solution.graphical else mode),
    )


def document_file_name(method_label: str, mode: Optional[str]) -> str:
    """'procedimiento_gran_m_paso_a_paso.pdf', 'procedimiento_gráfico.pdf'."""
    slug = lambda text: text.lower().replace(" ", "_")
    return f"procedimiento_{slug(method_label)}" + (f"_{slug(mode)}" if mode else "") + ".pdf"


def _model_blocks(model: LPModel, number_format: str):
    n = model.n_variables
    lines = [f"- **Función objetivo**: ${latex_objective(model.sense.value, model.objective, number_format)}$"]
    for c in model.constraints:
        lines.append(f"- Restricción {c.original_index}: "
                     f"${latex_constraint(c.coefficients, c.relation.value, c.rhs, number_format)}$")
    last = latex_var(f"x{n}")
    signs = r"x_{1} \ge 0" if n == 1 else rf"x_{{1}}, \ldots, {last} \ge 0" if n > 2 else r"x_{1}, x_{2} \ge 0"
    lines.append(f"- No negatividad: ${signs}$")
    return [Heading("Modelo"), Bullets(tuple(lines))]


def _step_by_step_blocks(model, solution: Solution, minimize: bool, number_format: str):
    blocks = [
        Heading("Forma estándar"),
        Bullets(tuple(describe_standard_form(solution.steps[0], minimize, number_format))),
        Heading("Iteraciones"),
    ]
    last = len(solution.steps) - 1
    for k, step in enumerate(solution.steps):
        view = build_tableau_view(step, minimize=minimize, number_format=number_format)
        bullets = describe_pivot(step, minimize, number_format,
                                 solution.status if k == last else None)
        notes = tuple(f"- {n}" for n in step.notes if n not in step.setup_notes)
        blocks += [Heading(view.title, 2), Tableau(view), Bullets(tuple(bullets))]
        if notes:
            blocks.append(Bullets(notes))
    return blocks


def _final_solution_blocks(model, solution: Solution, minimize: bool, number_format: str):
    blocks = [Heading("Solución final"), Paragraph(f"**Estado**: {solution.status.value}. {solution.message}")]
    if solution.status == SolutionStatus.OPTIMA:
        z = latex_number(solution.optimal_value, number_format)
        blocks.append(Paragraph(f"$Z^{{*}} = {z}$" + ("  (en términos del problema original de minimización)"
                                                     if minimize else "")))
        blocks += _vector_blocks(solution.values, number_format)
        if solution.alt_values:
            blocks.append(Paragraph("**Segundo vértice óptimo**:"))
            blocks += _vector_blocks(solution.alt_values, number_format)
            blocks.append(Paragraph(r"Hay infinitos óptimos sobre el segmento que los une: "
                                    r"$x = \lambda A + (1-\lambda)B$, con $0 \le \lambda \le 1$."))
        if solution.slacks:
            blocks += [Heading("Holgura o exceso de cada restricción", 2),
                       Table(tuple(build_slack_rows(model, solution, number_format)))]
    elif solution.steps:
        blocks += [Heading("¿Por qué? (último paso del método)", 2),
                   Bullets(tuple(describe_pivot(solution.steps[-1], minimize, number_format,
                                                solution.status)))]
    if solution.notes:
        blocks += [Heading("Notas", 2), Bullets(tuple(f"- {n}" for n in solution.notes))]
    return blocks


def _sensitivity_blocks(model: LPModel, report: SensitivityReport, number_format: str):
    """Mismo contenido que la pestaña Sensibilidad (sin plegar las interpretaciones)."""
    variable_texts, constraint_texts = interpretations(report, model, number_format)
    active, inactive = active_summary(report, model, number_format)
    blocks = [
        Heading("Análisis de sensibilidad"),
        Heading("Variables", 2),
        Table(tuple(variable_rows(report, number_format))),
        Bullets(tuple(f"- {text}" for text in variable_texts)),
        Heading("Restricciones", 2),
        Table(tuple(constraint_rows(report, number_format))),
        Bullets((f"- **Activas**: {', '.join(active) or 'ninguna'}",
                 f"- **Inactivas**: {', '.join(inactive) or 'ninguna'}")),
        Bullets(tuple(f"- {text}" for text in constraint_texts)),
        Heading("Síntesis de efectos", 2),
        Paragraph("Efectos de cambiar un parámetro, siempre dentro de su rango."),
        Table(EFFECTS_ROWS),
    ]
    notes = tuple(report.notes) + ("Fuera del rango del lado derecho el precio sombra deja de "
                                   "valer y se debe resolver nuevamente.",)
    blocks += [Heading("Notas de sensibilidad", 2), Bullets(tuple(f"- {n}" for n in notes))]
    return blocks


def _vector_blocks(values: Sequence, number_format: str):
    if uses_table(values):
        return [Table(tuple(build_solution_rows(values, number_format)))]
    return [Paragraph(latex_solution_vector(values, number_format))]
