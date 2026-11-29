"""Pruebas de las viñetas de justificación y forma estándar (decisión 13, HU-09)."""
import unittest
from fractions import Fraction as F
from unittest import mock

from application.step_description import describe_pivot, describe_standard_form, ratio_latex
from domain.solver import big_m_simplex
from domain.solver.big_m_simplex import BigMSimplexSolver
from domain.solver.solution import SolutionStatus
from domain.solver.step import RatioRow
from utils.examples import generate_large_example, get_example
from utils.formatting import DECIMAL_MODE


def _solve_model(model):
    return BigMSimplexSolver().solve(model)


def _solve(key):
    return _solve_model(get_example(key).to_model())


def _describe_all(solution, minimize=False, mode="Fracción"):
    last = len(solution.steps) - 1
    return [
        describe_pivot(step, minimize, mode, solution.status if k == last else None)
        for k, step in enumerate(solution.steps)
    ]


class TestRazones(unittest.TestCase):
    def test_209_sobre_4_sin_ambiguedad(self):
        row = RatioRow(equation=1, rhs=F(209, 4), coefficient=F(4), ratio=F(209, 16))
        self.assertEqual(ratio_latex(row), r"\frac{209}{4} \div 4 = \frac{209}{16}")
        self.assertNotIn("209/4/4", ratio_latex(row))

    def test_coeficiente_1_omite_la_division(self):
        row = RatioRow(equation=5, rhs=F(6), coefficient=F(1), ratio=F(6))
        self.assertEqual(ratio_latex(row), "6")
        row = RatioRow(equation=1, rhs=F(35, 8), coefficient=F(1), ratio=F(35, 8))
        self.assertEqual(ratio_latex(row), r"\frac{35}{8}")        # no '35/8 = 35/8'

    def test_fraccion_ya_simplificada_no_se_repite(self):
        row = RatioRow(equation=1, rhs=F(5), coefficient=F(2), ratio=F(5, 2))
        self.assertEqual(ratio_latex(row), r"\frac{5}{2}")

    def test_modo_decimal(self):
        row = RatioRow(equation=1, rhs=F(209, 4), coefficient=F(4), ratio=F(209, 16))
        self.assertEqual(ratio_latex(row, DECIMAL_MODE), r"52.25 \div 4 = 13.0625")
        row = RatioRow(equation=2, rhs=F(12), coefficient=F(2), ratio=F(6))
        self.assertEqual(ratio_latex(row, DECIMAL_MODE), r"12 \div 2 = 6")


class TestJustificacion(unittest.TestCase):
    def test_wyndor_iteracion_0_como_en_hu09(self):
        self.assertEqual(describe_pivot(_solve("wyndor").steps[0]), [
            "- **Entra $x_{2}$**: coeficiente más negativo de la fila 0, $-5$.",
            r"- **Razones** (lado derecho $\div$ coeficiente positivo):",
            r"  - Ec 2: $\frac{12}{2} = 6$ ← **mínima**",
            r"  - Ec 3: $\frac{18}{2} = 9$",
            r"  - No aplican (coef. $\le 0$): Ec 1",
            "- **Sale $S_{2}$**: razón mínima $6$ en la Ec 2.",
            "- **Pivote** $= 2$ (fila Ec 2, columna $x_{2}$).",
        ])

    def test_decimal_no_deja_fracciones(self):
        for lines in _describe_all(_solve("min_dieta"), True, DECIMAL_MODE):
            self.assertNotIn(r"\frac", "\n".join(lines))

    def test_coeficiente_con_m(self):
        text = "\n".join(describe_pivot(_solve("min_dieta").steps[0], True))
        self.assertIn(r"$-\frac{11}{10}M + \frac{2}{5}$", text)

    def test_empate_al_entrar(self):
        text = "\n".join(describe_pivot(_solve("empate_entrar_wyndor").steps[0]))
        self.assertIn("**Empate al entrar**", text)
        self.assertIn("menor índice", text)

    def test_empate_al_salir(self):
        text = "\n".join(describe_pivot(_solve("rubrica_7").steps[0]))
        self.assertIn("**Empate al salir (degeneración)** en Ec 1 y Ec 2", text)
        self.assertIn("$S_{2}$ queda en la base con valor $0$", text)
        self.assertEqual(text.count("← **mínima**"), 2)

    def test_bland(self):
        texts = ["\n".join(lines) for lines in _describe_all(_solve("beale_ciclado"), True)]
        self.assertTrue(any("**Regla de Bland activa**" in t for t in texts))
        self.assertTrue(any("regla de Bland (menor índice" in t for t in texts))

    def test_no_acotado(self):
        lines = _describe_all(_solve("rubrica_5"))[-1]
        self.assertIn("**no acotada**", lines[-1])

    def test_no_factible_al_final(self):
        lines = _describe_all(_solve("rubrica_4"))[-1]
        self.assertIn("$R_{2}$", lines[0])
        self.assertIn("**no factible**", lines[0])

    def test_optimo_y_pivote_extra(self):
        texts = _describe_all(_solve("rubrica_6"))
        self.assertIn("(pivote extra)", texts[1][0])
        self.assertEqual(texts[-1][0], "- **Óptima**: ningún coeficiente negativo en la fila 0.")
        self.assertIn("$Z = 10$", texts[-1][1])

    def test_minimizacion_informa_z_original(self):
        lines = _describe_all(_solve("min_dieta"), True)[-1]
        self.assertIn(r"$Z = \frac{21}{4}$", lines[1])

    def test_limite_de_iteraciones(self):
        with mock.patch.object(big_m_simplex, "MAX_ITERATIONS", 1):
            s = _solve("wyndor")
            lines = _describe_all(s)[-1]
        self.assertEqual(s.status, SolutionStatus.LIMITE_ITERACIONES)
        self.assertIn("**Límite de iteraciones**", lines[-1])
        self.assertNotIn("no acotada", "\n".join(lines))

    def test_veinte_restricciones_no_aplican_en_una_vineta(self):
        s = _solve_model(generate_large_example(20, 20, 7).to_model())
        for step in s.steps:
            if step.reason is None:
                continue
            lines = describe_pivot(step)
            skipped = [l for l in lines if "No aplican" in l]
            self.assertLessEqual(len(skipped), 1)
            ratios = [l for l in lines if l.startswith("  - Ec ")]
            computed = sum(r.ratio is not None for r in step.reason.ratio_rows)
            self.assertEqual(len(ratios), computed)       # solo crece por las razones calculadas
            self.assertNotRegex("\n".join(lines), r"\d+/\d+/\d+")

    def test_todos_los_ejemplos_sin_error(self):
        from utils.examples import list_all_examples
        for ex in list_all_examples():
            with self.subTest(ex=ex.key):
                model = ex.to_model()
                s = _solve_model(model)
                minimize = model.sense.value == "min"
                for lines in _describe_all(s, minimize):
                    self.assertTrue(lines)
                    for line in lines:
                        self.assertEqual(line.count("$") % 2, 0, line)
                describe_standard_form(s.steps[0], minimize)


class TestFormaEstandar(unittest.TestCase):
    def test_wyndor(self):
        self.assertEqual(describe_standard_form(_solve("wyndor").steps[0]), [
            "- Ec 1: $x_{1} + S_{1} = 4$",
            "- Ec 2: $2x_{2} + S_{2} = 12$",
            "- Ec 3: $3x_{1} + 2x_{2} + S_{3} = 18$",
            "- **Fila 0 inicial**: $Z - 3x_{1} - 5x_{2} = 0$",
        ])

    def test_rubrica_2_minimizacion_inversion_y_preparacion(self):
        lines = describe_standard_form(_solve("rubrica_2").steps[0], minimize=True)
        self.assertTrue(lines[0].startswith("- **Minimización**"))
        self.assertIn(r"$-x_{1} - 2x_{2} \ge -4$ se multiplicó por $-1$ → $x_{1} + 2x_{2} \le 4$", lines[1])
        self.assertIn("- Ec 2: $4x_{1} + 3x_{2} - S_{2} + R_{2} = 6$", lines)
        self.assertIn("$-Z + 4x_{1} + x_{2} + MR_{1} + MR_{2} = 0$", lines[-2])
        self.assertIn(r"\left(-7M + 4\right)x_{1}", lines[-1])

    def test_fila_0_sin_terminos_en_cero(self):
        s = _solve_model(generate_large_example(20, 20, 7).to_model())
        lines = describe_standard_form(s.steps[0])
        row0 = next(l for l in lines if "Fila 0 inicial" in l)
        self.assertNotIn("0x_", row0)
        self.assertNotIn("0S_", row0)
        self.assertEqual(sum(l.startswith("- Ec ") for l in lines), 20)

    def test_decimal(self):
        text = "\n".join(describe_standard_form(_solve("min_dieta").steps[0], True, DECIMAL_MODE))
        self.assertNotIn(r"\frac", text)
        self.assertIn("0.3x_{1}", text)


if __name__ == "__main__":
    unittest.main()
