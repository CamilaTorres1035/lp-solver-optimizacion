import streamlit as st

from application.use_cases.analyze_sensitivity import analyze_sensitivity
from domain.model.enums import Relation
from domain.solver.solution import SolutionStatus
from utils.formatting import format_number

"""Pestaña Sensibilidad """

def _limit(value, is_lower, number_format):
    if value is None:
        return "-∞" if is_lower else "+∞"
    return format_number(value, number_format)


def _show_interpretations(title, rows):
    texts = [row.interpretation for row in rows]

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

    st.subheader("Variables")
    st.dataframe(
        [
            {
                "Variable": row.name,
                "Valor Final": format_number(row.final_value, number_format),
                "Costo Reducido": format_number(row.reduced_cost, number_format),
                "Coeficiente Objetivo": format_number(
                    row.objective_coefficient, number_format
                ),
                "Límite Inferior": _limit(row.lower_limit, True, number_format),
                "Límite Superior": _limit(row.upper_limit, False, number_format),
            }
            for row in report.variables
        ],
        hide_index=True,
        width="stretch",
        height=320,
    )
    _show_interpretations("Interpretaciones de variables", report.variables)

    st.subheader("Restricciones")
    st.dataframe(
        [
            {
                "Restricción": row.name,
                "Valor Final": format_number(row.final_value, number_format),
                "Precio Sombra": format_number(row.shadow_price, number_format),
                "Lado Derecho": format_number(row.rhs, number_format),
                "Límite Inferior": _limit(row.lower_limit, True, number_format),
                "Límite Superior": _limit(row.upper_limit, False, number_format),
            }
            for row in report.constraints
        ],
        hide_index=True,
        width="stretch",
        height=320,
    )

    active = []
    inactive = []
    for row, constraint in zip(report.constraints, model.constraints):
        if row.is_active:
            active.append(row.name)
        else:
            if constraint.relation == Relation.LESS_EQUAL:
                margin = constraint.rhs - row.final_value
                label = "holgura"
            else:
                margin = row.final_value - constraint.rhs
                label = "exceso"
            inactive.append(
                f"{row.name} ({label}: {format_number(margin, number_format)})"
            )

    st.markdown(f"**Activas:** {', '.join(active) or 'ninguna'}")
    st.markdown(f"**Inactivas:** {', '.join(inactive) or 'ninguna'}")
    _show_interpretations("Interpretaciones de restricciones", report.constraints)

    st.subheader("Síntesis de efectos")
    st.caption("Efectos de cambiar un parámetro, siempre dentro de su rango.")

    st.dataframe(
        [
            {
                "Cambio en": "cⱼ de una VNB",
                "Base (VB)": "Permanece",
                "Solución (X*)": "Permanece",
                "FO (Z*)": "Permanece",
            },
            {
                "Cambio en": "cⱼ de una VB",
                "Base (VB)": "Permanece",
                "Solución (X*)": "Permanece",
                "FO (Z*)": "Cambia",
            },
            {
                "Cambio en": "bᵢ (recurso o requerimiento)",
                "Base (VB)": "Permanece",
                "Solución (X*)": "Cambia",
                "FO (Z*)": "Cambia",
            },
        ],
        hide_index=True,
        width="stretch",
    )

    for note in report.notes:
        st.info(note)

    st.caption(
        "Los precios sombra son válidos dentro del rango del lado derecho; "
        "fuera del rango se debe resolver nuevamente."
    )