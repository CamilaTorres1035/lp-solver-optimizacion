"""
Pruebas de las funciones latex_* de utils/formatting (decisión 12) y del formato plano sin ceros.

Revisan que el LaTeX que se muestra en la pantalla (y que también usa el PDF) sea el de clase: sin
términos en cero, sin coeficientes 1, la M primero, subíndices con llaves y expresiones largas partidas
en varias líneas.
"""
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
    """True si las llaves { } están bien emparejadas (KaTeX y mathtext fallan si no)."""
    depth = 0
    for ch in text:
        depth += ch == "{"
        depth -= ch == "}"
        if depth < 0:
            return False
    return depth == 0


class TestLatexNumeros(unittest.TestCase):
    """Números, valores con M y nombres de variables en LaTeX."""

    def test_casos_del_documento(self):
        """
        Entrada: los ejemplos del documento de diseño: 3/2, -3/2 en Decimal, -11/10 M + 2/5 y x12.
        Salida esperada: \\frac{3}{2}, -1.5, -\\frac{11}{10}M + \\frac{2}{5} (M primero) y x_{12}.
        """
        self.assertEqual(latex_number(F(3, 2)), r"\frac{3}{2}")
        self.assertEqual(latex_number(F(-3, 2), DECIMAL_MODE), "-1.5")
        self.assertEqual(latex_value(ValorM(F(2, 5), F(-11, 10))), r"-\frac{11}{10}M + \frac{2}{5}")
        self.assertEqual(latex_var("x12"), "x_{12}")

    def test_enteros_negativos_y_m(self):
        """
        Entrada: fracciones negativas, enteros y ValorM con distintas combinaciones de M y constante.
        Salida esperada: el signo fuera de la fracción, los enteros sin \\frac, -M y M - 5 sin
        coeficiente 1, y en Decimal -1.1M + 0.4.
        """
        self.assertEqual(latex_number(F(-3, 2)), r"-\frac{3}{2}")
        self.assertEqual(latex_number(F(4)), "4")
        self.assertEqual(latex_value(ValorM(0, -1)), "-M")
        self.assertEqual(latex_value(ValorM(-5, 1)), "M - 5")
        self.assertEqual(latex_value(ValorM(F(11, 6), F(5, 3))), r"\frac{5}{3}M + \frac{11}{6}")
        self.assertEqual(latex_value(ValorM(F(2, 5), F(-11, 10)), DECIMAL_MODE), "-1.1M + 0.4")
        self.assertEqual(latex_value(ValorM(F(-21, 4))), r"-\frac{21}{4}")

    def test_variables(self):
        """
        Entrada: nombres S3, R10 y Z.
        Salida esperada: S_{3}, R_{10} (subíndice de dos dígitos con llaves) y Z sin cambios.
        """
        self.assertEqual(latex_var("S3"), "S_{3}")
        self.assertEqual(latex_var("R10"), "R_{10}")
        self.assertEqual(latex_var("Z"), "Z")


class TestLatexExpresiones(unittest.TestCase):
    """Expresiones, restricciones y función objetivo en LaTeX."""

    def test_omite_ceros_y_unos(self):
        """
        Entrada: la restricción [1, 0, -1, -5/2] ≤ 4 y una expresión con todos los coeficientes en 0.
        Salida esperada: x_{1} - x_{3} - \\frac{5}{2}x_{4} \\le 4 (sin el término 0 ni el coeficiente 1)
        y "0" para la expresión vacía.
        """
        self.assertEqual(
            latex_constraint([F(1), F(0), F(-1), F(-5, 2)], "<=", F(4)),
            r"x_{1} - x_{3} - \frac{5}{2}x_{4} \le 4",
        )
        self.assertEqual(latex_linear_expression([F(0), F(0)]), "0")

    def test_relaciones_y_objetivo(self):
        """
        Entrada: restricciones con ≥ e =, y funciones objetivo de max y min.
        Salida esperada: \\ge, el signo =, "\\text{Max } Z = 3x_{1} + 5x_{2}" y que min empiece con "\\text{Min }".
        """
        self.assertIn(r"\ge", latex_constraint([F(1)], ">=", F(2)))
        self.assertEqual(latex_constraint([F(1)], "=", F(2)), "x_{1} = 2")
        self.assertEqual(latex_objective("max", [F(3), F(5)]), r"\text{Max } Z = 3x_{1} + 5x_{2}")
        self.assertTrue(latex_objective("min", [F(1)]).startswith(r"\text{Min }"))

    def test_fila_0_con_m_y_nombres(self):
        """
        Entrada: una fila 0 de Gran M con valores ValorM y nombres Z, x1, R2, R3, S1.
        Salida esperada: Z + \\left(-\\frac{11}{10}M + \\frac{2}{5}\\right)x_{1} + MR_{2} - 2MR_{3}
        (coeficiente mixto entre paréntesis, M sola sin el 1 y S1 omitida por ser 0).
        """
        text = latex_linear_expression(
            [ValorM(1), ValorM(F(2, 5), F(-11, 10)), ValorM(0, 1), ValorM(0, -2), ValorM(0)],
            names=["Z", "x1", "R2", "R3", "S1"],
        )
        self.assertEqual(text, r"Z + \left(-\frac{11}{10}M + \frac{2}{5}\right)x_{1} + MR_{2} - 2MR_{3}")

    def test_veinte_terminos_se_parte_en_lineas(self):
        """
        Entrada: una restricción con 20 variables.
        Salida esperada: un entorno aligned con 4 líneas (6, 6, 6 y 2 términos), subíndices con llaves
        (x_{12}, nunca x_12), el "\\le 100" al final y las llaves balanceadas.
        """
        text = latex_constraint([F(i) for i in range(1, 21)], "<=", F(100))
        self.assertTrue(text.startswith(r"\begin{aligned}"))
        self.assertEqual(text.count(r"\\"), 3)                 # 4 líneas de 6, 6, 6 y 2 términos
        self.assertIn("x_{20}", text)
        self.assertIn("x_{12}", text)
        self.assertNotIn("x_12", text)
        self.assertTrue(text.rstrip().endswith(r"\le 100 \end{aligned}"))
        self.assertTrue(balanced(text))
    
    def test_fracciones_anchas_se_parten_aunque_sean_pocos_terminos(self):
        """
        Entrada: 8 términos con fracciones de tres cifras (ancho > MAX_INLINE_WEIGHT).
        Salida esperada: se parte en aligned en vez de quedar en una línea, con llaves balanceadas.
        """
        text = latex_constraint([F(-111, 113)] * 8, "<=", F(1))
        self.assertTrue(text.startswith(r"\begin{aligned}"))
        self.assertGreaterEqual(text.count(r"\\"), 1)
        self.assertTrue(balanced(text))

    def test_coeficiente_desconocido_en_la_vista_previa(self):
        """
        Entrada: un coeficiente y el lado derecho inválidos (None), como en la vista previa del formulario.
        Salida esperada: "\\text{?}" en su lugar, sin fallar.
        """
        self.assertEqual(latex_constraint([None, F(2)], ">=", None),
                         r"\text{?}x_{1} + 2x_{2} \ge \text{?}")

    def test_modo_decimal(self):
        """
        Entrada: la restricción 3/10 x1 + 1/10 x2 ≤ 27/10 en modo Decimal.
        Salida esperada: 0.3x_{1} + 0.1x_{2} \\le 2.7.
        """
        self.assertEqual(latex_constraint([F(3, 10), F(1, 10)], "<=", F(27, 10), DECIMAL_MODE),
                         r"0.3x_{1} + 0.1x_{2} \le 2.7")

    def test_llaves_balanceadas_en_todos_los_casos(self):
        """
        Entrada: un ValorM con fracciones raras, un objetivo de 20 términos y una restricción de 15.
        Salida esperada: las llaves siempre balanceadas (si no, la fórmula no se puede dibujar).
        """
        for text in (latex_value(ValorM(F(-7, 13), F(3, 97))),
                     latex_objective("max", [F(-1, 3)] * 20),
                     latex_constraint([F(7, 13)] * 15, ">=", F(-1, 97))):
            self.assertTrue(balanced(text), text)


class TestFormatoPlano(unittest.TestCase):
    """Formato en texto plano (sin LaTeX) de las expresiones."""

    def test_sin_ceros_ni_unos(self):
        """
        Entrada: la expresión [1, 0, -2], una expresión toda en ceros y la restricción [1, 0] ≤ 4.
        Salida esperada: "x₁ − 2·x₃", "0" y "x₁ ≤ 4".
        """
        self.assertEqual(format_linear_expression([F(1), F(0), F(-2)]), "x₁ − 2·x₃")
        self.assertEqual(format_linear_expression([F(0), F(0)]), "0")
        self.assertEqual(format_constraint([F(1), F(0)], "<=", F(4)), "x₁ ≤ 4")


if __name__ == "__main__":
    unittest.main()
