"""
Vista del método gráfico (HU-04): figura de Plotly y tabla de vértices

Reciben un `GraphicalResult` y devuelven una `go.Figure` o filas de tabla
El formato de números llega como argumento

La figura contiene:
- una traza por restricción, con una etiqueta R1, R2, ... en el plano
- la región factible sombreada (o un segmento/punto si es degenerada)
- una anotación `(x1, x2) Z = …` por cada vértice FEV
- la recta de isoutilidad/isocosto en ROJO (`line.color == 'red'`) por el óptimo
- el segmento resaltado si hay óptimos múltiples
"""
from fractions import Fraction
import math
from typing import Sequence, Tuple

import plotly.graph_objects as go

from domain.model.enums import OptimizationSense
from domain.solver.graphical_solver import line_segment_in_window
from application.result_tables import build_vertices_rows  # noqa: F401  (reexport)
from domain.solver.solution import GraphicalResult
from utils.formatting import (
    FRACTION_MODE,
    format_constraint,
    format_number,
    format_point,
)

Point = Tuple[Fraction, Fraction]

# El rojo puro queda reservado para la recta de isoutilidad.
_LINE_PALETTE = (
    "#1f77b4", "#2ca02c", "#9467bd", "#8c564b",
    "#e377c2", "#17becf", "#7f7f7f", "#bcbd22",
)
_REGION_FILL = "rgba(46, 134, 193, 0.25)"
_FEV_COLOR = "#2e7d32"
_INFEASIBLE_COLOR = "#757575"
_OPTIMAL_SEGMENT_COLOR = "#ff9800"
_OPTIMAL_MARKER_COLOR = "gold"


def build_graphical_figure(
    result: GraphicalResult,
    *,
    sense: OptimizationSense,
    number_format: str = FRACTION_MODE,
    objective=None,          # (c1, c2); si se pasa, la recta de Z se vuelve un deslizador
) -> go.Figure:
    """Construye la gráfica 2D del método gráfico."""
    xmin, xmax, ymin, ymax = (float(v) for v in result.window)
    fig = go.Figure()

    _add_region(fig, result.region_polygon)
    _add_constraint_lines(fig, result, number_format)
    _add_vertices(fig, result, number_format)

    if result.optimal_segment is not None:
        _add_optimal_segment(fig, result.optimal_segment)
    if result.optimal_vertices:
        _add_optimal_markers(fig, result.optimal_vertices, number_format)
    sweep = None
    if result.isoprofit_segment is not None and result.isoprofit_z is not None:
        if result.isoprofit_segment is not None and result.isoprofit_z is not None:
            if objective is not None:
                sweep = _add_isoprofit_sweep(fig, result, objective, sense, number_format)
            else:
                _add_isoprofit_line(
                    fig, result.isoprofit_segment, result.isoprofit_z, sense, number_format
                )

    span = max(xmax - xmin, ymax - ymin)
    step = float(_nice_step(span))
    grid = dict(
        dtick=step, tick0=0.0, showgrid=True,
        gridcolor="rgba(120,120,120,0.18)",
        zeroline=True, zerolinewidth=2, zerolinecolor="rgba(80,80,80,0.55)",
        ticks="outside", ticklen=4, mirror=True,
        constrain="domain", constraintoward="center",
    )
    fig.update_layout(
        xaxis=dict(title="x₁", range=[xmin, xmax], **grid),
        yaxis=dict(
            title="x₂", range=[ymin, ymax],
            scaleanchor="x", scaleratio=1, **grid,
        ),
        hovermode="closest",
        height=580,
        margin=dict(l=56, r=24, t=24, b=56),
        legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
        template="plotly_white",
    )
    if sweep is not None:
        fig.update_layout(**sweep)
    return fig


# Trazas

def _add_region(fig: go.Figure, polygon: Sequence[Point]) -> None:
    points = list(polygon)
    if not points:
        return  # región vacía: solo rectas

    if len(points) >= 3 and _twice_area(points) != 0:
        xs = [float(p[0]) for p in points] + [float(points[0][0])]
        ys = [float(p[1]) for p in points] + [float(points[0][1])]
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines", fill="toself", fillcolor=_REGION_FILL,
            line=dict(width=0), name="Región factible", hoverinfo="skip",
        ))
        return

    # Degenerada (igualdad o punto): se dibuja como línea, no como relleno.
    start, end = min(points), max(points)
    fig.add_trace(go.Scatter(
        x=[float(start[0]), float(end[0])], y=[float(start[1]), float(end[1])],
        mode="lines+markers", line=dict(color="#2e86c1", width=5),
        name="Región factible (segmento o punto)", hoverinfo="skip",
    ))


def _add_constraint_lines(
    fig: go.Figure, result: GraphicalResult, number_format: str
) -> None:
    for index, line in enumerate(result.lines):
        color = _LINE_PALETTE[index % len(_LINE_PALETTE)]
        legend_name = (
            f"{line.label}: "
            f"{format_constraint(line.coefficients, line.relation.value, line.rhs, number_format)}"
        )
        if line.p1 is None or line.p2 is None:
            # La recta no cruza la ventana: queda en la leyenda, sin trazo.
            fig.add_trace(go.Scatter(
                x=[None], y=[None], mode="lines", line=dict(color=color, width=2),
                name=f"{legend_name} (fuera de la ventana)",
            ))
            continue

        fig.add_trace(go.Scatter(
            x=[float(line.p1[0]), float(line.p2[0])],
            y=[float(line.p1[1]), float(line.p2[1])],
            mode="lines", line=dict(color=color, width=2),
            name=legend_name, hovertext=legend_name, hoverinfo="text",
        ))
        # Etiqueta R# al 85 % del trazo, para que no choque con los ejes.
        label_x = line.p1[0] + Fraction(85, 100) * (line.p2[0] - line.p1[0])
        label_y = line.p1[1] + Fraction(85, 100) * (line.p2[1] - line.p1[1])
        fig.add_annotation(
            x=float(label_x), y=float(label_y), text=f"<b>{line.label}</b>",
            showarrow=False, font=dict(color=color, size=13),
            bgcolor="rgba(255,255,255,0.75)",
        )


def _add_vertices(
    fig: go.Figure, result: GraphicalResult, number_format: str
) -> None:
    xmin, xmax, ymin, ymax = result.window
    feasible, infeasible = [], []
    for vertex in result.vertices:
        x, y = vertex.point
        if not (xmin <= x <= xmax and ymin <= y <= ymax):
            continue  # vértice con coordenadas negativas: fuera de la ventana
        (feasible if vertex.is_feasible else infeasible).append(vertex)

    if infeasible:
        fig.add_trace(go.Scatter(
            x=[float(v.point[0]) for v in infeasible],
            y=[float(v.point[1]) for v in infeasible],
            mode="markers", name="No factible",
            marker=dict(symbol="x", size=8, color=_INFEASIBLE_COLOR),
            hovertext=[
                f"{format_point(v.point, number_format)} — no factible"
                for v in infeasible
            ],
            hoverinfo="text",
        ))

    if feasible:
        fig.add_trace(go.Scatter(
            x=[float(v.point[0]) for v in feasible],
            y=[float(v.point[1]) for v in feasible],
            mode="markers", name="Vértice FEV",
            marker=dict(symbol="circle", size=9, color=_FEV_COLOR),
            hovertext=[
                f"{format_point(v.point, number_format)} — "
                f"Z = {format_number(v.z_value, number_format)}"
                for v in feasible
            ],
            hoverinfo="text",
        ))
        for vertex in feasible:
            fig.add_annotation(
                x=float(vertex.point[0]), y=float(vertex.point[1]),
                text=(
                    f"{format_point(vertex.point, number_format)} "
                    f"Z = {format_number(vertex.z_value, number_format)}"
                ),
                showarrow=False, xanchor="left", xshift=8, yshift=12,
                font=dict(size=11, color=_FEV_COLOR),
            )


def _add_optimal_segment(
    fig: go.Figure, segment: Tuple[Point, Point]
) -> None:
    start, end = segment
    fig.add_trace(go.Scatter(
        x=[float(start[0]), float(end[0])], y=[float(start[1]), float(end[1])],
        mode="lines", line=dict(color=_OPTIMAL_SEGMENT_COLOR, width=8),
        opacity=0.8, name="Segmento óptimo (infinitos óptimos)", hoverinfo="skip",
    ))


def _add_optimal_markers(
    fig: go.Figure, optimal_vertices: Sequence[Point], number_format: str
) -> None:
    fig.add_trace(go.Scatter(
        x=[float(p[0]) for p in optimal_vertices],
        y=[float(p[1]) for p in optimal_vertices],
        mode="markers",
        name="Óptimo" if len(optimal_vertices) == 1 else "Óptimos",
        marker=dict(
            symbol="star", size=17, color=_OPTIMAL_MARKER_COLOR,
            line=dict(color="black", width=1),
        ),
        hovertext=[f"Óptimo {format_point(p, number_format)}" for p in optimal_vertices],
        hoverinfo="text",
    ))


def _add_isoprofit_line(
    fig: go.Figure,
    segment: Tuple[Point, Point],
    z_value: Fraction,
    sense: OptimizationSense,
    number_format: str,
) -> None:
    kind = "Isocosto" if sense == OptimizationSense.MINIMIZE else "Isoutilidad"
    name = f"{kind} (Z = {format_number(z_value, number_format)})"
    start, end = segment
    fig.add_trace(go.Scatter(
        x=[float(start[0]), float(end[0])], y=[float(start[1]), float(end[1])],
        mode="lines", line=dict(color="red", width=2, dash="dash"),
        name=name, hovertext=name, hoverinfo="text",
    ))


def _twice_area(points: Sequence[Point]) -> Fraction:
    """Doble del área con signo (fórmula del cordón); 0 si los puntos son colineales."""
    total = Fraction(0)
    for i, (x1, y1) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return total

def _nice_step(span: Fraction) -> Fraction:
    """Paso redondo (1, 2, 5 × 10^k) que da unas 8 divisiones en el eje."""
    target = float(span) / 8
    if target <= 0:
        return Fraction(1)
    base = Fraction(10) ** math.floor(math.log10(target))
    for factor in (1, 2, 5, 10):
        step = base * factor
        if float(step) >= target:
            return step
    return base * 10

def hidden_vertices_count(result: GraphicalResult) -> int:
    """Cuántos vértices de la tabla no se dibujan por caer fuera de la ventana."""
    xmin, xmax, ymin, ymax = result.window
    return sum(
        1 for v in result.vertices
        if not (xmin <= v.point[0] <= xmax and ymin <= v.point[1] <= ymax)
    )
    
_SWEEP_STEPS = 60
_NO_ANIMATION = dict(
    mode="immediate", frame=dict(duration=0, redraw=True), transition=dict(duration=0)
)

def _sweep_message(z: Fraction, z_opt: Fraction, z_lo: Fraction, z_hi: Fraction,
                   unbounded: bool) -> str:
    """Texto sobre la gráfica según dónde esté la recta. Con región abierta no se afirma nada."""
    if unbounded:
        return ""
    if z == z_opt:
        return "Óptimo: Z no puede mejorar sin salir de la región factible."
    if z_lo <= z <= z_hi:
        return "La recta corta la región factible: hay puntos factibles con este Z."
    return "La recta no toca la región factible: ningún punto factible tiene este Z."


def _add_isoprofit_sweep(
    fig: go.Figure,
    result: GraphicalResult,
    objective,
    sense: OptimizationSense,
    number_format: str,
) -> dict:
    """
    Desplazamiento paralelo de la recta de Z, con deslizador y botón de animación.

    - Maximizar: parte de un Z bajo (la recta por el origen si la región lo permite) y avanza hacia
      afuera, aumentando Z, hasta pasar el óptimo y salir de la región.
    - Minimizar: parte de un Z alto, por fuera de la región, y avanza hacia adentro, disminuyendo Z.
    Es UNA sola traza cuyos puntos cambian en cada frame; el último paso exacto es el óptimo.
    Devuelve los ajustes de layout que se aplican después del layout principal.
    """
    c1, c2 = objective
    z_opt = result.isoprofit_z
    maximize = sense == OptimizationSense.MAXIMIZE
    kind = "Isoutilidad" if maximize else "Isocosto"
    xmin, xmax, ymin, ymax = (float(v) for v in result.window)

    fev = [v.z_value for v in result.vertices if v.is_feasible]
    z_lo, z_hi = min(fev), max(fev)
    pad = (z_hi - z_lo) / 4 or Fraction(1)

    if maximize:
        start, end = min(Fraction(0), z_lo), z_opt      # sube hasta el óptimo y se detiene
    else:
        start, end = z_hi + pad, z_opt                  # baja hasta el óptimo y se detiene
    zs = sorted(
        {start + (end - start) * Fraction(i, _SWEEP_STEPS - 1) for i in range(_SWEEP_STEPS)}
        | {z_opt},                      # el óptimo exacto siempre es un paso
        reverse=not maximize,           # el deslizador siempre avanza en el sentido en que Z mejora
    )

    def segment_xy(z):
        seg = line_segment_in_window(c1, c2, z, result.window)
        if seg is None:                 # la recta no cruza la ventana en este Z
            return [None], [None]
        return [float(seg[0][0]), float(seg[1][0])], [float(seg[0][1]), float(seg[1][1])]

    sweep_index = len(fig.data)
    x0, y0 = segment_xy(zs[0])
    fig.add_trace(go.Scatter(
        x=x0, y=y0, mode="lines", hoverinfo="skip",
        name=f"{kind} (mueve el deslizador)",
        line=dict(color="red", width=3, dash="dash"),
    ))

    frames, steps = [], []
    for i, z in enumerate(zs):
        xs, ys = segment_xy(z)
        name = "opt" if z == z_opt else str(i)
        message = _sweep_message(z, z_opt, z_lo, z_hi, result.region_is_unbounded)
        frames.append(go.Frame(
            name=name, traces=[sweep_index],
            data=[go.Scatter(x=xs, y=ys)],
            layout=go.Layout(title_text=message),
        ))
        label = format_number(z, number_format) if z == z_opt else f"{float(z):.4g}"
        steps.append(dict(method="animate", label=label, args=[[name], _NO_ANIMATION]))
    fig.frames = frames

    # Flecha que indica hacia dónde mejora Z (en minimizar, al revés del gradiente).
    span = max(xmax - xmin, ymax - ymin)
    norm = math.hypot(float(c1), float(c2))           # > 0: el objetivo no es constante
    sign = 1 if maximize else -1
    dx = sign * float(c1) / norm * 0.12 * span
    dy = sign * float(c2) / norm * 0.12 * span
    tail_x = xmin + 0.15 * span + (-dx if dx < 0 else 0)
    tail_y = ymin + 0.15 * span + (-dy if dy < 0 else 0)
    fig.add_annotation(
        x=tail_x + dx, y=tail_y + dy, ax=tail_x, ay=tail_y,
        xref="x", yref="y", axref="x", ayref="y",
        showarrow=True, arrowhead=3, arrowwidth=2.5, arrowcolor="red",
        text="Z aumenta" if maximize else "Z disminuye",
        font=dict(color="red", size=12), yshift=14,
    )

    return dict(
        height=660,
        margin=dict(l=56, r=24, t=56, b=56),
        title=dict(
            text=_sweep_message(zs[0], z_opt, z_lo, z_hi, result.region_is_unbounded),
            x=0.02, xanchor="left", font=dict(size=13),
        ),
        legend=dict(orientation="h", yanchor="top", y=-0.30, x=0),
        updatemenus=[dict(
            type="buttons", direction="left", showactive=False,
            x=0.0, xanchor="left", y=-0.16, yanchor="top", pad=dict(t=0, r=6),
            buttons=[
                dict(label="▶ Animar", method="animate", args=[None, dict(
                    mode="immediate", fromcurrent=False,
                    frame=dict(duration=60, redraw=True), transition=dict(duration=0))]),
                dict(label="⏸ Pausa", method="animate", args=[[None], dict(
                    mode="immediate", frame=dict(duration=0, redraw=False),
                    transition=dict(duration=0))]),
                dict(label="★ Óptimo", method="animate", args=[["opt"], _NO_ANIMATION]),
            ],
        )],
        sliders=[dict(
            active=0, steps=steps,
            x=0.36, xanchor="left", len=0.62, y=-0.16, yanchor="top",
            currentvalue=dict(prefix="Z = ", font=dict(size=14)),
            ticklen=0, tickwidth=0, minorticklen=0,
            font=dict(color="rgba(0,0,0,0)"),       # oculta las 60 etiquetas; queda el "Z = …"
            pad=dict(t=0, b=0),
        )],
    )