"""
Pestaña "Exportar y guardar".

HU-13: descarga del procedimiento en PDF, generado en memoria (nunca en disco).
- Se elige qué resultado exportar (si se resolvió con más de un método) y, en Gran M, si el PDF lleva el paso a paso o solo el resultado. Los números siguen el selector Fracción/Decimal de la barra lateral.
- El PDF se genera AL PULSAR el botón (st.download_button acepta una función, que Streamlit ejecuta en un hilo aparte), así un 20×20 no hace lenta la página en cada interacción.
- Si la solución es óptima, el PDF agrega el análisis de sensibilidad (HU-11/12); se reutiliza el de la pestaña Sensibilidad si ya se calculó.
- Caché en `st.session_state.pdf_cache` con la clave (huella del modelo, método, modo, formato); `invalidate_results` la vacía cuando cambia el modelo (HU-05).

HU-14: descarga la formulación del problema en JSON, generado en memoria
- Se genera exactamente como esta escrita en el formulario inicial, solo disponible si el modelo está confirmado
"""
import streamlit as st

from application.pdf.document import document_file_name
from application.pdf.math_layout import math_available
from application.use_cases.export_pdf import export_pdf, pdf_cache_key
from application.use_cases.save_load_json import export_model_json
from domain.solver.solution import SolutionStatus
from presentation.tabs.solve_tab import METHOD_LABELS, MODE_DIRECT, MODE_STEP_BY_STEP
from utils.formatting import FRACTION_MODE

_CONTENT_OPTIONS = (MODE_STEP_BY_STEP, MODE_DIRECT)


def render_export_tab() -> None:
    st.header("Exportar y guardar")
    _render_pdf_section()
    st.divider()
    _render_json_section()


def _current_solutions() -> dict:
    """Soluciones del modelo vigente (las desactualizadas no se exportan, HU-05)."""
    state = st.session_state
    model = state.get("model")
    if model is None:
        return {}
    return {method: solution for method, solution in (state.get("solutions") or {}).items()
            if solution.model_fingerprint == hash(model)}


def _render_pdf_section() -> None:
    st.subheader("Procedimiento en PDF")
    solutions = _current_solutions()
    if not solutions:
        st.info("Resuelve el modelo en la pestaña **Resolver** para poder exportar el procedimiento.",
                icon=":material/info:")
        return

    methods = list(solutions)
    if len(methods) > 1:
        method = st.radio("Resultado a exportar", methods, horizontal=True, key="export_method",
                          format_func=lambda m: METHOD_LABELS.get(m, m.name))
    else:
        method = methods[0]
    solution = solutions[method]
    label = METHOD_LABELS.get(method, method.name)

    mode = None
    if solution.graphical is None:
        preferred = st.session_state.get("solve_mode_choice", MODE_STEP_BY_STEP)
        mode = st.radio(
            "Contenido", _CONTENT_OPTIONS, horizontal=True, key="export_mode",
            index=_CONTENT_OPTIONS.index(preferred) if preferred in _CONTENT_OPTIONS else 0,
            format_func=lambda m: ("Paso a paso: forma estándar e iteraciones"
                                   if m == MODE_STEP_BY_STEP else "Directa: solo el resultado"),
        )

    number_format = st.session_state.get("number_format", FRACTION_MODE)
    included = ["el modelo"]
    if solution.graphical is not None:
        included += ["la figura del método gráfico", "la tabla de vértices"]
    elif mode == MODE_STEP_BY_STEP:
        included += ["la forma estándar", "cada iteración con su tableau y su justificación"]
    included += ["la solución final con la holgura o el exceso de cada restricción"]
    if solution.status == SolutionStatus.OPTIMA:
        included += ["el análisis de sensibilidad"]
    st.caption(f"Incluye {', '.join(included[:-1])} y {included[-1]}. Números en formato "
               f"**{number_format}** (se cambia en la barra lateral).")

    if not math_available():
        st.warning("matplotlib no está instalado: el PDF saldrá con las fórmulas en texto plano y "
                   "sin la figura del método gráfico. Instálalo con `pip install -r requirements.txt`.",
                   icon=":material/warning:")

    model = st.session_state.model
    sensitivity = st.session_state.get("sensitivity")   # None: export_pdf la calcula al generar
    cache = st.session_state.setdefault("pdf_cache", {})
    key = pdf_cache_key(solution, method.name, mode, number_format)

    def build() -> bytes:
        # Corre en un hilo aparte al pulsar el botón: no usa comandos de Streamlit, solo datos ya capturados
        if key not in cache:
            cache[key] = export_pdf(model, solution, method_label=label, mode=mode,
                                    number_format=number_format, sensitivity=sensitivity).data
        return cache[key]

    st.download_button(
        "Descargar PDF", data=build, file_name=document_file_name(label, mode),
        mime="application/pdf", icon=":material/picture_as_pdf:", type="primary",
        on_click="ignore", key="download_pdf",
    )
    st.caption("Se genera al pulsar el botón; con un modelo de 20×20 puede tardar unos segundos.")

def _render_json_section() -> None:
    st.subheader("Guardar problema (JSON)")
    model = st.session_state.get("model")
    if not st.session_state.get("model_defined") or model is None:
        st.info("Confirma un modelo en la pestaña Definir Modelo para poder guardarlo.", icon=":material/info:")
        return
    
    export_model = export_model_json(model)
    
    st.download_button(
        "Guardar problema (JSON)", data=export_model.data, file_name=export_model.file_name,
        mime="application/json", icon=":material/save:", key="dowload_json", on_click="ignore"
    )
    st.caption("Los coeficientes se guardan como texto exacto (p. ej. \"3/2\"). "
               "El archivo se genera en memoria al presionar el botón.")
