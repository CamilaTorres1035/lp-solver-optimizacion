import unittest

from application.use_cases.analyze_sensitivity import analyze_sensitivity
from domain.sensitivity.analyzer import SensitivityAnalyzer
from domain.solver.big_m_simplex import BigMSimplexSolver
from domain.solver.graphical_solver import GraphicalSolver
from domain.solver.solution import SolutionStatus
from utils.examples import get_example


class TestAnalyzeSensitivity(unittest.TestCase):
    def test_modelo_resuelto_graficamente_se_analiza_con_gran_m(self):
        """Entrada: el modelo Wyndor resuelto primero con el método gráfico.

        Salida esperada: el caso de uso calcula el análisis de sensibilidad
        usando Gran M. Ambos métodos obtienen una solución óptima con los
        mismos valores de variables, y el reporte coincide con el generado
        directamente a partir de la solución de Gran M.
        """
        model = get_example("wyndor").to_model()
        graphical_solution = GraphicalSolver().solve(model)

        self.assertEqual(graphical_solution.status, SolutionStatus.OPTIMA)
        report = analyze_sensitivity(model)
        big_m_solution = BigMSimplexSolver().solve(model)

        self.assertEqual(big_m_solution.status, SolutionStatus.OPTIMA)
        self.assertEqual(dict(graphical_solution.values), dict(big_m_solution.values))
        self.assertEqual(report, SensitivityAnalyzer().analyze(model, big_m_solution))

    def test_modelos_no_factible_y_no_acotado_no_tienen_sensibilidad(self):
        """Entrada: rubrica_4 (no factible) y rubrica_5 (no acotado).

        Salida esperada: el caso de uso no genera un reporte de sensibilidad
        para ninguno de los modelos; lanza ValueError con un mensaje que indica
        que el modelo no tiene una solución óptima.
        """
        for key in ("rubrica_4", "rubrica_5"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "no tiene una solución óptima"):
                    analyze_sensitivity(get_example(key).to_model())
