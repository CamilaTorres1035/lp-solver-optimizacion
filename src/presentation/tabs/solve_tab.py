"""
Pestaña "Resolver"

Flujo en cada ejecución:
    1. Si no hay modelo confirmado, se pide definirlo
    2. SELECTOR de método (siempre visible). El aviso de n ≠ 2 sale AL SELECCIONAR el método gráfico, sin esperar a pulsar Resolver
    3. SELECTOR de modo Directa / Paso a paso (HU-15), solo en los métodos símplex: el gráfico no tiene iteraciones
    4. Botón Resolver -> caso de uso `solve_lp` -> `st.session_state.solutions[method]`
    5. Resultados
       - Gráfico: figura de Plotly, tabla de vértices y solución final (HU-04)
       - Símplex en Paso a paso: forma estándar, navegación (HU-08), tableau resaltado y justificación (HU-09) y la solución final
       - Símplex en Directa: solo la solución final

Cambiar de modo o de iteración solo vuelve a dibujar: el solver corre únicamente al pulsar Resolver (HU-08 y HU-15).

Estado que usa (st.session_state)
- model_defined / model : los escribe model_tab
- solutions             : dict {SolverMethod: Solution} con lo resuelto por método
- current_step          : índice de iteración para HU-08 (se reinicia al resolver)
- solve_mode_choice     : modo elegido; sobrevive aunque el selector se oculte con el método gráfico
- results_invalidated   : aviso "debes resolver nuevamente" (HU-05)
- number_format         : "Fracción" | "Decimal"

Una solución solo se muestra si coincide con el método elegido y con el modelo actual (`model_fingerprint`), para no enseñar resultados desactualizados (HU-05)
"""

import streamlit as st

from application.step_description import describe_pivot, describe_standard_form
from application.step_navigation import build_tableau_view
from application.use_cases.solve_lp import solve_lp
from domain.model.enums import OptimizationSense
from domain.model.lp_model import LPModel
from domain.solver.solution import (
    Solution,
    SolutionStatus,
)
from domain.solver.solver_factory import SolverMethod
from domain.solver.step import Step
from presentation.components.navigation import render_navigator
from presentation.components.plot_view import (
    build_graphical_figure,
    build_vertices_rows,
    hidden_vertices_count,
)
from presentation.components.solution_view import (
    build_slack_rows,
    build_solution_rows,
    latex_solution_vector,
    uses_table,
)
from presentation.components.tableau_view import legend_html, render_tableau_html
from utils.formatting import FRACTION_MODE, format_number

METHOD_LABELS = {
    SolverMethod.GRAFICO: "Gráfico",
    SolverMethod.GRAN_M: "Gran M",
}

MODE_DIRECT = "Directa"
MODE_STEP_BY_STEP = "Paso a paso"
_MODES = (MODE_DIRECT, MODE_STEP_BY_STEP)
_MODE_KEY = "solve_mode"                 # clave del widget
_MODE_CHOICE_KEY = "solve_mode_choice"   # valor que persiste (espejo, ver _render_mode_selector)
_METHOD_KEY = "solve_method"                 # clave del widget
_METHOD_CHOICE_KEY = "solve_method_choice"   # espejo que sobrevive a cambiar de pestaña

# Render principal
# ================

def render_solve_tab() -> None:
    if not st.session_state.get("model_defined") or st.session_state.get("model") is None:
        st.warning(
            "Primero define y confirma un modelo en la pestaña **Definir Modelo**.",
            icon=":material/lock:",
        )
        return

    model: LPModel = st.session_state.model
    number_format = st.session_state.get("number_format", FRACTION_MODE)

    # Con pestañas perezosas este radio deja de dibujarse al visitar otra
    # pestaña y Streamlit borra su estado: se guarda aparte y se copia antes de crearlo.
    default_method = SolverMethod.GRAFICO if model.n_variables == 2 else SolverMethod.GRAN_M
    st.session_state[_METHOD_KEY] = st.session_state.get(_METHOD_CHOICE_KEY, default_method)
    method = st.radio(
        "Método de resolución",
        options=list(METHOD_LABELS),
        format_func=lambda m: METHOD_LABELS[m],
        horizontal=True,
        key=_METHOD_KEY,
        on_change=_remember_method,
    )
    
    # Aviso de n ≠ 2: aparece al seleccionar el método, no al resolver.
    graphical_not_applicable = (
        method == SolverMethod.GRAFICO and model.n_variables != 2
    )
    if graphical_not_applicable:
        st.warning(
            f"El método gráfico solo aplica con exactamente 2 variables de decisión "
            f"(tu modelo tiene {model.n_variables}). Selecciona **Gran M** para resolverlo.",
            icon=":material/block:",
        )

    mode = _render_mode_selector(method)

    if st.button(
        "Resolver",
        type="primary",
        icon=":material/play_arrow:",
        disabled=graphical_not_applicable,
    ):
        _solve_and_store(model, method)

    solution = _current_solution(model, method)
    if solution is None:
        if not graphical_not_applicable:
            st.info("Pulsa **Resolver** para ejecutar el método elegido.", icon=":material/info:")
        return

    if solution.graphical is not None:
        _render_graphical_result(solution, model, number_format)
    else:
        _render_simplex_result(solution, model, number_format, mode)


def _render_mode_selector(method: SolverMethod):
    """
    Selector Directa / Paso a paso (HU-15).

    Devuelve el modo elegido, o None con el método gráfico (que no tiene iteraciones y por eso no
    muestra el selector).

    Por qué hay dos claves (patrón "espejo"): Streamlit borra el valor de un widget cuando deja de
    dibujarse. Como este selector se oculta al elegir el método gráfico, al volver a Gran M el usuario
    perdería su elección. Por eso el valor se guarda aparte en solve_mode_choice (que Streamlit no
    borra) y se copia al widget justo antes de crearlo; el callback _remember_mode lo actualiza cuando
    el usuario cambia de opción. Por defecto: Paso a paso.
    """
    if method == SolverMethod.GRAFICO:
        return None
    choice = st.session_state.get(_MODE_CHOICE_KEY, MODE_STEP_BY_STEP)
    st.session_state[_MODE_KEY] = choice
    st.radio(
        "Modo de solución",
        options=_MODES,
        horizontal=True,
        key=_MODE_KEY,
        on_change=_remember_mode,
        help="Directa: solo el resultado. Paso a paso: forma estándar e iteraciones. "
             "Cambiar de modo no vuelve a resolver el modelo.",
    )
    return st.session_state[_MODE_KEY]

def _remember_method() -> None:
    st.session_state[_METHOD_CHOICE_KEY] = st.session_state[_METHOD_KEY]

def _remember_mode() -> None:
    """Callback del selector de modo: guarda la elección en la clave que persiste (ver arriba)."""
    st.session_state[_MODE_CHOICE_KEY] = st.session_state[_MODE_KEY]


# Estado
# ======
def _toast_solved(solution: Solution, method: SolverMethod) -> None:
    """Aviso al terminar de resolver; si no hay óptimo, lo dice con otro icono."""
    label = METHOD_LABELS[method]
    if solution.status == SolutionStatus.OPTIMA:
        st.toast(f"Modelo resuelto con {label}", icon=":material/task_alt:")
    else:
        st.toast(f"Resuelto con {label}: {solution.status.value}", icon=":material/warning:")
        
def _solve_and_store(model: LPModel, method: SolverMethod) -> None:
    """Ejecuta el caso de uso y guarda el resultado; los errores se muestran, no rompen la app."""
    try:
        with st.spinner("Resolviendo..."):
            solution = solve_lp(model, method)
    except (ValueError, NotImplementedError) as error:
        st.error(str(error), icon=":material/error:")
        return

    st.session_state.solutions[method] = solution
    st.session_state.current_step = 0
    st.session_state.results_invalidated = False
    _toast_solved(solution, method)


def _current_solution(model: LPModel, method: SolverMethod):
    """La solución guardada para el método elegido, solo si es del modelo vigente"""
    solution = st.session_state.get("solutions", {}).get(method)
    if solution is None:
        return None
    if solution.model_fingerprint != hash(model):
        return None
    return solution


# Resultados del método gráfico
# =============================

def _render_graphical_result(
    solution: Solution, model: LPModel, number_format: str
) -> None:
    """
    HU-04: estado, valores óptimos y notas, figura Plotly (escala 1:1), tabla de
    vértices (FEV / no factible, con Z) y holguras. No calcula geometría: todo sale de
    solution.graphical.
    """
    _render_status_banner(solution)

    if solution.status == SolutionStatus.OPTIMA:
        _render_optimal_values(solution, number_format)

    for note in solution.notes:
        st.markdown(f"- {note}")

    graphical = solution.graphical
    figure = build_graphical_figure(
        graphical,
        sense=model.sense,
        number_format=number_format,
        objective=model.objective,
    )
    st.plotly_chart(figure, width="stretch")
    caption = (
        "Escala 1:1 — una unidad de x₁ ocupa lo mismo que una unidad de x₂; "
        "la cuadrícula es cuadrada."
    )
    if graphical.isoprofit_segment is not None:
        caption += (
            " Mueve el deslizador para barrer la recta de Z: el óptimo es el último punto "
            "de la región que toca antes de salir."
        )
    st.caption(caption)

    st.subheader("Vértices")
    hidden = hidden_vertices_count(graphical)
    if hidden:
        st.caption(
            f"La tabla lista todas las intersecciones de rectas frontera; "
            f"la gráfica solo dibuja las que caen en la ventana de visualización "
            f"({hidden} quedan fuera)."
        )
    st.dataframe(
        build_vertices_rows(graphical, number_format),
        hide_index=True,
        width="stretch",
    )

    _render_slacks(solution, model, number_format)

# Resultados del Gran M
# ======================

def _render_simplex_result(
    solution: Solution, model: LPModel, number_format: str, mode
) -> None:
    """
    Resultado de Gran M (HU-15).

    - Paso a paso: aviso del estado, forma estándar, iteraciones (navegación + tableau + justificación)
      y la solución final.
    - Directa: aviso del estado y la solución final.
    Los dos modos terminan con la MISMA función _render_final_solution, así la solución final es
    idéntica en ambos. Cambiar de modo solo vuelve a dibujar: no vuelve a resolver.
    """
    _render_status_banner(solution)
    if mode == MODE_STEP_BY_STEP and solution.steps:
        _render_standard_form(solution.steps[0], model, number_format)
        _render_iterations(solution, model, number_format)
        st.subheader("Solución final")
    _render_final_solution(solution, model, number_format)


def _render_final_solution(solution: Solution, model: LPModel, number_format: str) -> None:
    """Valor de cada variable, Z y holgura o exceso; o el porqué si no hay óptimo."""
    if solution.status == SolutionStatus.OPTIMA:
        _render_optimal_values(solution, number_format)
        _render_slacks(solution, model, number_format)
    elif solution.steps:
        # El certificado del caso especial vive en la justificación del último paso (p. ej. "la artificial R2 sigue en la base con valor 3 > 0").
        with st.expander("¿Por qué? (último paso del método)"):
            st.markdown("\n".join(describe_pivot(
                solution.steps[-1], _minimize(model), number_format, solution.status)))
    for note in solution.notes:
        st.info(note, icon=":material/info:")


_MAX_VISIBLE_EQUATIONS = 8   # con más ecuaciones la forma estándar va en un expansor (decisión 14)


def _minimize(model: LPModel) -> bool:
    """True si el modelo es de minimización (cambia cómo se muestran Z y la fila 0)."""
    return model.sense == OptimizationSense.MINIMIZE


def _render_standard_form(first_step: Step, model: LPModel, number_format: str) -> None:
    """
    Forma estándar en viñetas con LaTeX (decisión 13): ecuaciones aumentadas, restricciones
    multiplicadas por −1 y fila 0 (inicial y preparada), solo con términos distintos de cero.
    El texto lo arma application/step_description.describe_standard_form.

    Con más de 8 ecuaciones va dentro de un expansor (plegado) para que no empuje las iteraciones muy
    abajo en la página; con 8 o menos se muestra en un recuadro.
    """
    st.subheader("Forma estándar")
    lines = "\n".join(describe_standard_form(first_step, _minimize(model), number_format))
    n_equations = model.n_constraints
    if n_equations > _MAX_VISIBLE_EQUATIONS:
        with st.expander(f"Ver las {n_equations} ecuaciones de la forma estándar"):
            st.markdown(lines)
    else:
        with st.container(border=True):
            st.markdown(lines)


def _render_iterations(solution: Solution, model: LPModel, number_format: str) -> None:
    """
    Sección "Iteraciones": los controles de navegación (HU-08) y, para la iteración elegida, su título,
    el tableau resaltado con la leyenda de colores y la justificación del pivote en viñetas (HU-09).
    """
    st.subheader("Iteraciones")
    index = render_navigator(len(solution.steps))   # iteración que eligió el usuario
    step = solution.steps[index]

    view = build_tableau_view(
        step,
        minimize=_minimize(model),
        number_format=number_format,
    )
    st.markdown(f"**{view.title}**")
    st.html(render_tableau_html(view) + legend_html())
    # Justificación en viñetas con LaTeX (decisión 13); el estado final solo se pasa en el último paso
    is_last = index == len(solution.steps) - 1
    bullets = describe_pivot(step, _minimize(model), number_format,
                             solution.status if is_last else None)
    st.info("\n".join(bullets), icon=":material/lightbulb:")

    # Notas propias de la iteración (degeneración, ciclado, óptimos múltiples...); la forma estándar ya se mostró arriba
    for note in step.notes:
        if note not in step.setup_notes:
            st.warning(note, icon=":material/info:")

def _render_status_banner(solution: Solution) -> None:
    if solution.status == SolutionStatus.OPTIMA:
        st.success(solution.message, icon=":material/check_circle:")
    elif solution.status == SolutionStatus.NO_FACTIBLE:
        st.error(solution.message, icon=":material/error:")
    else:
        st.warning(solution.message, icon=":material/warning:")

# Resultados compartidos (Gráfico y Gran M)
# =========================================


def _render_optimal_values(solution: Solution, number_format: str) -> None:
    with st.container(border=True, key="result_card"):
        cols = st.columns(2)
        cols[0].metric("Estado", solution.status.value)
        if solution.optimal_value is not None:
            cols[1].metric("Z*", format_number(solution.optimal_value, number_format))
        _render_vector(solution.values, number_format)
        if solution.alt_values:
            st.markdown("**Segundo vértice óptimo:**")
            _render_vector(solution.alt_values, number_format)
            st.info(
                "Hay infinitos óptimos sobre el segmento que los une: "
                r"$x = \lambda A + (1-\lambda)B$, con $0 \le \lambda \le 1$.",
                icon=":material/join:",
            )


def _render_vector(values, number_format: str) -> None:
    """
    Vector solución (HU-15): con 6 variables o menos, en LaTeX (cada variable es una fórmula aparte,
    así el texto salta de línea y no se corta); con más, una tabla de dos columnas (Variable, Valor).
    """
    if uses_table(values):
        st.dataframe(build_solution_rows(values, number_format), hide_index=True, width="stretch")
    else:
        st.markdown(latex_solution_vector(values, number_format))

def _render_slacks(
    solution: Solution, model: LPModel, number_format: str
) -> None:
    """Holgura o exceso de cada restricción en el óptimo; compartido por Gráfico y Gran M (HU-15)."""
    if solution.status != SolutionStatus.OPTIMA or not solution.slacks:
        return
    st.markdown("**Holgura o exceso de cada restricción**")
    # st.table y no st.dataframe: hace salto de línea, así "Expresión" nunca se corta con 20 variables
    st.table(build_slack_rows(model, solution, number_format), hide_index=True)
