"""
Controles para moverse entre iteraciones (HU-08): botones Primera / Anterior / Siguiente / Última y un
deslizador "Ir a la iteración".

Una sola fuente de verdad (decisión 7): el número de la iteración visible vive en
st.session_state.current_step. Lo reinician a 0 invalidate_results (cuando cambia el modelo) y
_solve_and_store (al resolver); aquí solo se lee y se escribe, siempre pasando por clamp_step para que
nunca quede fuera de rango.

Detalles de Streamlit que explican el código:
- Cada vez que el usuario toca algo, Streamlit vuelve a ejecutar todo el script (un "rerun").
- Los botones cambian current_step en un callback (on_click). Un callback se ejecuta ANTES del rerun,
  así la página ya se dibuja con la iteración nueva (sin callback se vería un clic "atrasado").
- El deslizador tiene su propia clave (nav_slider) que funciona como espejo de current_step: antes de
  dibujarlo se copia current_step en ella, y su callback copia el valor de vuelta. Así botones y
  deslizador siempre muestran la misma iteración, y nunca se escribe la clave de un widget después de
  crearlo (Streamlit lo prohíbe y lanza un error).
- Con una sola iteración no se dibuja el deslizador: st.slider falla si el mínimo y el máximo son iguales.

Navegar solo cambia un número: el solver NO se vuelve a ejecutar.
"""
import streamlit as st

from application.step_navigation import clamp_step

STEP_KEY = "current_step"   # clave en session_state de la iteración visible (la fuente de verdad)
SLIDER_KEY = "nav_slider"   # clave del deslizador (espejo de STEP_KEY)


def _go_to(target: int, n_steps: int) -> None:
    """Callback de los botones: guarda la iteración pedida, ajustada al rango válido."""
    st.session_state[STEP_KEY] = clamp_step(target, n_steps)


def _from_slider(n_steps: int) -> None:
    """Callback del deslizador: copia su valor a current_step."""
    _go_to(st.session_state[SLIDER_KEY], n_steps)


def render_navigator(n_steps: int) -> int:
    """
    Dibuja los botones y el deslizador.

    Parámetros:
        n_steps: cuántos pasos tiene la solución (la iteración 0 es el tableau inicial).

    Devuelve:
        El índice de la iteración que se debe mostrar.

    Los botones de ir hacia atrás se deshabilitan en la primera iteración y los de ir hacia adelante
    en la última.
    """
    # Por si current_step quedó fuera de rango (por ejemplo, tras resolver un modelo con menos pasos)
    current = clamp_step(st.session_state.get(STEP_KEY, 0), n_steps)
    st.session_state[STEP_KEY] = current

    if n_steps <= 1:
        st.caption("Iteración 0 de 0: el tableau inicial ya es el final.")
        return current

    last = n_steps - 1
    # Cinco columnas: dos botones, el texto "Iteración k de N" (más ancho) y otros dos botones
    first_col, prev_col, label_col, next_col, last_col = st.columns(
        [1, 1, 1.6, 1, 1], vertical_alignment="center"
    )
    first_col.button(
        "Primera", icon=":material/first_page:", key="nav_first", width="stretch",
        disabled=current == 0, on_click=_go_to, args=(0, n_steps),
    )
    prev_col.button(
        "Anterior", icon=":material/chevron_left:", key="nav_prev", width="stretch",
        disabled=current == 0, on_click=_go_to, args=(current - 1, n_steps),
    )
    label_col.markdown(
        f"<div style='text-align:center'><b>Iteración {current} de {last}</b></div>",
        unsafe_allow_html=True,
    )
    next_col.button(
        "Siguiente", icon=":material/chevron_right:", key="nav_next", width="stretch",
        disabled=current == last, on_click=_go_to, args=(current + 1, n_steps),
    )
    last_col.button(
        "Última", icon=":material/last_page:", key="nav_last", width="stretch",
        disabled=current == last, on_click=_go_to, args=(last, n_steps),
    )

    st.session_state[SLIDER_KEY] = current   # espejo: se fija ANTES de crear el widget
    st.slider(
        "Ir a la iteración", min_value=0, max_value=last, step=1,
        key=SLIDER_KEY, on_change=_from_slider, args=(n_steps,),
    )
    return current
