"""Pestaña Sensibilidad — stub hasta que Daniel implemente HU-11/12."""
import streamlit as st


def render_sensitivity_tab() -> None:
    st.header("Sensibilidad")
    if not st.session_state.solutions:
        st.caption("Resuelve el modelo para poder analizar su sensibilidad.")
    st.info(
        "Disponible cuando se implementen HU-11 y HU-12.",
        icon=":material/construction:",
    )