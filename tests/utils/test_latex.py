"""Pruebas de las funciones latex_* (decisión 12) y del formato plano sin ceros."""
import unittest
from fractions import Fraction as F

from domain.solver.symbolic import ValorM
from utils.formatting import (
    DECIMAL_MODE,
    format_constraint,
    format_linear_expression,
    latex_constraint,
    latex_linear_expression,
    latex_number,
    latex_objective,
    latex_value,
    latex_var,
)


def balanced(text: str) -> bool:
    depth = 0
    for ch in text:
        depth += ch == "{"
        depth -= ch == "}"
        if depth < 0:
            return False
    return depth == 0


class TestLatexNumeros(unittest.TestCase):
    def test_casos_del_documento(self):
        self.assertEqual(latex_number(F(3, 2)), r"\frac{3}{2}")
        self.assertEqual(latex_number(F(-3, 2), DECIMAL_MODE), "-1.5")
        self.assertEqual(latex_value(ValorM(F(2, 5), F(-11, 10))), r"-\frac{11}{10}M + \frac{2}{5}")
        self.assertEqual(latex_var("x12"), "x_{12}")

    def test_enteros_negativos_y_m(self):
        self.assertEqual(latex_number(F(-3, 2)), r"-\frac{3}{2}")
        self.assertEqual(latex_number(F(4)), "4")
        self.assertEqual(latex_value(ValorM(0, -1)), "-M")
        self.assertEqual(latex_value(ValorM(-5, 1)), "M - 5")
        self.assertEqual(latex_value(ValorM(F(11, 6), F(5, 3))), r"\frac{5}{3}M + \frac{11}{6}")
        self.assertEqual(latex_value(ValorM(F(2, 5), F(-11, 10)), DECIMAL_MODE), "-1.1M + 0.4")
        self.assertEqual(latex_value(ValorM(F(-21, 4))), r"-\frac{21}{4}")

    def test_variables(self):
        self.assertEqual(latex_var("S3"), "S_{3}")
        self.assertEqual(latex_var("R10"), "R_{10}")
        self.assertEqual(latex_var("Z"), "Z")


class TestLatexExpresiones(unittest.TestCase):
    def test_omite_ceros_y_unos(self):
        self.assertEqual(
            latex_constraint([F(1), F(0), F(-1), F(-5, 2)], "<=", F(4)),
            r"x_{1} - x_{3} - \frac{5}{2}x_{4} \le 4",
        )
        self.assertEqual(latex_linear_expression([F(0), F(0)]), "0")

    def test_relaciones_y_objetivo(self):
        self.assertIn(r"\ge", latex_constraint([F(1)], ">=", F(2)))
        self.assertEqual(latex_constraint([F(1)], "=", F(2)), "x_{1} = 2")
        self.assertEqual(latex_objective("max", [F(3), F(5)]), r"\text{Max } Z = 3x_{1} + 5x_{2}")
        self.assertTrue(latex_objective("min", [F(1)]).startswith(r"\text{Min }"))

    def test_fila_0_con_m_y_nombres(self):
        text = latex_linear_expression(
            [ValorM(1), ValorM(F(2, 5), F(-11, 10)), ValorM(0, 1), ValorM(0, -2), ValorM(0)],
            names=["Z", "x1", "R2", "R3", "S1"],
        )
        self.assertEqual(text, r"Z + \left(-\frac{11}{10}M + \frac{2}{5}\right)x_{1} + MR_{2} - 2MR_{3}")

    def test_veinte_terminos_se_parte_en_lineas(self):
        text = latex_constraint([F(i) for i in range(1, 21)], "<=", F(100))
        self.assertTrue(text.startswith(r"\begin{aligned}"))
        self.assertEqual(text.count(r"\\"), 3)                 # 4 líneas de 6, 6, 6 y 2 términos
        self.assertIn("x_{20}", text)
        self.assertIn("x_{12}", text)
        self.assertNotIn("x_12", text)
        self.assertTrue(text.rstrip().endswith(r"\le 100 \end{aligned}"))
        self.assertTrue(balanced(text))

    def test_coeficiente_desconocido_en_la_vista_previa(self):
        self.assertEqual(latex_constraint([None, F(2)], ">=", None),
                         r"\text{?}x_{1} + 2x_{2} \ge \text{?}")

    def test_modo_decimal(self):
        self.assertEqual(latex_constraint([F(3, 10), F(1, 10)], "<=", F(27, 10), DECIMAL_MODE),
                         r"0.3x_{1} + 0.1x_{2} \le 2.7")

    def test_llaves_balanceadas_en_todos_los_casos(self):
        for text in (latex_value(ValorM(F(-7, 13), F(3, 97))),
                     latex_objective("max", [F(-1, 3)] * 20),
                     latex_constraint([F(7, 13)] * 15, ">=", F(-1, 97))):
            self.assertTrue(balanced(text), text)


class TestFormatoPlano(unittest.TestCase):
    def test_sin_ceros_ni_unos(self):
        self.assertEqual(format_linear_expression([F(1), F(0), F(-2)]), "x₁ − 2·x₃")
        self.assertEqual(format_linear_expression([F(0), F(0)]), "0")
        self.assertEqual(format_constraint([F(1), F(0)], "<=", F(4)), "x₁ ≤ 4")


if __name__ == "__main__":
    unittest.main()
