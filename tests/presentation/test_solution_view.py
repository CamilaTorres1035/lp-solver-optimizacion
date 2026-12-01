"""Pruebas de build_solution_rows: la solución final se muestra como tabla (Variable, Valor)."""
import unittest
from fractions import Fraction as F

from presentation.components.solution_view import build_solution_rows, latex_solution_vector, uses_table
from utils.formatting import DECIMAL_MODE


class TestBuildSolutionRows(unittest.TestCase):

    def test_claves_y_subindices(self):
        rows = build_solution_rows((("x1", F(2)), ("x2", F(6))))
        self.assertEqual(set(rows[0]), {"Variable", "Valor"})
        self.assertEqual([r["Variable"] for r in rows], ["x₁", "x₂"])
        self.assertEqual([r["Valor"] for r in rows], ["2", "6"])

    def test_subindice_de_dos_cifras(self):
        rows = build_solution_rows((("x12", F(0)),))
        self.assertEqual(rows[0]["Variable"], "x₁₂")

    def test_respeta_fraccion_y_decimal(self):
        values = (("x1", F(3, 2)),)
        self.assertEqual(build_solution_rows(values)[0]["Valor"], "3/2")
        self.assertEqual(build_solution_rows(values, DECIMAL_MODE)[0]["Valor"], "1.5")

    def test_veinte_variables(self):
        values = tuple((f"x{i + 1}", F(i)) for i in range(20))
        rows = build_solution_rows(values)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[-1]["Variable"], "x₂₀")

    def test_sin_valores(self):
        self.assertEqual(build_solution_rows(()), [])


class TestVectorSolucion(unittest.TestCase):
    """Cuándo el vector solución va en tabla y cómo se escribe en LaTeX (HU-15, decisión 14)."""

    def test_tabla_solo_con_mas_de_6_variables(self):
        """
        Entrada: un vector de 6 variables y otro de 7.
        Salida esperada: el de 6 va en LaTeX (uses_table False) y el de 7 en tabla (True).
        """
        six = tuple((f"x{i + 1}", F(0)) for i in range(6))
        seven = six + (("x7", F(1)),)
        self.assertFalse(uses_table(six))
        self.assertTrue(uses_table(seven))

    def test_vector_en_latex(self):
        """
        Entrada: x1 = 2 y x2 = 5/2, en Fracción y en Decimal.
        Salida esperada: una fórmula por variable: "$x_{1} = 2$, $x_{2} = \\frac{5}{2}$" y en Decimal 2.5.
        """
        values = (("x1", F(2)), ("x2", F(5, 2)))
        self.assertEqual(latex_solution_vector(values), r"$x_{1} = 2$, $x_{2} = \frac{5}{2}$")
        self.assertEqual(latex_solution_vector(values, DECIMAL_MODE), "$x_{1} = 2$, $x_{2} = 2.5$")


if __name__ == "__main__":
    unittest.main()