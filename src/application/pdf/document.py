"""
QUÉ va en el PDF (HU-13), como una lista ordenada de "bloques" de contenido.

Idea principal: separar el contenido del dibujo.
- Este módulo decide QUÉ se muestra (títulos, párrafos, viñetas, tablas, tableaux, figura) y en qué orden.
- renderer.py decide CÓMO se dibuja cada bloque con fpdf2.
Como este módulo es puro (no usa fpdf2 ni matplotlib), las pruebas revisan el contenido (secciones,
formato Fracción/Decimal, casos especiales) sin tener que abrir ni leer un PDF.

Reutiliza exactamente lo que muestra la pantalla: el LaTeX de utils/formatting, las viñetas de
application/step_description, el tableau de application/step_navigation y las tablas de
application/result_tables y application/sensitivity_tables. Así el PDF nunca dice algo distinto a la
pantalla (decisión 16).

Orden de las secciones:
    título y opciones -> modelo -> (gráfico: figura y vértices) -> (paso a paso: forma estándar e
    iteraciones) -> solución final -> (si es óptima: análisis de sensibilidad)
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

# Los dos modos de la pestaña Resolver (los mismos textos que muestra el selector)
MODE_DIRECT = "Directa"            # solo el resultado
MODE_STEP_BY_STEP = "Paso a paso"  # forma estándar + cada iteración


# Bloques
# =======
# Cada bloque es un dato inmutable (frozen) que solo guarda QUÉ mostrar. renderer.py tiene una
# función por tipo de bloque.

@dataclass(frozen=True)
class Heading:
    """Título. level 0 = título del documento, 1 = sección (con línea debajo), 2 = subsección."""
    text: str
    level: int = 1


@dataclass(frozen=True)
class Paragraph:
    """
    Párrafo con Markdown mínimo: **negrita** y $fórmula LaTeX$.

    Ejemplo: Paragraph("**Estado**: Óptima. $Z^{*} = 36$")
    """
    text: str


@dataclass(frozen=True)
class Bullets:
    """
    Lista de viñetas, con el mismo formato que la pantalla: "- texto" para el primer nivel y
    "  - texto" (dos espacios) para el segundo. Cada línea admite **negrita** y $fórmulas$.
    """
    lines: Tuple[str, ...]


@dataclass(frozen=True)
class Table:
    """
    Tabla simple. Cada fila es un diccionario y todas tienen las mismas claves; las claves son los
    encabezados de las columnas. Ejemplo: ({"Variable": "x1", "Valor": "2"}, {"Variable": "x2", ...}).
    """
    rows: Tuple[dict, ...]


@dataclass(frozen=True)
class Tableau:
    """Un tableau del simplex ya preparado para mostrar (el mismo TableauView que usa la pantalla)."""
    view: TableauView


@dataclass(frozen=True)
class Figure:
    """Figura del método gráfico. Guarda el resultado ya calculado: el PDF no recalcula geometría."""
    result: GraphicalResult
    sense: OptimizationSense
    number_format: str = FRACTION_MODE


@dataclass(frozen=True)
class Document:
    """
    Documento completo: los bloques en orden, el título (va en el pie de cada página) y el nombre
    sugerido del archivo para la descarga.
    """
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
    Arma el contenido completo del PDF.

    Parámetros:
        model: el modelo que escribió el usuario.
        solution: la solución que se va a exportar (de Gran M o del método gráfico).
        method_label: nombre del método para mostrar ("Gran M", "Gráfico").
        mode: "Paso a paso" (forma estándar + iteraciones) o "Directa" (solo el resultado).
            En el método gráfico no aplica y llega como None.
        number_format: "Fracción" o "Decimal"; se aplica a todos los números del documento.
        sensitivity: informe de sensibilidad (HU-11/12). Se agrega después de la solución final en
            cualquier modo, porque analiza el resultado, no el procedimiento. Solo se usa si la
            solución es óptima.

    Devuelve:
        Un Document con los bloques en orden; renderer.render_pdf() lo convierte en bytes.
    """
    minimize = model.sense == OptimizationSense.MINIMIZE
    blocks = [
        Heading("Solver de Programación Lineal: procedimiento", 0),
        # Línea con las opciones elegidas; "Modo" se omite en el método gráfico (mode = None)
        Paragraph(f"**Método**: {method_label}.   "
                  + (f"**Modo**: {mode}.   " if mode else "")
                  + f"**Números**: {number_format}."),
    ]
    blocks += _model_blocks(model, number_format)

    if solution.graphical is not None:
        # Método gráfico: en lugar de iteraciones hay una figura y la tabla de vértices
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
    """
    Nombre del archivo que se descarga, en minúsculas y con guiones bajos.

    Ejemplos: ("Gran M", "Paso a paso") -> "procedimiento_gran_m_paso_a_paso.pdf";
              ("Gráfico", None)         -> "procedimiento_gráfico.pdf".
    Está separado de build_document porque la pestaña necesita el nombre ANTES de generar el PDF
    (el botón de descarga lo pide al dibujarse, y el PDF se genera solo al pulsarlo).
    """
    slug = lambda text: text.lower().replace(" ", "_")
    return f"procedimiento_{slug(method_label)}" + (f"_{slug(mode)}" if mode else "") + ".pdf"


def _model_blocks(model: LPModel, number_format: str):
    """
    Sección "Modelo": función objetivo, cada restricción y la no negatividad, todo en LaTeX.

    La no negatividad se abrevia según el número de variables:
    1 variable -> x₁ ≥ 0; 2 -> x₁, x₂ ≥ 0; 3 o más -> x₁, …, xₙ ≥ 0.
    """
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
    """
    Secciones "Forma estándar" e "Iteraciones" (solo en modo Paso a paso).

    Por cada paso del simplex agrega: el título de la iteración, su tableau, las viñetas que
    justifican el pivote (las mismas de la pantalla) y las notas propias de ese paso.
    En el último paso, describe_pivot recibe el estado final (óptima, no acotada...) para explicar
    por qué el método se detuvo ahí.
    """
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
        # Las notas de preparación (setup_notes) ya salen en "Forma estándar": no se repiten
        notes = tuple(f"- {n}" for n in step.notes if n not in step.setup_notes)
        blocks += [Heading(view.title, 2), Tableau(view), Bullets(tuple(bullets))]
        if notes:
            blocks.append(Bullets(notes))
    return blocks


def _final_solution_blocks(model, solution: Solution, minimize: bool, number_format: str):
    """
    Sección "Solución final".

    - Si es óptima: Z*, el vector solución (en tabla si hay más de 6 variables), el segundo vértice
      cuando hay óptimos múltiples y la tabla de holgura/exceso de cada restricción.
    - Si no es óptima (no factible, no acotada...): "¿Por qué?" con las viñetas del último paso,
      que explican cómo lo detectó el método.
    - En ambos casos, las notas generales de la solución (degeneración, ciclado, etc.).
    """
    blocks = [Heading("Solución final"), Paragraph(f"**Estado**: {solution.status.value}. {solution.message}")]
    if solution.status == SolutionStatus.OPTIMA:
        z = latex_number(solution.optimal_value, number_format)
        blocks.append(Paragraph(f"$Z^{{*}} = {z}$" + ("  (en términos del problema original de minimización)"
                                                     if minimize else "")))
        blocks += _vector_blocks(solution.values, number_format)
        if solution.alt_values:
            # Óptimos múltiples: se muestran los dos vértices y el segmento que los une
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
    """
    Sección "Análisis de sensibilidad" (HU-11/12), con el mismo contenido que la pestaña
    Sensibilidad: tabla de variables, tabla de restricciones, activas/inactivas, interpretaciones,
    síntesis de efectos y notas.

    Diferencia con la pantalla: allí las interpretaciones se pliegan cuando son muchas; en el PDF van
    todas, porque en papel no se puede desplegar nada.
    """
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
    """
    Vector solución: en una línea de LaTeX si hay 6 variables o menos, o en tabla si hay más
    (decisión 14; con muchas variables una sola línea no se puede leer).
    """
    if uses_table(values):
        return [Table(tuple(build_solution_rows(values, number_format)))]
    return [Paragraph(latex_solution_vector(values, number_format))]
