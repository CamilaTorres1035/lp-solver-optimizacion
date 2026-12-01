"""
Figura del método gráfico para el PDF (HU-04/HU-13), dibujada con matplotlib a partir de `GraphicalResult`. Como en la pantalla, NO recalcula geometría: solo convierte Fraction -> float y dibuja lo que entregó el dominio.

Contenido igual a la figura de Plotly: región factible sombreada, rectas rotuladas R1..Rn, vértices FEV con (x1, x2) y Z, vértices no factibles, óptimo(s), segmento de óptimos múltiples y la recta de isoutilidad/isocosto en ROJO (discontinua). La paleta repite la de plot_view.py (presentation no se puede importar desde application).
"""
import io
import re
from fractions import Fraction

from domain.model.enums import OptimizationSense
from domain.solver.solution import GraphicalResult
from utils.formatting import FRACTION_MODE, format_constraint, format_number, format_point

_LINE_PALETTE = ("#1f77b4", "#2ca02c", "#9467bd", "#8c564b",
                 "#e377c2", "#17becf", "#7f7f7f", "#bcbd22")
_REGION_FILL = (46 / 255, 134 / 255, 193 / 255, 0.25)
_FEV_COLOR = "#2e7d32"
_INFEASIBLE_COLOR = "#757575"
_OPTIMAL_SEGMENT_COLOR = "#ff9800"
_METADATA = re.compile(rb"<metadata>.*?</metadata>", re.S)


def graphical_svg(result: GraphicalResult, sense: OptimizationSense,
                  number_format: str = FRACTION_MODE, size=(9.0, 5.4)) -> bytes:
    """SVG vectorial de la figura; tamaño en pulgadas (ancho, alto)."""
    from application.pdf.math_layout import MATPLOTLIB_LOCK, configure_matplotlib

    with MATPLOTLIB_LOCK:          # matplotlib no es seguro entre hilos (ver math_layout)
        configure_matplotlib()
        return _draw_svg(result, sense, number_format, size)


def _draw_svg(result: GraphicalResult, sense: OptimizationSense, number_format: str, size) -> bytes:
    from matplotlib.figure import Figure

    fig = Figure(figsize=size)
    ax = fig.add_subplot()
    xmin, xmax, ymin, ymax = (float(v) for v in result.window)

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
            ax.plot([], [], color=color, lw=1.6, label=f"{name} (fuera de la ventana)")
            continue
        ax.plot([float(line.p1[0]), float(line.p2[0])], [float(line.p1[1]), float(line.p2[1])],
                color=color, lw=1.6, label=name, zorder=2)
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
    ax.scatter([], [], marker="*", s=80, color="gold", edgecolors="black", label="Óptimo")

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_xlabel("x₁")
    ax.set_ylabel("x₂")
    ax.grid(True, color=(0.47, 0.47, 0.47, 0.18))
    ax.axhline(0, color=(0.3, 0.3, 0.3, 0.55), lw=1.2)
    ax.axvline(0, color=(0.3, 0.3, 0.3, 0.55), lw=1.2)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=7, frameon=False)
    fig.tight_layout()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="svg")
    return _METADATA.sub(b"", buffer.getvalue())
