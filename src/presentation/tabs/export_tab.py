"""
Pestaña "Exportar y guardar".

HU-13: descargar el procedimiento en PDF, generado en memoria (nunca se guarda en el disco).

Qué ve el usuario:
- Si todavía no resolvió el modelo: un aviso para que lo resuelva primero.
- Si lo resolvió con los dos métodos: un selector para elegir cuál exportar.
- En Gran M: un selector de contenido, Paso a paso o Directa (empieza con el modo que usó en Resolver).
  En el método gráfico no hay selector: el PDF lleva la figura.
- Un texto que dice qué incluye el PDF y el botón "Descargar PDF".
Los números siguen el selector Fracción/Decimal de la barra lateral.

Decisiones:
- El PDF se genera AL PULSAR el botón, no cada vez que se dibuja la página. st.download_button acepta
  una función en lugar de los datos, y Streamlit la ejecuta solo al hacer clic, en un hilo aparte.
  Así un 20×20 no vuelve lenta la página en cada interacción.
- Si la solución es óptima, el PDF agrega el análisis de sensibilidad (HU-11/12); se reutiliza el de la
  pestaña Sensibilidad si ya se calculó.
- Caché: st.session_state.pdf_cache guarda los PDF ya generados con la clave (huella del modelo,
  método, modo, formato). Si se pide el mismo PDF otra vez, no se regenera. invalidate_results la
  vacía cuando cambia el modelo (HU-05).

HU-14: descarga el modelo confirmado en JSON canónico (fracciones exactas), generado en memoria; disponible aunque no se haya resuelto.
"""
import streamlit as st

from application.pdf.document import document_file_name
from application.pdf.math_layout import math_available
from application.use_cases.export_pdf import export_pdf, pdf_cache_key
from application.use_cases.save_load_json import export_model_json
from domain.solver.solution import SolutionStatus
from presentation.tabs.solve_tab import METHOD_LABELS, MODE_DIRECT, MODE_STEP_BY_STEP
from utils.formatting import FRACTION_MODE

_CONTENT_OPTIONS = (MODE_STEP_BY_STEP, MODE_DIRECT)   # opciones del selector "Contenido"

def _toast_download(file_name: str) -> None:
    """Callback de los botones de descarga: avisa que la descarga empezó."""
    st.toast(f"Descarga iniciada: {file_name}", icon=":material/download_done:")

def render_export_tab() -> None:
    """Dibuja la pestaña completa: la sección del PDF y la de JSON."""
    _render_pdf_section()
    st.divider()
    _render_json_section()


def _current_solutions() -> dict:
    """
    Soluciones del modelo actual, como {método: solución}.

    Una solución guarda la huella (hash) del modelo con el que se calculó. Si el usuario cambió el
    modelo después, la huella ya no coincide y esa solución está desactualizada: no se ofrece para
    exportar (HU-05).
    """
    state = st.session_state
    model = state.get("model")
    if model is None:
        return {}
    return {method: solution for method, solution in (state.get("solutions") or {}).items()
            if solution.model_fingerprint == hash(model)}


def _render_pdf_section() -> None:
    """Sección "Procedimiento en PDF": selectores, descripción, avisos y botón de descarga."""
    st.subheader("Procedimiento en PDF")
    solutions = _current_solutions()
    if not solutions:
        st.info("Resuelve el modelo en la pestaña **Resolver** para poder exportar el procedimiento.",
                icon=":material/info:")
        return

    # 1. Qué resultado exportar (solo se pregunta si hay más de uno)
    methods = list(solutions)
    if len(methods) > 1:
        method = st.radio("Resultado a exportar", methods, horizontal=True, key="export_method",
                          format_func=lambda m: METHOD_LABELS.get(m, m.name))
    else:
        method = methods[0]
    solution = solutions[method]
    label = METHOD_LABELS.get(method, method.name)

    # 2. Contenido (solo en Gran M). Arranca con el modo que el usuario eligió en Resolver
    mode = None
    if solution.graphical is None:
        preferred = st.session_state.get("solve_mode_choice", MODE_STEP_BY_STEP)
        mode = st.radio(
            "Contenido", _CONTENT_OPTIONS, horizontal=True, key="export_mode",
            index=_CONTENT_OPTIONS.index(preferred) if preferred in _CONTENT_OPTIONS else 0,
            format_func=lambda m: ("Paso a paso: forma estándar e iteraciones"
                                   if m == MODE_STEP_BY_STEP else "Directa: solo el resultado"),
        )

    # 3. Texto que dice qué incluye el PDF, según el método, el modo y el estado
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

    # 4. Botón de descarga. Todo lo que necesita build() se toma AQUÍ, en el hilo de la página,
    # porque build() corre después en otro hilo donde no se debe usar st.session_state
    model = st.session_state.model
    sensitivity = st.session_state.get("sensitivity")   # None: export_pdf la calcula al generar
    cache = st.session_state.setdefault("pdf_cache", {})
    key = pdf_cache_key(solution, method.name, mode, number_format)

    def build() -> bytes:
        """
        Genera el PDF (o lo toma de la caché) y devuelve sus bytes.

        Streamlit la ejecuta en un hilo aparte al pulsar el botón, por eso no usa comandos de Streamlit:
        solo los datos que se tomaron arriba (model, solution, cache...). Es una "clausura": recuerda
        esas variables aunque se ejecute después.
        """
        if key not in cache:
            cache[key] = export_pdf(model, solution, method_label=label, mode=mode,
                                    number_format=number_format, sensitivity=sensitivity).data
        return cache[key]

    # data=build (la función, sin llamarla): Streamlit la ejecuta solo al hacer clic.
    # on_click=_toast_download: avisa con un toast (la página se vuelve a ejecutar tras la
    # descarga, pero el PDF no se regenera gracias a pdf_cache).
    pdf_name = document_file_name(label, mode)
    st.download_button(
        "Descargar PDF", data=build, file_name=pdf_name,
        mime="application/pdf", icon=":material/picture_as_pdf:", type="primary",
        on_click=_toast_download, args=(pdf_name,), key="download_pdf",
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
        mime="application/json", icon=":material/save:", key="download_json",
        on_click=_toast_download, args=(export_model.file_name,),
    )
    st.caption("Los coeficientes se guardan como texto exacto (p. ej. \"3/2\"). "
               "El archivo se genera en memoria; nada se escribe en el servidor.")
