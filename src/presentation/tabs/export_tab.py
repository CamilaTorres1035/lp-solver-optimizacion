"""Pestaña Exportar — stub hasta que se implementen HU-13/14."""
import streamlit as st


def render_export_tab() -> None:
    st.header("Exportar")
    if not st.session_state.solutions:
        st.caption("Resuelve el modelo para poder exportar los resultados.")
    st.info(
        "Disponible cuando se implementen HU-13 y HU-14.",
        icon=":material/construction:",
    )