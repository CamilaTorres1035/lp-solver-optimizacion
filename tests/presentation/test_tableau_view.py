"""
Pruebas del HTML del tableau (HU-09, caso de integración 4) y de la tabla de holguras de la solución
final (HU-15). Revisan el HTML como texto: qué celdas llevan qué clase de color, que el texto se
escape y que Ec # y VB queden fijas.
"""
import re
import unittest
from fractions import Fraction as F

from application.step_navigation import TableauCell, TableauView, build_tableau_view
from domain.solver.big_m_simplex import BigMSimplexSolver
from presentation.components.solution_view import build_slack_rows
from presentation.components.tableau_view import (
    COLUMN_COLOR,
    ELEMENT_COLOR,
    ROW_COLOR,
    legend_html,
    render_tableau_html,
)
from utils.examples import get_example
from utils.formatting import DECIMAL_MODE


def _solve(key):
    """Resuelve un ejemplo con el Gran M y devuelve (modelo, solución)."""
    model = get_example(key).to_model()
    return model, BigMSimplexSolver().solve(model)


def _cells(html):
    """[(clases, texto)] de cada celda del cuerpo, en orden."""
    body = html.split("<tbody>")[1]
    return re.findall(r'<td(?: class="([^"]*)")?(?: title="[^"]*")?>([^<]*)</td>', body)


class TestTableauHtml(unittest.TestCase):
    """El HTML del tableau de la iteración 0 de Wyndor (HU-09)."""

    def setUp(self):
        """Antes de cada prueba: HTML del tableau de la iteración 0 de Wyndor."""
        _, s = _solve("wyndor")
        self.html = render_tableau_html(build_tableau_view(s.steps[0]))

    def test_colores_rojo_azul_amarillo(self):
        """
        Entrada: el HTML del tableau.
        Salida esperada: aparecen los tres colores: rojo (columna pivote), azul (fila) y amarillo (elemento).
        """
        self.assertIn(COLUMN_COLOR, self.html)
        self.assertIn(ROW_COLOR, self.html)
        self.assertIn(ELEMENT_COLOR, self.html)

    def test_clases_aplicadas_a_las_celdas_correctas(self):
        """
        Entrada: las celdas del cuerpo del tableau.
        Salida esperada: una sola celda pivote con el valor 2; la columna x2 pintada en las otras 3 filas
        (la fila pivote tiene prioridad); la razón mínima en la celda "6"; y el encabezado x2 con su
        texto para el mouse.
        """
        cells = _cells(self.html)
        pivots = [text for classes, text in cells if "lp-pivot" in classes]
        self.assertEqual(pivots, ["2"])
        self.assertEqual(sum("lp-col" in c for c, _ in cells), 3)     # x2 en filas 0, 1 y 3
        mins = [text for classes, text in cells if "lp-min" in classes]
        self.assertEqual(mins, ["6"])
        self.assertIn('class="lp-col" title="Columna pivote (variable que entra)">x2</th>', self.html)

    def test_escapa_el_texto(self):
        """
        Entrada: un tableau con textos peligrosos para HTML ("<script>", "a&b").
        Salida esperada: se escapan ("&lt;script&gt;", "a&amp;b"); nunca aparece la etiqueta tal cual.
        """
        view = TableauView(
            title="t",
            header=(TableauCell("<b>"), TableauCell("a&b")),
            rows=((TableauCell("<script>"), TableauCell("1")),),
        )
        html = render_tableau_html(view)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("a&amp;b", html)

    def test_leyenda(self):
        """
        Entrada: la leyenda de colores.
        Salida esperada: los cuatro textos: Columna pivote, Fila pivote, Elemento pivote y Razón mínima.
        """
        legend = legend_html()
        for text in ("Columna pivote", "Fila pivote", "Elemento pivote", "Razón mínima"):
            self.assertIn(text, legend)


class TestColumnasFijas(unittest.TestCase):
    """Columnas Ec # y VB fijas al desplazarse (decisión 14)."""

    def test_veinte_por_veinte(self):
        """Decisión 14: Ec # y VB fijas en un tableau de 20×20, con resaltado y sin excepción."""
        _, s = _solve("grande_20x20")
        step = next(st for st in s.steps if st.pivot is not None)
        html = render_tableau_html(build_tableau_view(step))
        n_rows = len(step.tableau)
        self.assertEqual(len(re.findall(r"<th[ >]", html)), len(step.column_labels) + 3)   # + Ec #, VB y Razón
        cells = lambda cls: len(re.findall(rf'class="[^"]*\b{cls}\b', html))
        self.assertEqual(cells("lp-s0"), n_rows + 1)                     # cada fila + encabezado
        self.assertEqual(cells("lp-s1"), n_rows + 1)
        self.assertIn("position: sticky", html)
        self.assertEqual(cells("lp-pivot"), 1)


class TestSolucionFinal(unittest.TestCase):
    """Tabla de holgura o exceso de la solución final (HU-15)."""

    def test_wyndor_holguras(self):
        """
        Entrada: la solución de Wyndor (tres restricciones ≤).
        Salida esperada: filas "Restricción 1..3", tipo Holgura en todas y valores 2, 0 y 0.
        """
        model, s = _solve("wyndor")
        rows = build_slack_rows(model, s)
        self.assertEqual([r["Restricción"] for r in rows],
                         ["Restricción 1", "Restricción 2", "Restricción 3"])
        self.assertEqual([r["Tipo"] for r in rows], ["Holgura"] * 3)
        self.assertEqual([r["Valor"] for r in rows], ["2", "0", "0"])

    def test_dieta_holgura_igualdad_y_exceso(self):
        """
        Entrada: la dieta, con una restricción de cada tipo (≤, = y ≥).
        Salida esperada: tipos Holgura, Igualdad y Exceso; el exceso vale 3/10 (0.3 en Decimal).
        """
        model, s = _solve("min_dieta")
        rows = build_slack_rows(model, s)
        self.assertEqual([r["Tipo"] for r in rows],
                         ["Holgura", "Igualdad (sin holgura)", "Exceso"])
        self.assertEqual(rows[2]["Valor"], "3/10")
        self.assertEqual(build_slack_rows(model, s, DECIMAL_MODE)[2]["Valor"], "0.3")

    def test_rubrica_2_usa_el_modelo_original(self):
        """La restricción 3 se multiplicó por −1 dentro del solver, pero se informa como ≥."""
        model, s = _solve("rubrica_2")
        rows = build_slack_rows(model, s)
        self.assertEqual(rows[2]["Tipo"], "Exceso")
        self.assertIn("≥", rows[2]["Expresión"])
        self.assertEqual([r["Valor"] for r in rows], ["0", "1", "0"])
        self.assertEqual(s.slacks, (F(0), F(1), F(0)))


if __name__ == "__main__":
    unittest.main()
