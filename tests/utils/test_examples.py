import unittest
from fractions import Fraction

from utils.examples import (
    LARGE_EXAMPLES,
    PUBLIC_EXAMPLES,
    RUBRIC_EXAMPLES,
    generate_large_example,
    get_example,
    list_all_examples,
    list_public_examples,
)


class TestExamplesSeparation(unittest.TestCase):
    """Verifica la separación arquitectónica entre ejemplos públicos y de rúbrica."""

    def test_public_examples_do_not_include_rubric(self):
        """Los ejemplos públicos NO deben tener key tipo 'rubrica_X'"""
        for example in PUBLIC_EXAMPLES:
            self.assertFalse(
                example.key.startswith("rubrica_"),
                f"El ejemplo público '{example.key}' no debería ser de rúbrica."
            )

    def test_rubric_examples_are_present(self):
        """Los 7 ejemplos de rúbrica deben estar en RUBRIC_EXAMPLES para pruebas internas"""
        rubric_keys = {ex.key for ex in RUBRIC_EXAMPLES}
        for i in range(1, 8):
            self.assertIn(f"rubrica_{i}", rubric_keys)

    def test_all_examples_is_union(self):
        """ALL_EXAMPLES debe ser la unión exacta de públicos, rúbrica y grandes"""
        all_examples = list_all_examples()
        self.assertEqual(
            len(all_examples),
            len(PUBLIC_EXAMPLES) + len(RUBRIC_EXAMPLES) + len(LARGE_EXAMPLES),
        )

    def test_public_examples_count(self):
        """7 clásicos + Beale: el ciclado se demuestra en vivo (HU-10)."""
        self.assertEqual(len(PUBLIC_EXAMPLES), 8)


class TestPublicExamples(unittest.TestCase):
    """Verifica que los ejemplos públicos se cargan y construyen correctamente"""

    def test_wyndor_exact_values(self):
        example = get_example("wyndor")
        model = example.to_model()

        self.assertEqual(model.n_variables, 2)
        self.assertEqual(model.n_constraints, 3)
        self.assertEqual(model.objective, (Fraction(3), Fraction(5)))
        self.assertEqual(model.constraints[0].rhs, Fraction(4))
        self.assertEqual(
            model.constraints[1].coefficients,
            (Fraction(0), Fraction(2)),
        )

    def test_min_dieta_is_minimization(self):
        example = get_example("min_dieta")
        model = example.to_model()
        self.assertEqual(model.sense.value, "min")

    def test_no_factible_wyndor_has_four_constraints(self):
        model = get_example("no_factible_wyndor").to_model()
        self.assertEqual(model.n_constraints, 4)

    def test_no_acotado_wyndor_has_one_constraint(self):
        model = get_example("no_acotado_wyndor").to_model()
        self.assertEqual(model.n_constraints, 1)

    def test_all_public_examples_have_description(self):
        """CRÍTICO PARA UX: Cada ejemplo público debe tener descripción para el usuario"""
        for example in PUBLIC_EXAMPLES:
            self.assertTrue(
                example.description.strip(),
                f"El ejemplo público '{example.key}' no tiene descripción."
            )

    def test_all_public_examples_build_valid_model(self):
        """Todos los ejemplos públicos deben construir un modelo válido sin lanzar excepciones"""
        for example in PUBLIC_EXAMPLES:
            with self.subTest(key=example.key):
                model = example.to_model()
                self.assertEqual(model.n_variables, len(example.objective))
                self.assertEqual(model.n_constraints, len(example.constraints))
    
    def test_beale_es_el_modelo_del_test_de_ciclado(self):
        """El ejemplo de la demo y el del test de dominio no pueden divergir"""
        model = get_example("beale_ciclado").to_model()
        self.assertEqual(model.sense.value, "min")
        self.assertEqual(
            model.objective,
            (Fraction(-3, 4), Fraction(20), Fraction(-1, 2), Fraction(6)),
        )
        self.assertEqual(
            model.constraints[0].coefficients,
            (Fraction(1, 4), Fraction(-8), Fraction(-1), Fraction(9)),
        )
        self.assertEqual(model.constraints[2].rhs, Fraction(1))


class TestRubricExamples(unittest.TestCase):
    """Verifica que los ejemplos de rúbrica siguen funcionando para las pruebas del equipo"""

    def test_rubrica_1_exact_values(self):
        model = get_example("rubrica_1").to_model()
        self.assertEqual(model.objective, (Fraction(50), Fraction(80)))
        self.assertEqual(
            model.constraints[0].coefficients,
            (Fraction(2), Fraction(1)),
        )
        self.assertEqual(model.constraints[0].rhs, Fraction(100))

    def test_rubrica_2_has_negative_rhs(self):
        model = get_example("rubrica_2").to_model()
        self.assertEqual(model.constraints[2].rhs, Fraction(-4))

    def test_rubrica_3_has_three_variables(self):
        model = get_example("rubrica_3").to_model()
        self.assertEqual(model.n_variables, 3)


class TestGetExampleFunction(unittest.TestCase):
    def test_unknown_example_raises(self):
        with self.assertRaises(KeyError):
            get_example("no_existe")

    def test_can_get_rubric_example_by_key(self):
        """Aunque no estén en la UI, los de rúbrica siguen accesibles por key"""
        example = get_example("rubrica_1")
        self.assertEqual(example.key, "rubrica_1")

class TestLargeExamples(unittest.TestCase):
    """Modelos grandes deterministas (Sprint 3, sección 7.3)."""

    def test_son_tres(self):
        self.assertEqual(len(LARGE_EXAMPLES), 3)

    def test_determinista(self):
        a = generate_large_example(10, 10, 42)
        b = generate_large_example(10, 10, 42)
        self.assertEqual(a.objective, b.objective)
        self.assertEqual(len(a.constraints), len(b.constraints))
        for ca, cb in zip(a.constraints, b.constraints):
            self.assertEqual(ca.coefficients, cb.coefficients)
            self.assertEqual(ca.relation, cb.relation)
            self.assertEqual(ca.rhs, cb.rhs)

    def test_dimensiones_correctas(self):
        for ex in LARGE_EXAMPLES:
            model = ex.to_model()
            n = model.n_variables
            self.assertLessEqual(n, 20)
            self.assertLessEqual(model.n_constraints, 20)
            for c in model.constraints:
                self.assertEqual(len(c.coefficients), n)

    def test_resuelven_sin_excepcion(self):
        from domain.solver.big_m_simplex import BigMSimplexSolver
        solver = BigMSimplexSolver()
        for ex in LARGE_EXAMPLES:
            with self.subTest(key=ex.key):
                s = solver.solve(ex.to_model())
                self.assertGreater(len(s.steps), 0)

if __name__ == "__main__":
    unittest.main()