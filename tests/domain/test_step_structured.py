"""Pruebas de los datos estructurados de Step (Decisión 13)."""
import unittest
from fractions import Fraction as F

from domain.solver.big_m_simplex import BigMSimplexSolver
from utils.examples import get_example, list_all_examples


def _solve(key):
    return BigMSimplexSolver().solve(get_example(key).to_model())


class TestPivotReasonWyndor(unittest.TestCase):
    """Wyndor iteración 0: entra x2, sale S2, pivote 2."""

    def setUp(self):
        self.step = _solve("wyndor").steps[0]

    def test_entrante(self):
        self.assertEqual(self.step.reason.entering_column, 2)
        self.assertEqual(self.step.reason.entering_coefficient, F(-5))

    def test_ratio_rows(self):
        rows = self.step.reason.ratio_rows
        self.assertEqual(len(rows), 3)
        self.assertIsNone(rows[0].ratio)       # Ec1: coef 0
        self.assertEqual(rows[1].ratio, F(6))  # Ec2: 12/2
        self.assertEqual(rows[2].ratio, F(9))  # Ec3: 18/2

    def test_saliente(self):
        self.assertEqual(self.step.reason.leaving_row, 2)
        self.assertEqual(self.step.reason.pivot_value, F(2))

    def test_no_bland(self):
        self.assertFalse(self.step.reason.bland)

    def test_tableau_final_sin_reason(self):
        last = _solve("wyndor").steps[-1]
        self.assertIsNone(last.reason)


class TestPivotReasonCasos(unittest.TestCase):

    def test_r7_tied_rows(self):
        step = _solve("rubrica_7").steps[0]
        self.assertEqual(len(step.reason.tied_rows), 2)

    def test_empate_entrar_tied_columns(self):
        step = _solve("empate_entrar_wyndor").steps[0]
        self.assertEqual(len(step.reason.tied_columns), 2)

    def test_beale_bland(self):
        s = _solve("beale_ciclado")
        bland_steps = [
            st for st in s.steps
            if st.reason is not None and st.reason.bland
        ]
        self.assertGreater(len(bland_steps), 0)

    def test_r5_no_acotado(self):
        last = _solve("rubrica_5").steps[-1]
        self.assertIsNotNone(last.reason)
        self.assertIsNone(last.reason.leaving_row)
        self.assertIsNone(last.reason.pivot_value)


class TestStandardForm(unittest.TestCase):

    def test_r2_flipped(self):
        sf = _solve("rubrica_2").steps[0].standard_form
        self.assertIsNotNone(sf)
        self.assertEqual(len(sf.flipped), 1)
        self.assertEqual(sf.flipped[0].index, 3)
        self.assertEqual(sf.flipped[0].original_rhs, F(-4))
        self.assertEqual(sf.flipped[0].transformed_rhs, F(4))

    def test_wyndor_sin_flipped(self):
        sf = _solve("wyndor").steps[0].standard_form
        self.assertEqual(len(sf.flipped), 0)

    def test_wyndor_tres_ecuaciones(self):
        sf = _solve("wyndor").steps[0].standard_form
        self.assertEqual(len(sf.equations), 3)
        # Ec1: x1 + S1 = 4
        eq1 = sf.equations[0]
        self.assertEqual(eq1.added, (("S1", F(1)),))
        self.assertEqual(eq1.rhs, F(4))

    def test_solo_en_paso_0(self):
        for ex in list_all_examples():
            s = BigMSimplexSolver().solve(ex.to_model())
            for k, step in enumerate(s.steps):
                with self.subTest(ex=ex.key, k=k):
                    if k == 0:
                        self.assertIsNotNone(step.standard_form)
                    else:
                        self.assertIsNone(step.standard_form)


class TestContratoExtendido(unittest.TestCase):

    def test_reason_consistente_con_pivot(self):
        for ex in list_all_examples():
            s = BigMSimplexSolver().solve(ex.to_model())
            for step in s.steps:
                with self.subTest(ex=ex.key, k=step.iteration):
                    if step.pivot is not None:
                        self.assertIsNotNone(step.reason)
                        self.assertEqual(step.reason.leaving_row, step.pivot.row)
                        self.assertEqual(
                            step.reason.entering_column, step.pivot.column
                        )


if __name__ == "__main__":
    unittest.main()