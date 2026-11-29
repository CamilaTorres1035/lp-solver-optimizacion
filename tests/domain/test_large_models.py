"""Pruebas de modelos grandes (sección 7.3 del documento de diseño)."""
import time
import unittest
from fractions import Fraction as F

from domain.model.enums import Relation
from domain.solver.big_m_simplex import BigMSimplexSolver
from domain.solver.solution import SolutionStatus
from domain.validation.parsing import validate_model_form
from utils.examples import generate_large_example


def _solve_large(n, m, seed):
    ex = generate_large_example(n, m, seed)
    model = ex.to_model()
    solver = BigMSimplexSolver()
    return model, solver.solve(model)


def _point_from_values(values, n):
    """Extrae el vector de solución como tupla indexada."""
    d = {name: val for name, val in values}
    return tuple(d.get(f"x{i + 1}", F(0)) for i in range(n))


class TestLargeModelsOptimality(unittest.TestCase):
    """20x20 con varias semillas: estado, factibilidad y tiempo."""

    SEEDS = (42, 123, 456)

    def test_20x20_termina_sin_excepcion(self):
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                model, s = _solve_large(20, 20, seed)
                self.assertIsNotNone(s.status)
                self.assertGreater(len(s.steps), 0)

    def test_20x20_optima_factibilidad(self):
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                model, s = _solve_large(20, 20, seed)
                if s.status != SolutionStatus.OPTIMA:
                    continue
                point = _point_from_values(s.values, model.n_variables)
                # x >= 0
                for i, x in enumerate(point):
                    self.assertGreaterEqual(x, F(0), f"x{i + 1} < 0")
                # Cada restricción se satisface exactamente
                for c in model.constraints:
                    lhs = sum(a * x for a, x in zip(c.coefficients, point))
                    if c.relation == Relation.LESS_EQUAL:
                        self.assertLessEqual(lhs, c.rhs)
                    elif c.relation == Relation.GREAT_EQUAL:
                        self.assertGreaterEqual(lhs, c.rhs)
                    else:
                        self.assertEqual(lhs, c.rhs)

    def test_20x20_time(self):
        start = time.perf_counter()
        model, s = _solve_large(20, 20, 42)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 2.0, f"20x20 tomó {elapsed:.4f}s (límite 2s)")

    def test_10x10_y_15x15(self):
        for n, m in ((10, 10), (15, 15)):
            with self.subTest(n=n, m=m):
                model, s = _solve_large(n, m, 42)
                self.assertIsNotNone(s.status)
                self.assertGreater(len(s.steps), 0)


class TestLargeModelsSpecialCases(unittest.TestCase):
    """No factible y no acotado a gran escala."""

    def _build_form(self, n, constraints_data):
        form = {
            "sense": "max",
            "n_variables": n,
            "objective": ["1"] * n,
            "constraints": constraints_data,
        }
        model, errors = validate_model_form(form)
        self.assertEqual(errors, [])
        return model

    def test_no_factible_20x20(self):
        n = 20
        # x1 >= 5 y x1 <= 2 son incompatibles
        constraints = [
            {**{f"x{i + 1}": ("1" if i == 0 else "0") for i in range(n)}, "rel": ">=", "rhs": "5"},
            {**{f"x{i + 1}": ("1" if i == 0 else "0") for i in range(n)}, "rel": "<=", "rhs": "2"},
        ]
        model = self._build_form(n, constraints)
        s = BigMSimplexSolver().solve(model)
        self.assertEqual(s.status, SolutionStatus.NO_FACTIBLE)

    def test_no_acotado_20x20(self):
        n = 20
        # Solo x1 <= 4, el resto sin cota -> no acotado
        constraints = [
            {**{f"x{i + 1}": ("1" if i == 0 else "0") for i in range(n)}, "rel": "<=", "rhs": "4"},
        ]
        model = self._build_form(n, constraints)
        s = BigMSimplexSolver().solve(model)
        self.assertEqual(s.status, SolutionStatus.NO_ACOTADA)


class TestLargeModelsEqualitySystem(unittest.TestCase):
    """Sistema de igualdades cuadrado 20x20 con solución conocida."""

    def test_identidad_20x20(self):
        n = 20
        # A = I, b = (1, 2, ..., 20): solución x_i = i
        constraints = []
        for row in range(n):
            coeffs = {f"x{i + 1}": ("1" if i == row else "0") for i in range(n)}
            constraints.append({**coeffs, "rel": "=", "rhs": str(row + 1)})
        form = {
            "sense": "max",
            "n_variables": n,
            "objective": ["1"] * n,
            "constraints": constraints,
        }
        model, errors = validate_model_form(form)
        self.assertEqual(errors, [])
        s = BigMSimplexSolver().solve(model)
        self.assertEqual(s.status, SolutionStatus.OPTIMA)
        point = _point_from_values(s.values, n)
        for i, x in enumerate(point):
            self.assertEqual(x, F(i + 1), f"x{i + 1} != {i + 1}")


if __name__ == "__main__":
    unittest.main()