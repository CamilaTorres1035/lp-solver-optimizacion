"""
Pestaña "Definir Modelo" — HU-01.

el formulario sigue este ciclo en CADA ejecución:

    1. LEER     -> se sincroniza el borrador con los valores de los widgets (st.session_state)
    2. COMPARAR -> si algo cambió, se actualiza el borrador y se invalida el modelo confirmado
    3. PINTAR   -> se dibujan widgets y vistas previas con el borrador ya actualizado
    4. VALIDAR  -> validate_model() decide si se muestra el botón de confirmar o la lista de errores

- st.session_state.model_form : borrador editable. Guarda TEXTO crudo (lo que el usuario escribe, p. ej. "3/2" o "1,5"), nunca números ya convertidos.
- st.session_state.model: modelo de dominio ya validado. Solo existe tras pulsar "Confirmar modelo". Cualquier edición posterior lo invalida (ver _invalidate_results) para que no se resuelva un modelo desactualizado
- `form_version`: Streamlit recuerda el valor de un widget por su `key`; el argumento `value=` solo se usa la PRIMERA vez que esa key aparece. Cuando cambia el número de variables hay que reconstruir todos los campos con valores nuevos, así que todas las keys incluyen `form_version`. Al incrementarlo, Streamlit trata los widgets como nuevos y respeta los valores del borrador

Estructura del archivo
- Helpers de formato          : convierten texto a vista previa en LaTeX
- Render principal            : render_model_tab(), la función pública
- Render de restricciones     : una "tarjeta" por restricción
- Helpers de estado           : inicializar, redimensionar, confirmar, invalidar
"""
import streamlit as st

from application.use_cases.invalidate_results import invalidate_results
from application.use_cases.validate_model import parse_fraction, validate_model
from application.use_cases.save_load_json import load_model_json
from utils.examples import LARGE_EXAMPLES, PUBLIC_EXAMPLES, get_example, list_all_examples
from utils.formatting import FRACTION_MODE, latex_constraint, latex_objective, subscript

# Helpers de formato
# ==================

_PUBLIC_KEYS = frozenset(example.key for example in PUBLIC_EXAMPLES)
_LARGE_KEYS = frozenset(example.key for example in LARGE_EXAMPLES)

def _example_label(key: str) -> str:
    """Etiqueta del selector con el grupo al que pertenece el ejemplo."""
    if not key: return "- Selecciona un ejemplo -"
    if key in _PUBLIC_KEYS: group = "Clásicos"
    elif key in _LARGE_KEYS: group = "Grandes"
    else: group = "Rúbrica"
    return f"{group} · {get_example(key).name}"

def chunk_indices(n: int, size: int = 6) -> list:
    """Índices en bloques de `size`. chunk_indices(20) -> [range(0,6), range(6,12), range(12,18), range(18,20)]
        Facilita la separación de variables en bloques de 6 por linea al tener modelos más grandes
    """
    return [range(i, min(i + size, n)) for i in range(0, n, size)]

def _parse_or_none(text: str):
    """
    Convierte el texto de un campo a Fraction con el MISMO parser que valida el
    modelo (parse_fraction), así la vista previa y la validación nunca discrepan:
    acepta coma o punto decimal ("1,5" y "1.5") y fracciones ("3/2").
    Devuelve None si está vacío o es inválido (la vista previa muestra "?").
    Solo afecta a la VISTA PREVIA: el borrador sigue guardando el texto original.
    """
    try:
        return parse_fraction(text)
    except ValueError:
        return None


def _number_format() -> str:
    """Formato elegido en la barra lateral ("Fracción" o "Decimal"); Fracción si aún no se ha elegido."""
    return st.session_state.get("number_format", FRACTION_MODE)


def _latex_objective_preview(sense: str, objective: list[str]) -> str:
    """
    Función objetivo en LaTeX (decisión 12): '\\text{Max } Z = 3x_{1} + 5x_{2}'.
    Sin términos en cero ni coeficientes 1, y respeta Fracción/Decimal.
    """
    return latex_objective(sense, [_parse_or_none(c) for c in objective], _number_format())


def _latex_constraint_preview(row: dict, n_variables: int) -> str:
    """
    Restricción en LaTeX: 'x_{1} + 2x_{2} \\le 4' (antes '1·x₁ + 0·x₂ ≤ 4').
    `row` usa las claves "x1".."xN" (coeficientes), "rel" y "rhs".
    """
    coefficients = [_parse_or_none(row.get(f"x{i + 1}", "")) for i in range(n_variables)]
    return latex_constraint(
        coefficients, row.get("rel", "<="), _parse_or_none(row.get("rhs", "")), _number_format()
    )

# Nueva función try_build_model compatible con HU-02
def _try_build_model(form: dict) -> tuple[bool, str, list[str]]:
    """Valida el borrador y devuelve el resultado en el formato de la interfaz."""
    model, errors = validate_model(form)

    if errors:
        return False, "Modelo con errores ✗", errors

    if model is None:
        return False, "No se pudo construir el modelo ✗", [
            "La validación no devolvió un modelo ni errores."
        ]

    return True, "Modelo válido ✓", []

_MAX_JSON_BYTES = 200_000   # un 20×20 pesa ~8 KB; defensa contra archivos absurdos

def _process_json_upload(uploaded) -> None:
    """Carga el JSON al borrador. Mismo flujo que cargar un ejemplo (HU-03/HU-05)"""
    if uploaded.size > _MAX_JSON_BYTES:
        st.error("El archivo supera 200 KB; no parece un problema de esta aplicación.",
                 icon=":material/error:")
        return
    form, errors = load_model_json(uploaded.getvalue())
    if errors:
        with st.container(border=True):
            st.error("Archivo inválido: no se modificó tu modelo.", icon=":material/error:")
            for error in errors:
                st.markdown(f"- {error}")
        return
    st.session_state.model_form = form
    st.session_state["json_loaded_toast"] = uploaded.name   # feedback tras el rerun
    st.session_state.form_version += 1   # resetea el uploader (mismo truco que los ejemplos)
    _invalidate_results()
    st.rerun()

# Render principal
# ================

def render_model_tab() -> None:
    """
    Renderiza el formulario dinámico de definición del modelo

    Orden de la pantalla:
    - carga de ejemplos 
    - tamaño
    - función objetivo
    - restricciones
    - validación/confirmación
    """
    _ensure_form_state()
    if name := st.session_state.pop("json_loaded_toast", None):
        st.toast(f"Problema cargado desde {name}", icon=":material/upload_file:")

    form = st.session_state.model_form
    version = st.session_state.form_version
    
    st.subheader("Cargar ejemplo")
    example_keys = [""] + [ex.key for ex in list_all_examples()]
    selected_key = st.selectbox(
        "Selecciona un problema para cargar",
        options=example_keys,
        format_func=_example_label,
        key=f"example_selector_{version}",
    )
    
    if selected_key:
        example = get_example(selected_key)
        st.info(f"**{example.name}**: {example.description}", icon=":material/info:")
    
    col_load, _ = st.columns([1, 3])
    with col_load:
        if st.button("Cargar ejemplo", disabled=not selected_key, icon=":material/content_paste_go:"):
            _load_example(selected_key)
            st.session_state.form_version += 1 # Fuerza regeneración de keys de widgets
            _invalidate_results() # Invalida cualquier modelo confirmado previo
            st.rerun()
    
    st.divider()
    
    _JSON_EXAMPLE = """{
      "sentido": "max",
      "objetivo": ["3", "5"],
      "restricciones": [
        {"coef": ["1", "0"], "rel": "<=", "rhs": "4"},
        {"coef": ["0", "2"], "rel": ">=", "rhs": "12"}
      ]
    }"""
    
    st.subheader("Cargar problema (JSON)")
    uploaded = st.file_uploader(
        "Cargar problema desde JSON", type=["json"], accept_multiple_files=False,
        key=f"json_uploader_{version}",
        help="Formato del solver: sentido, objetivo y restricciones, con números como texto. "
             "Se aceptan >=, ≥, ge, ==, coma decimal y fracciones (3/2).",
    )
    with st.expander("¿Qué formato acepta el archivo?"):
        st.code(_JSON_EXAMPLE, language="json")
        st.caption("**Estricto:** las claves del esqueleto y los números como texto. "
               "**Tolerante:** notación de relaciones y sentido, coma o punto decimal, "
               "fracciones. Las claves extra se ignoran. Máximo 200 KB.")
    if uploaded is not None:
        _process_json_upload(uploaded)

    # Tamaño del modelo
    st.subheader("Tamaño del modelo")

    col_nvars, _ = st.columns([1, 3])
    with col_nvars:
        n_variables = st.number_input(
            "Número de variables de decisión",
            min_value=1,
            max_value=20,
            step=1,
            value=form["n_variables"],
            key=f"n_variables_{version}",
            help="Entre 1 y 20. Los valores ya ingresados se conservan al cambiar el tamaño.",
        )

        # Al cambiar el tamaño se ajusta el borrador, se sube la versión (para regenerar las keys de los widgets) y se re-ejecuta de inmediato para que el resto de la pantalla use el nuevo tamaño.
        if n_variables != form["n_variables"]:
            _resize_model_form(int(n_variables))
            _invalidate_results()
            st.session_state.form_version += 1
            st.rerun()

    # Función objetivo
    st.subheader("Función objetivo")

    with st.container(border=True):
        sense = st.radio(
            "Sentido de optimización",
            options=["max", "min"],
            format_func=lambda v: "Maximizar" if v == "max" else "Minimizar",
            index=0 if form["sense"] == "max" else 1,
            horizontal=True,
            key=f"sense_{version}",
        )

        if sense != form["sense"]:
            form["sense"] = sense
            _invalidate_results()

        st.caption("Coeficientes de cada variable en Z")
        new_objective = []

        for chunk in chunk_indices(form["n_variables"]):
            cols = st.columns(len(chunk))
            for col, index in zip(cols, chunk):
                with col:
                    value = st.text_input(
                        f"x{subscript(index + 1)}",
                        value=form["objective"][index],
                        key=f"obj_{version}_{index}",
                        placeholder="0",
                    )
                    new_objective.append(value)

        if new_objective != form["objective"]:
            form["objective"] = new_objective
            _invalidate_results()

        # VISTA PREVIA DE LA ECUACIÓN
        # Se calcula con el borrador ya actualizado, por eso refleja lo que el usuario acaba de escribir en la misma ejecución
        st.info(f"${_latex_objective_preview(form['sense'], form['objective'])}$",
                icon=":material/functions:")

    # Restricciones (tarjetas)
    header_left, header_right = st.columns([3, 1], vertical_alignment="bottom")
    with header_left:
        st.subheader("Restricciones")
    with header_right:
        add_clicked = st.button(
            "Agregar restricción",
            icon=":material/add:",
            key=f"add_constraint_{version}",
            use_container_width=True,
        )

    # Se procesa el clic fuera del bloque de columnas y se re-ejecuta para que la nueva tarjeta aparezca de inmediato en esta misma pantalla.
    if add_clicked:
        new_row = {f"x{i + 1}": "0" for i in range(form["n_variables"])}
        new_row["rel"] = "<="
        new_row["rhs"] = "0"
        form["constraints"].append(new_row)
        _invalidate_results()
        st.rerun()

    constraints_changed = False

    if not form["constraints"]:
        st.info(
            "Aún no hay restricciones. Usa **Agregar restricción** para crear la primera.",
            icon=":material/info:",
        )
    
    # PASO 1 -> LEER Y COMPARAR: sincroniza el borrador con los widgets ANTES de pintar
    for idx, row in enumerate(form["constraints"]):
        new_row = _read_constraint_card(idx, form["n_variables"], version, row)
        if new_row != row:
            form["constraints"][idx] = new_row
            constraints_changed = True

    if constraints_changed:
        _invalidate_results()
    
    # PASO 2 -> PINTAR: las tarjetas se renderizan con el borrador ya sincronizado.
    for idx, row in enumerate(form["constraints"]):
        _render_constraint_card(idx, row, form["n_variables"], version)

    # Validación en tiempo real
    st.divider()

    is_valid, status_message, errors = _try_build_model(form)

    if is_valid:
        st.success(status_message, icon=":material/check_circle:")
        
        # Dos estados posibles cuando el modelo es válido:
        #   - ya confirmado: se muestra el resumen del modelo guardado
        #   - sin confirmar: se ofrece el botón para confirmarlo
        if st.session_state.get("model_defined"):
            model = st.session_state.model
            with st.container(border=True):
                metric_cols = st.columns(3)
                metric_cols[0].metric("Variables", model.n_variables)
                metric_cols[1].metric("Restricciones", model.n_constraints)
                metric_cols[2].metric(
                    "Sentido",
                    "Maximizar" if model.sense.value == "max" else "Minimizar",
                )
            st.success(
                "Modelo confirmado. Puedes resolverlo en la pestaña Resolver.",
                icon=":material/task_alt:",
            )
        elif st.button(
            "Confirmar modelo y habilitar resolución",
            type="primary",
            icon=":material/check:",
        ):
            _confirm_model(form)
            # Re-ejecuta para que el resumen (y la barra lateral) muestren el estado "confirmado" sin esperar a otra interacción
            st.rerun()
    else:
        with st.container(border=True):
            st.error(status_message, icon=":material/error:")
            for error in errors:
                st.markdown(f"- {error}")
            st.caption("Corrige los errores para habilitar la resolución.")

# Render de cada restricción como "tarjeta"
# ==========================================

def _render_constraint_card(idx: int, row: dict, n_variables: int, version: int) -> None:
    """
    Renderiza una restricción como una tarjeta con inputs claros

    Solo PINTA: los valores ya se leyeron y sincronizaron en el PASO 1 de render_model_tab() con _read_constraint_card(), usando estas mismas keys.
    Las keys siguen el patrón `<prefijo>_<version>_<idx>[_<variable>]`:
        c_   -> coeficiente de una variable
        rel_ -> relación (<=, >=, =)
        rhs_ -> lado derecho
        del_ -> botón de eliminar
    """
    
    with st.container(border=True):
        # Header de la tarjeta: etiqueta + vista previa + botón eliminar
        header_cols = st.columns([0.6, 4, 0.5], vertical_alignment="center")
        
        with header_cols[0]:
            st.markdown(f"**R{idx + 1}**")
        
        with header_cols[1]:
            # Vista previa en LaTeX (decisión 12), en tamaño legible
            st.markdown(f"${_latex_constraint_preview(row, n_variables)}$")
        
        with header_cols[2]:
            if st.button("", icon=":material/delete:", key=f"del_{version}_{idx}", help="Eliminar esta restricción", use_container_width=True):
                st.session_state.model_form["constraints"].pop(idx)
                st.session_state.form_version += 1
                _invalidate_results()
                st.rerun()
        
        # Inputs de la restricción: n coeficientes + relación + lado derecho
        for chunk in chunk_indices(n_variables):
            cols = st.columns(len(chunk))
            for col, i in zip(cols, chunk):
                with col:
                    st.text_input(
                        f"x{subscript(i + 1)}",
                        value=row.get(f"x{i + 1}", "0"),
                        key=f"c_{version}_{idx}_{i}",
                        placeholder="0",
                    )
        # Relación y lado derecho en una fila
        rel_rhs_cols = st.columns(2)
        with rel_rhs_cols[0]:
            st.selectbox(
                "Relación",
                options=["<=", ">=", "="],
                index=["<=", ">=", "="].index(row.get("rel", "<=")),
                key=f"rel_{version}_{idx}",
            )
        with rel_rhs_cols[1]:
            st.text_input(
                "Lado derecho",
                value=row.get("rhs", "0"),
                key=f"rhs_{version}_{idx}",
                placeholder="0",
            )


def _read_constraint_card(idx: int, n_variables: int, version: int, fallback:dict) -> dict:
    """
    Lee los valores actuales de una tarjeta de restricción.

    Consulta st.session_state con las mismas keys que usa _render_constraint_card(). 
    Si una key todavía no existe (primera pintura de la tarjeta, o tras un cambio de form_version), usa como respaldo el valor del borrador (`fallback`), NO un "0" fijo: así leer antes de pintar no pisa los datos recién cargados por un ejemplo, un redimensionado o una eliminación.
    """
    row = {}
    
    for i in range(n_variables):
        key = f"x{i + 1}"
        row[key] = st.session_state.get(f"c_{version}_{idx}_{i}", fallback.get(key, "0"))
    
    row["rel"] = st.session_state.get(f"rel_{version}_{idx}", fallback.get("rel", "<="))
    row["rhs"] = st.session_state.get(f"rhs_{version}_{idx}", fallback.get("rhs", "0"))
    
    return row

# Helpers de estado
# =================

def _ensure_form_state() -> None:
    """
    Crea el borrador inicial la primera vez (ejemplo clásico de 2 variables y 3 restricciones) y el contador `form_version`. En reruns posteriores no hace nada, para no pisar lo que el usuario ya editó
    """
    if "model_form" not in st.session_state:
        st.session_state.model_form = {
            "sense": "max",
            "n_variables": 2,
            "objective": ["3", "5"],
            "constraints": [
                {"x1": "1", "x2": "0", "rel": "<=", "rhs": "4"},
                {"x1": "0", "x2": "2", "rel": "<=", "rhs": "12"},
                {"x1": "3", "x2": "2", "rel": "<=", "rhs": "18"},
            ],
        }

    if "form_version" not in st.session_state:
        st.session_state.form_version = 0


def _resize_model_form(new_n: int) -> None:
    """
    Ajusta el borrador a `new_n` variables conservando lo ya escrito.

    - Si crece: las variables nuevas empiezan con coeficiente "0".
    - Si se reduce: se descartan los coeficientes de las últimas variables.
    Se aplica tanto a la función objetivo como a cada restricción.
    """
    form = st.session_state.model_form
    old_n = form["n_variables"]

    objective = form["objective"]
    if new_n > old_n:
        objective = objective + ["0"] * (new_n - old_n)
    else:
        objective = objective[:new_n]

    new_constraints = []
    for row in form["constraints"]:
        new_row = {
            f"x{index + 1}": row.get(f"x{index + 1}", "0")
            for index in range(new_n)
        }
        new_row["rel"] = row.get("rel", "<=")
        new_row["rhs"] = row.get("rhs", "0")
        new_constraints.append(new_row)

    form["n_variables"] = new_n
    form["objective"] = objective
    form["constraints"] = new_constraints

# Nueva función confirm model compatible con HU-02
def _confirm_model(form: dict) -> None:
    """Valida el borrador y guarda el modelo si es válido."""
    model, errors = validate_model(form)

    if errors or model is None:
        invalidate_results(st.session_state)

        if errors:
            for error in errors:
                st.error(error)
        else:
            st.error("La validación no devolvió un modelo.")

        return

    invalidate_results(st.session_state)
    st.session_state.model = model
    st.session_state.model_defined = True
    st.session_state.model_fingerprint = hash(model)
    st.success("Modelo confirmado. Puedes resolverlo en la pestaña Resolver.")

def _load_example(key: str) -> None:
    """
    Carga un ejemplo precargado en el borrador del formulario
    
    Sobrescribe el borrador actual y fuerza una nueva versión para regenerar las keys de los widgets, asegurando que Streamlit renderice los nuevos campos correctamente
    """
    st.session_state.model_form = get_example(key).to_form()

def _invalidate_results() -> None:
    """Delega en el caso de uso de HU-05. Se llama ante cualquier edición. conserva el nombre, pero el cuerpo se reduce a una delegación"""
    invalidate_results(st.session_state)