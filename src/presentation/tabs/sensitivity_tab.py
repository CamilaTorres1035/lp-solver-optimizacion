"""Pestaña Sensibilidad."""
import streamlit as st

from application.sensitivity_tables import (
    EFFECTS_ROWS,
    active_summary,
    constraint_rows,
    interpretations,
    variable_rows,
)
from application.use_cases.analyze_sensitivity import analyze_sensitivity
from domain.solver.solution import SolutionStatus

_ROW_PX = 35          # alto aproximado de una fila (y del encabezado) en st.dataframe
_MAX_TABLE_PX = 320


def _table_height(n_rows: int) -> int:
    """Alto ajustado al contenido: sin espacio vacío, con tope para modelos grandes."""
    return min(_ROW_PX * (n_rows + 1) + 3, _MAX_TABLE_PX)


def _show_interpretations(title: str, texts: list[str]) -> None:
    if len(texts) > 8:
        with st.expander(title):
            for text in texts:
                st.markdown(f"- {text}")
    else:
        for text in texts:
            st.markdown(f"- {text}")


def render_sensitivity_tab() -> None:
    st.header("Sensibilidad")
    st.caption(
        "Cómo leer los rangos: el de una variable es el intervalo en que puede cambiar su "
        "coeficiente sin que cambie la solución óptima. El de una restricción es el intervalo "
        "de su lado derecho donde el precio sombra sigue siendo válido. Fuera de él, resuelve de nuevo."
    )

    model = st.session_state.get("model")
    solutions = st.session_state.get("solutions", {})

    if model is None or not solutions:
        st.info("Resuelve el modelo para consultar su sensibilidad.")
        return

    if not any(s.status == SolutionStatus.OPTIMA for s in solutions.values()):
        st.info("El modelo no tiene una solución óptima.")
        return

    if st.session_state.sensitivity is None:
        try:
            st.session_state.sensitivity = analyze_sensitivity(model)
        except ValueError as error:
            st.info(str(error))
            return

    report = st.session_state.sensitivity
    number_format = st.session_state.get("number_format", "Fracción")
    var_texts, constraint_texts = interpretations(report, model, number_format)

    st.subheader("Variables")
    st.dataframe(
        variable_rows(report, number_format),
        hide_index=True,
        width="stretch",
        height=_table_height(len(report.variables)),
    )
    _show_interpretations("Interpretaciones de variables", var_texts)

    st.subheader("Restricciones")
    st.dataframe(
        constraint_rows(report, number_format),
        hide_index=True,
        width="stretch",
        height=_table_height(len(report.constraints)),
    )

    active, inactive = active_summary(report, model, number_format)
    st.markdown(f"**Activas:** {', '.join(active) or 'ninguna'}")
    st.markdown(f"**Inactivas:** {', '.join(inactive) or 'ninguna'}")
    _show_interpretations("Interpretaciones de restricciones", constraint_texts)

    st.subheader("Síntesis de efectos")
    st.caption("Efectos de cambiar un parámetro, siempre dentro de su rango.")
    st.dataframe(
        list(EFFECTS_ROWS),
        hide_index=True,
        width="stretch",
        height=_table_height(len(EFFECTS_ROWS)),
    )

    for note in report.notes:
        st.info(note)

    st.caption(
        "Los precios sombra son válidos dentro del rango del lado derecho; "
        "fuera del rango se debe resolver nuevamente."
    )