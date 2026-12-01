"""
Figura del método gráfico para el PDF (HU-04 / HU-13), dibujada con matplotlib.

En la pantalla la figura se dibuja con Plotly (presentation/components/plot_view.py), pero Plotly no
sirve para incrustarla en un PDF; por eso aquí se repite con matplotlib, que produce un SVG vectorial.

Igual que en la pantalla, NO se recalcula nada de geometría: todo viene en el GraphicalResult que
calculó el dominio (región, rectas, vértices, óptimos, recta de isoutilidad). Aquí solo se convierten
las Fraction a float y se dibuja.

Contenido (el mismo de la figura de Plotly):
- región factible sombreada (o el segmento/punto si es degenerada),
- cada restricción como recta, con su rótulo R1..Rn y su ecuación en la leyenda,
- vértices factibles (FEV) en verde con sus coordenadas y el valor de Z; no factibles como una "x" gris,
- óptimo(s) como estrella dorada y, si hay óptimos múltiples, el segmento en naranja,
- la recta de isoutilidad (maximizar) o isocosto (minimizar) en rojo discontinua.

La paleta de colores repite la de plot_view.py porque application no puede importar de presentation
(las capas solo dependen hacia adentro).
"""
import io
import re
from fractions import Fraction

from domain.model.enums import OptimizationSense
from domain.solver.solution import GraphicalResult
from utils.formatting import FRACTION_MODE, format_constraint, format_number, format_point

# Colores de las rectas R1, R2, ... (se repiten si hay más de 8 restricciones)
_LINE_PALETTE = ("#1f77b4", "#2ca02c", "#9467bd", "#8c564b",
                 "#e377c2", "#17becf", "#7f7f7f", "#bcbd22")
_REGION_FILL = (46 / 255, 134 / 255, 193 / 255, 0.25)   # azul con 25 % de opacidad (RGBA de 0 a 1)
_FEV_COLOR = "#2e7d32"                 # vértices factibles: verde
_INFEASIBLE_COLOR = "#757575"          # vértices no factibles: gris
_OPTIMAL_SEGMENT_COLOR = "#ff9800"     # segmento de óptimos múltiples: naranja
# matplotlib agrega al SVG un bloque <metadata> con la fecha; se quita porque fpdf2 no lo necesita
_METADATA = re.compile(rb"<metadata>.*?</metadata>", re.S)


def graphical_svg(result: GraphicalResult, sense: OptimizationSense,
                  number_format: str = FRACTION_MODE, size=(9.0, 5.4)) -> bytes:
    """
    Dibuja la figura del método gráfico y la devuelve como SVG (bytes), listo para pdf.image().

    Parámetros:
        result: el resultado del método gráfico ya calculado por el dominio.
        sense: maximizar o minimizar (decide si la recta roja se llama isoutilidad o isocosto).
        number_format: "Fracción" o "Decimal" para los números de la figura.
        size: tamaño de la figura en pulgadas (ancho, alto).

    Usa el candado de matplotlib porque matplotlib no es seguro entre hilos (ver math_layout).
    """
    from application.pdf.math_layout import MATPLOTLIB_LOCK, configure_matplotlib

    with MATPLOTLIB_LOCK:          # matplotlib no es seguro entre hilos (ver math_layout)
        configure_matplotlib()
        return _draw_svg(result, sense, number_format, size)


def _draw_svg(result: GraphicalResult, sense: OptimizationSense, number_format: str, size) -> bytes:
    """
    Hace el dibujo (se llama ya con el candado tomado). Usa Figure directamente y no pyplot, porque
    pyplot guarda figuras en un estado global y no conviene cuando hay varios hilos.

    El parámetro zorder decide qué se dibuja encima: región (1) < rectas (2) < segmento óptimo (3)
    < isoutilidad (4) < vértices (5) < rótulos (6) < estrellas de los óptimos (7).
    """
    from matplotlib.figure import Figure

    fig = Figure(figsize=size)
    ax = fig.add_subplot()
    xmin, xmax, ymin, ymax = (float(v) for v in result.window)   # la ventana que eligió el dominio

    # Región factible: polígono si tiene 3 o más vértices; si no, es un segmento o un punto
    polygon = [(float(x), float(y)) for x, y in result.region_polygon]
    if len(polygon) >= 3:
        ax.fill([p[0] for p in polygon], [p[1] for p in polygon], color=_REGION_FILL,
                label="Región factible", zorder=1)
    elif polygon:
        ax.plot([p[0] for p in polygon], [p[1] for p in polygon], color="#2e86c1", lw=4,
                marker="o", label="Región factible (segmento o punto)", zorder=1)

    for index, line in enumerate(result.lines):
        color = _LINE_PALETTE[index % len(_LINE_PALETTE)]
        name = (f"{line.label}: "
                f"{format_constraint(line.coefficients, line.relation.value, line.rhs, number_format)}")
        if line.p1 is None or line.p2 is None:
            # La recta no pasa por la ventana: solo aparece en la leyenda
            ax.plot([], [], color=color, lw=1.6, label=f"{name} (fuera de la ventana)")
            continue
        ax.plot([float(line.p1[0]), float(line.p2[0])], [float(line.p1[1]), float(line.p2[1])],
                color=color, lw=1.6, label=name, zorder=2)
        # El rótulo R1, R2... va al 85 % del tramo visible de la recta, para que no tape los vértices
        lx = line.p1[0] + Fraction(85, 100) * (line.p2[0] - line.p1[0])
        ly = line.p1[1] + Fraction(85, 100) * (line.p2[1] - line.p1[1])
        ax.annotate(line.label, (float(lx), float(ly)), color=color, fontsize=8, weight="bold",
                    ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))

    if result.optimal_segment is not None:
        (x1, y1), (x2, y2) = result.optimal_segment
        ax.plot([float(x1), float(x2)], [float(y1), float(y2)], color=_OPTIMAL_SEGMENT_COLOR,
                lw=6, alpha=0.8, label="Segmento de óptimos", zorder=3)

    if result.isoprofit_segment is not None and result.isoprofit_z is not None:
        (x1, y1), (x2, y2) = result.isoprofit_segment
        kind = "Isocosto" if sense == OptimizationSense.MINIMIZE else "Isoutilidad"
        ax.plot([float(x1), float(x2)], [float(y1), float(y2)], color="red", lw=1.8, ls="--",
                label=f"{kind}: Z = {format_number(result.isoprofit_z, number_format)}", zorder=4)

    # Solo se dibujan los vértices que caen dentro de la ventana
    inside = lambda p: xmin <= float(p[0]) <= xmax and ymin <= float(p[1]) <= ymax
    for vertex in result.vertices:
        if not inside(vertex.point):
            continue
        x, y = float(vertex.point[0]), float(vertex.point[1])
        if vertex.is_feasible:
            ax.scatter([x], [y], color=_FEV_COLOR, s=22, zorder=5)
            ax.annotate(f"{format_point(vertex.point, number_format)}\n"
                        f"Z = {format_number(vertex.z_value, number_format)}",
                        (x, y), textcoords="offset points", xytext=(5, 5), fontsize=7,
                        color=_FEV_COLOR, zorder=6)
        else:
            ax.scatter([x], [y], color=_INFEASIBLE_COLOR, marker="x", s=20, zorder=5)

    for x, y in result.optimal_vertices:
        ax.scatter([float(x)], [float(y)], marker="*", s=180, color="gold",
                   edgecolors="black", linewidths=0.6, zorder=7)
    # Punto vacío: solo sirve para que "Óptimo" aparezca una vez en la leyenda
    ax.scatter([], [], marker="*", s=80, color="gold", edgecolors="black", label="Óptimo")

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_xlabel("x₁")
    ax.set_ylabel("x₂")
    ax.grid(True, color=(0.47, 0.47, 0.47, 0.18))
    ax.axhline(0, color=(0.3, 0.3, 0.3, 0.55), lw=1.2)
    ax.axvline(0, color=(0.3, 0.3, 0.3, 0.55), lw=1.2)
    # Leyenda fuera del gráfico, a la derecha, para que no tape la región
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=7, frameon=False)
    fig.tight_layout()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="svg")
    return _METADATA.sub(b"", buffer.getvalue())
