"""
Punto de entrada de la aplicación (Solver de Programación Lineal).

Streamlit vuelve a ejecutar ESTE archivo completo, de arriba hacia abajo,
cada vez que el usuario interactúa con un widget (escribe, pulsa un botón,
cambia de opción...). Por eso el archivo está organizado así:

1. Configuración y estado    -> se ejecuta en cada rerun, pero solo inicializa
                                lo que todavía no existe en st.session_state.
2. Barra lateral             -> configuración global (formato de números),
                                panel de estado y reinicio de sesión.
3. Pestañas                  -> cada pestaña pinta su contenido. La de
                                "Definir Modelo" delega en model_tab.py.
4. Panel de estado -> se pinta DESPUÉS de las pestañas, aunque
                                visualmente esté en la barra lateral (ver
                                `status_slot`). Así refleja los cambios que
                                las pestañas hicieron en esta misma ejecución.

Estado compartido (st.session_state)
- model_defined : bool, True si hay un modelo confirmado y listo para resolver.
- model         : el modelo confirmado (objeto de dominio), o None.
- solutions     : dict {SolverMethod: Solution} con lo resuelto por cada método.
- current_step  : índice de iteración para la navegación paso a paso (HU-08).
- number_format : "Fracción" | "Decimal"; lo leen los helpers de formato.

"""
import sys
import os
import streamlit as st

# 1. Agregar la carpeta src al path para imports limpios
current_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.abspath(os.path.join(current_dir, '..'))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from application.use_cases.invalidate_results import (
    discard_stale_results,
    invalidate_results,
)
from presentation.nav import (
    TAB_EXPORTAR, TAB_KEY, TAB_MODELO, TAB_RESOLVER, TAB_SENSIBILIDAD,
    confirm_and_open_solver, go_to_tab,
)
# Pestañas
from presentation.tabs.model_tab import render_model_tab  # HU-01
from presentation.tabs.solve_tab import render_solve_tab  # HU-04
from presentation.tabs.sensitivity_tab import render_sensitivity_tab
from presentation.tabs.export_tab import render_export_tab

# 2. Configuración de la página
#    set_page_config debe ser la PRIMERA llamada de Streamlit del script
st.set_page_config(
    page_title="Solver PL",
    page_icon=":material/calculate:",
    layout="wide",
    initial_sidebar_state="expanded",
)
# Si aun así una fórmula es más ancha que la pantalla, que se desplace en vez de cortarse.
st.markdown(
    """
<style>
.katex-display { overflow-x: auto; overflow-y: hidden; }
[data-testid="stMarkdownContainer"] { overflow-x: auto; overflow-y: hidden; }
</style>
""",
    unsafe_allow_html=True,
)

# 3. Inicialización de Session State (HU-05)
#    El patrón "if not in" evita sobrescribir el valor en cada rerun.
if "model_defined" not in st.session_state:
    st.session_state.model_defined = False
if "solutions" not in st.session_state:
    st.session_state.solutions = {}
if "current_step" not in st.session_state:
    st.session_state.current_step = 0
if "sensitivity" not in st.session_state:
    st.session_state.sensitivity = None

discard_stale_results(st.session_state)

# 4. Layout de Pestañas
st.title(":material/calculate: Solver de Programación Lineal")
st.caption("Define tu modelo, resuélvelo paso a paso con el método simplex y analiza la sensibilidad.")
st.markdown("---")

import streamlit.components.v1 as components

components.html("""
<script>
const doc = window.parent.document;
if (!doc.__enterNext) {
  doc.__enterNext = true;
  doc.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing) return;
    const el = e.target;
    if (el.tagName !== 'INPUT') return;
    if (!el.closest('[data-testid="stTextInput"], [data-testid="stNumberInput"]')) return;
    const scope = el.closest('[data-testid="stMain"]') || doc;
    const fields = [...scope.querySelectorAll(
      '[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input')]
      .filter(i => !i.disabled && i.offsetParent !== null);
    const next = fields[fields.indexOf(el) + 1];
    if (next) setTimeout(() => { next.focus(); next.select(); }, 150);
  }, true);
}
</script>
""", height=0)

# --- Barra lateral ---
if "number_format" not in st.session_state:
    st.session_state.number_format = "Fracción"
# El radio escribe directamente en st.session_state.number_format (key); model_tab y los componentes de resultados lo leen de ahí.
st.sidebar.radio(
    "Mostrar números como:",
    ["Fracción", "Decimal"],
    horizontal=True,
    key="number_format",
    help="Afecta a la vista previa del modelo y a los resultados.",
)

st.sidebar.divider()
st.sidebar.subheader("Estado del modelo")
# Contenedor reservado: ocupa este lugar en la barra lateral, pero su contenido se escribe más abajo, tras ejecutar las pestañas
status_slot = st.sidebar.container()

st.sidebar.divider()
# El popover pide confirmación antes de borrar todo el session_state
with st.sidebar.popover("Reiniciar sesión", icon=":material/restart_alt:", use_container_width=True):
    st.markdown("Se perderán el modelo, la solución y toda la configuración.")
    if st.button("Sí, reiniciar todo", type="primary", icon=":material/delete_forever:", use_container_width=True):
        invalidate_results(st.session_state)  # misma función que usa la edición (HU-05)
        st.session_state.clear()              # borrador, configuración y widgets
        st.rerun()

# --- Pestañas ---
# Decisión 14: solo se ejecuta la pestaña activa (T6). Con on_change="rerun", `.open` indica cuál está seleccionada; el formulario de ~440 campos ya no se rehace en cada clic de navegación.
# Se fija UNA sola vez: con modelo confirmado abre en Resolver, si no en Definir Modelo. No se recalcula en cada rerun para no sacar al usuario de la pestaña en la que trabaja.
if TAB_KEY not in st.session_state:
    st.session_state[TAB_KEY] = (
        TAB_RESOLVER if st.session_state.get("model_defined") else TAB_MODELO
    )

tab1, tab2, tab3, tab4 = st.tabs(
    [TAB_MODELO, TAB_RESOLVER, TAB_SENSIBILIDAD, TAB_EXPORTAR],
    key=TAB_KEY,
    on_change="rerun",
)

if tab1.open:
    with tab1:
        st.header("Definir Modelo")
        render_model_tab()

if tab2.open:
    with tab2:
        st.header("Resolver")
        render_solve_tab()

if tab3.open:
    with tab3:
        st.header("Sensibilidad")
        render_sensitivity_tab()

if tab4.open:
    with tab4:
        st.header("Exportar")
        render_export_tab()

# --- Panel de estado (se escribe al final, ver `status_slot`) ---
with status_slot:
    if st.session_state.model_defined and st.session_state.get("model") is not None:
        sidebar_model = st.session_state.model
        st.success("Modelo confirmado", icon=":material/check_circle:")
        side_col1, side_col2 = st.columns(2)
        side_col1.metric("Variables", sidebar_model.n_variables)
        side_col2.metric("Restricciones", sidebar_model.n_constraints)
    else:
        st.warning("Sin modelo confirmado", icon=":material/pending:")
        st.caption("Defínelo y confírmalo en la pestaña **Definir Modelo**.")

    if st.session_state.solutions:
        st.success("Modelo resuelto", icon=":material/task_alt:")
    
    if st.session_state.get("results_invalidated") and not st.session_state.solutions:
        st.info("Cambiaste el modelo: debes resolver nuevamente.", icon=":material/refresh:")
    
    # Acciones siempre visibles (la barra lateral no se desplaza con la página)
    active_tab = st.session_state.get(TAB_KEY)
    if st.session_state.model_defined:
        if st.session_state.solutions and active_tab != TAB_SENSIBILIDAD:
            st.button("Ver sensibilidad", icon=":material/query_stats:",
                      key="goto_sens_sidebar", use_container_width=True,
                      on_click=go_to_tab, args=(TAB_SENSIBILIDAD,))
        elif active_tab != TAB_RESOLVER:
            st.button("Ir a Resolver", icon=":material/play_arrow:", type="primary",
                      key="goto_solve_sidebar", use_container_width=True,
                      on_click=go_to_tab, args=(TAB_RESOLVER,))
    elif st.session_state.get("form_valid"):
        st.button("Confirmar e ir a resolver", icon=":material/check:", type="primary",
                  key="confirm_model_sidebar", use_container_width=True,
                  on_click=confirm_and_open_solver)