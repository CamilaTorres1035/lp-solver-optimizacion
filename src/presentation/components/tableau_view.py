"""
Tableau del simplex en HTML para la pantalla (HU-09).

Recibe el TableauView de application/step_navigation.py, que ya dice QUÉ celdas resaltar (roles), y
aquí se decide CÓMO se ven:
- columna pivote (la variable que entra) en rojo, fila pivote (la que sale) en azul, elemento pivote
  en amarillo y razón mínima con borde azul y negrita;
- el color no es la única señal (accesibilidad, para quien no distingue colores): el pivote y la razón
  mínima van en negrita, cada celda resaltada tiene un "title" (el texto que aparece al pasar el
  mouse) y hay una leyenda;
- las columnas Ec # y VB quedan fijas al desplazarse a los lados (decisión 14), para no perder de vista
  la fila en modelos grandes.

Se arma el HTML a mano (y no con st.dataframe) porque st.dataframe no permite pintar celdas sueltas ni
fijar columnas. Las funciones son puras (devuelven un string), así se prueban sin Streamlit.
Todo el texto pasa por html.escape para que un nombre raro no pueda romper el HTML.
"""
from html import escape
from typing import FrozenSet

from application.step_navigation import (
    MIN_RATIO,
    PIVOT_COLUMN,
    PIVOT_ELEMENT,
    PIVOT_ROW,
    TableauView,
)

# Colores. Son tintes translúcidos (rgba: el último número es la opacidad) para que el texto siga
# legible sobre el fondo claro del tema
COLUMN_COLOR = "rgba(220, 38, 38, 0.30)"      # rojo; más opaco que el azul para que no se lea rosado sobre el fondo del tema
ROW_COLOR = "rgba(37, 99, 235, 0.16)"         # azul
ELEMENT_COLOR = "#FDE047"                     # amarillo
MIN_RATIO_BORDER = "#1D4ED8"                  # azul oscuro (borde de la razón mínima)
# Columnas fijas (Ec #, VB): la tabla usa border-collapse: separate, porque con "collapse" los bordes no se mueven con las celdas fijas y dejan rendijas por donde se ven los números de abajo. Además necesitan fondo OPACO para tapar lo que pasa por debajo al desplazarse. ROW_SOLID es ROW_COLOR mezclado con blanco
FIRST_COL_WIDTH = "3.6rem"
ROW_SOLID = "#DCE6FC"

# Estilos de la tabla. Clases: lp-col / lp-row / lp-pivot / lp-min = roles del pivote;
# lp-s0 / lp-s1 = columnas fijas (sticky); lp-rhs = línea antes del lado derecho; lp-label = Ec # y VB.
# En un f-string las llaves de CSS se escriben dobles ({{ }}) para que Python no las tome como variables.
_CSS = f"""
<style>
.lp-tableau-wrap {{ overflow-x: auto; margin: 0.25rem 0 0.5rem 0; }}
.lp-tableau {{ border-collapse: separate; border-spacing: 0; font-variant-numeric: tabular-nums;
  font-size: 0.92rem; white-space: nowrap; border-top: 1px solid #F3D1E4;
  border-left: 1px solid #F3D1E4; }}
.lp-tableau th, .lp-tableau td {{ border: 0; border-right: 1px solid #F3D1E4;
  border-bottom: 1px solid #F3D1E4; padding: 0.3rem 0.6rem; text-align: center; }}
.lp-tableau th {{ background: #FCEEF5; font-weight: 600; }}
.lp-tableau tbody tr:first-child td {{ border-bottom: 2px solid #B83280; }}
.lp-tableau .lp-label {{ font-weight: 600; }}
.lp-tableau .lp-rhs {{ border-left: 2px solid #B83280; }}
.lp-tableau .lp-s0, .lp-tableau .lp-s1 {{ position: sticky; z-index: 2; background: #FFFFFF; }}
.lp-tableau .lp-s0 {{ left: 0; width: {FIRST_COL_WIDTH}; min-width: {FIRST_COL_WIDTH};
  max-width: {FIRST_COL_WIDTH}; box-sizing: border-box; }}
.lp-tableau .lp-s1 {{ left: {FIRST_COL_WIDTH}; border-right: 2px solid #B83280; }}
.lp-tableau th.lp-s0, .lp-tableau th.lp-s1 {{ background: #FCEEF5; z-index: 3; }}
.lp-tableau .lp-s0.lp-row, .lp-tableau .lp-s1.lp-row {{ background: {ROW_SOLID}; }}
.lp-tableau .lp-col {{ background: {COLUMN_COLOR}; }}
.lp-tableau .lp-row {{ background: {ROW_COLOR}; }}
.lp-tableau .lp-pivot {{ background: {ELEMENT_COLOR}; font-weight: 700;
  box-shadow: inset 0 0 0 2px #CA8A04; }}
.lp-tableau .lp-min {{ font-weight: 700; box-shadow: inset 0 0 0 2px {MIN_RATIO_BORDER}; }}
.lp-legend {{ display: flex; flex-wrap: wrap; gap: 0.4rem 1.1rem; font-size: 0.82rem;
  margin-bottom: 0.25rem; }}
.lp-legend span {{ display: inline-flex; align-items: center; gap: 0.35rem; }}
.lp-legend i {{ display: inline-block; width: 0.95rem; height: 0.95rem;
  border: 1px solid #F3D1E4; border-radius: 3px; }}
</style>
"""

# Texto que aparece al pasar el mouse sobre una celda resaltada
_TITLES = {
    PIVOT_ELEMENT: "Elemento pivote",
    PIVOT_COLUMN: "Columna pivote (variable que entra)",
    PIVOT_ROW: "Fila pivote (variable que sale)",
    MIN_RATIO: "Razón mínima",
}


def _classes(roles: FrozenSet[str]) -> list:
    """
    Clases CSS de una celda según sus roles. Solo un color de fondo, con esta prioridad:
    elemento pivote > fila pivote > columna pivote. La razón mínima se suma aparte porque es un borde,
    no un fondo (una celda puede estar en la fila pivote y además ser la razón mínima).
    """
    classes = []
    if PIVOT_ELEMENT in roles:
        classes.append("lp-pivot")
    elif PIVOT_ROW in roles:
        classes.append("lp-row")
    elif PIVOT_COLUMN in roles:
        classes.append("lp-col")
    if MIN_RATIO in roles:
        classes.append("lp-min")
    return classes


def _title(roles: FrozenSet[str]) -> str:
    """Texto para el mouse: el del rol más importante de la celda, o "" si no tiene ninguno."""
    for role in (PIVOT_ELEMENT, MIN_RATIO, PIVOT_ROW, PIVOT_COLUMN):
        if role in roles:
            return _TITLES[role]
    return ""


def _cell(tag: str, cell, extra_classes=()) -> str:
    """
    HTML de una celda: <th> en el encabezado o <td> en el cuerpo, con sus clases CSS (las extra que
    pide quien llama + las de sus roles) y su title, si lo tiene.
    """
    classes = list(extra_classes) + _classes(cell.roles)
    attrs = f' class="{" ".join(classes)}"' if classes else ""
    title = _title(cell.roles)
    if title:
        attrs += f' title="{escape(title)}"'
    return f"<{tag}{attrs}>{escape(cell.text)}</{tag}>"


def render_tableau_html(view: TableauView) -> str:
    """
    Devuelve la tabla HTML completa (con su CSS) del tableau de una iteración.
    En la pantalla se muestra con st.html(...).
    """
    n = len(view.header)
    rhs_index = n - 2   # la penúltima columna es "Lado derecho"; la última, "Razón"

    # Ec # y VB quedan fijas al desplazarse horizontalmente (decisión 14): modelos de hasta 65 columnas
    sticky = {0: "lp-s0", 1: "lp-s1"}

    def extra(j: int) -> tuple:
        """Clases extra de las celdas del cuerpo según la columna."""
        if j in sticky:
            return ("lp-label", sticky[j])
        if j == rhs_index:
            return ("lp-rhs",)
        return ()

    def head_extra(j: int) -> tuple:
        """Clases extra del encabezado (sin lp-label, que solo pone negrita en el cuerpo)."""
        if j in sticky:
            return (sticky[j],)
        return ("lp-rhs",) if j == rhs_index else ()

    head = "".join(_cell("th", c, head_extra(j)) for j, c in enumerate(view.header))
    body = "".join(
        "<tr>" + "".join(_cell("td", c, extra(j)) for j, c in enumerate(row)) + "</tr>"
        for row in view.rows
    )
    return (
        _CSS
        + '<div class="lp-tableau-wrap"><table class="lp-tableau">'
        + f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def legend_html() -> str:
    """
    Leyenda de colores que se muestra sobre el tableau. Usa el CSS que trae render_tableau_html, así
    que se debe mostrar junto a él.
    """
    items = (
        (COLUMN_COLOR, "", "Columna pivote (entra)"),
        (ROW_COLOR, "", "Fila pivote (sale)"),
        (ELEMENT_COLOR, "", "Elemento pivote"),
        ("transparent", f"box-shadow: inset 0 0 0 2px {MIN_RATIO_BORDER};", "Razón mínima"),
    )
    spans = "".join(
        f'<span><i style="background:{color};{style}"></i>{escape(text)}</span>'
        for color, style, text in items
    )
    return f'<div class="lp-legend">{spans}</div>'
