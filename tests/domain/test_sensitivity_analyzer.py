import unittest
from fractions import Fraction as F

from domain.model.lp_model import build_model
from domain.sensitivity.analyzer import SensitivityAnalyzer
from domain.solver.big_m_simplex import BigMSimplexSolver
from domain.solver.solution import SolutionStatus
from utils.examples import get_example


def _analyze_example(key):
    model = get_example(key).to_model()
    solution = BigMSimplexSolver().solve(model)
    return model, solution, SensitivityAnalyzer().analyze(model, solution)


class TestSensitivityAnalyzer(unittest.TestCase):
    def test_wyndor_costos_reducidos_rangos_y_precios_sombra(self):
        """Entrada: Wyndor, Max 3x1 + 5x2, con restricciones x1 <= 4,
        2x2 <= 12 y 3x1 + 2x2 <= 18.
        Salida esperada: óptimo (2, 6); costos reducidos 0; rangos de
        coeficientes c1=[0, 15/2] y c2=[2, +infinito]; precios sombra
        (0, 3/2, 1); rangos RHS [2, +infinito], [6, 18] y [12, 24].
        R1 debe estar inactiva y R2 y R3 activas. También comprueba que
        las filas tengan interpretación.
        """
        _, solution, report = _analyze_example("wyndor")

        self.assertEqual(solution.status, SolutionStatus.OPTIMA)
        variables = {row.name: row for row in report.variables}
        self.assertEqual(variables["x1"].reduced_cost, F(0))
        self.assertEqual(variables["x2"].reduced_cost, F(0))
        self.assertEqual(
            (variables["x1"].lower_limit, variables["x1"].upper_limit),
            (F(0), F(15, 2)),
        )
        self.assertEqual(
            (variables["x2"].lower_limit, variables["x2"].upper_limit),
            (F(2), None),
        )
        self.assertIn(r"$c_{1} \in [0,\ \frac{15}{2}]$", variables["x1"].interpretation)

        constraints = {row.name: row for row in report.constraints}
        self.assertEqual(
            [constraints[f"R{i}"].shadow_price for i in range(1, 4)],
            [F(0), F(3, 2), F(1)],
        )
        self.assertEqual(
            [
                (constraints[f"R{i}"].lower_limit, constraints[f"R{i}"].upper_limit)
                for i in range(1, 4)
            ],
            [(F(2), None), (F(6), F(18)), (F(12), F(24))],
        )
        self.assertFalse(constraints["R1"].is_active)
        self.assertTrue(constraints["R2"].is_active)
        self.assertTrue(constraints["R3"].is_active)
        self.assertIn(r"$b_{2}$", constraints["R2"].interpretation)
        self.assertTrue(all(row.interpretation for row in report.variables))
        self.assertTrue(all(row.interpretation for row in report.constraints))

    def test_minimizacion_variable_no_basica_y_signos_originales(self):
        """Entrada: Min -5x1 + x2, con x1 <= 4 y x2 <= 3.
        Salida esperada: el análisis expresa los resultados en el sentido
        original de minimización: rango de c1=(-infinito, 0], rango de
        c2=[0, +infinito] y costo reducido de x2 igual a -1.
        """
        model = build_model(
            "min",
            ["-5", "1"],
            [
                {"coefficients": ["1", "0"], "relation": "<=", "rhs": "4"},
                {"coefficients": ["0", "1"], "relation": "<=", "rhs": "3"},
            ],
        )
        solution = BigMSimplexSolver().solve(model)
        report = SensitivityAnalyzer().analyze(model, solution)
        variables = {row.name: row for row in report.variables}

        self.assertEqual(solution.status, SolutionStatus.OPTIMA)
        self.assertEqual(
            (variables["x1"].lower_limit, variables["x1"].upper_limit),
            (None, F(0)),
        )
        self.assertEqual(
            (variables["x2"].lower_limit, variables["x2"].upper_limit),
            (F(0), None),
        )
        self.assertEqual(variables["x2"].reduced_cost, F(-1))
        self.assertIn(r"-\infty", variables["x1"].interpretation)
        self.assertIn(r"+\infty", variables["x2"].interpretation)

    def test_precios_sombra_de_igualdad_mayor_igual_y_rhs_volteado(self):
        """Entrada: ejemplo rubrica_2, Min 4x1 + x2, con restricciones
        de igualdad, >= y una restricción con RHS negativo.
        Salida esperada: solución óptima y precios sombra (7/5, 0, 1/5).
        La primera y tercera restricciones deben estar activas; la segunda,
        inactiva. Comprueba los precios expresados para el problema original.
        """
        _, solution, report = _analyze_example("rubrica_2")

        self.assertEqual(solution.status, SolutionStatus.OPTIMA)
        self.assertEqual(
            [row.shadow_price for row in report.constraints],
            [F(7, 5), F(0), F(1, 5)],
        )
        self.assertTrue(report.constraints[0].is_active)
        self.assertFalse(report.constraints[1].is_active)
        self.assertTrue(report.constraints[2].is_active)

    def test_solucion_degenerada_informa_que_los_rangos_pueden_no_ser_unicos(self):
        """Entrada: rubrica_7, Max 3x1 + 9x2, con restricciones
        x1 + 4x2 <= 8 y x1 + 2x2 <= 4.
        Salida esperada: solución óptima degenerada y una nota que advierte
        que los rangos de sensibilidad pueden no ser únicos.
        """
        _, solution, report = _analyze_example("rubrica_7")

        self.assertEqual(solution.status, SolutionStatus.OPTIMA)
        self.assertTrue(
            any("degenerada" in note.lower() and "no ser únicos" in note for note in report.notes)
        )

if __name__ == "__main__":
    unittest.main()