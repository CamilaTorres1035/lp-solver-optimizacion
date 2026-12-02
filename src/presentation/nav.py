"""
Navegación entre pestañas y confirmación del modelo.

Los callbacks de Streamlit (on_click) se ejecutan ANTES del rerun, por eso aquí no se
pinta nada (st.error, st.success...): solo se modifica st.session_state.
"""
import streamlit as st

from application.use_cases.invalidate_results import invalidate_results
from application.use_cases.validate_model import validate_model

TAB_MODELO = ":material/edit_note: Definir Modelo"
TAB_RESOLVER = ":material/play_arrow: Resolver"
TAB_SENSIBILIDAD = ":material/query_stats: Sensibilidad"
TAB_EXPORTAR = ":material/download: Exportar"

TAB_KEY = "seccion_activa"   # key del st.tabs de app.py


def go_to_tab(label: str) -> None:
    """Callback: cambia la pestaña activa."""
    st.session_state[TAB_KEY] = label


def confirm_model_from_draft() -> bool:
    """Valida el borrador y, si es válido, lo guarda como modelo confirmado."""
    form = st.session_state.get("model_form")
    if form is None:
        return False
    model, errors = validate_model(form)
    if errors or model is None:
        return False
    invalidate_results(st.session_state)
    st.session_state.model = model
    st.session_state.model_defined = True
    st.session_state.model_fingerprint = hash(model)
    return True


def confirm_and_open_solver() -> None:
    """Callback: confirma el modelo y lleva al usuario a la pestaña Resolver."""
    if confirm_model_from_draft():
        go_to_tab(TAB_RESOLVER)