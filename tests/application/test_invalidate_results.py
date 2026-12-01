"""Pruebas del caso de uso invalidate_results (HU-05). Sin Streamlit: dict plano."""
import unittest
from types import SimpleNamespace

from application.use_cases.invalidate_results import (
    discard_stale_results,
    invalidate_results,
)
from application.use_cases.save_load_json import export_model_json, load_model_json
from utils.examples import get_example


def _state(model, fingerprint):
    return {
        "model_defined": True,
        "model": model,
        "solutions": {"gran_m": SimpleNamespace(model_fingerprint=fingerprint)},
        "sensitivity": None,
        "current_step": 3,
        "results_invalidated": False,
    }


class TestInvalidateResults(unittest.TestCase):
    def test_descarta_modelo_y_derivados(self):
        model = ("wyndor", 1)
        state = _state(model, hash(model))
        invalidate_results(state)
        self.assertFalse(state["model_defined"])
        self.assertIsNone(state["model"])
        self.assertEqual(state["solutions"], {})
        self.assertIsNone(state["sensitivity"])
        self.assertEqual(state["current_step"], 0)
        self.assertEqual(state["pdf_cache"], {})          # HU-13: los PDF dependen del modelo

    def test_activa_aviso_solo_si_habia_resultados(self):
        model = ("wyndor", 1)
        state = _state(model, hash(model))
        invalidate_results(state)
        self.assertTrue(state["results_invalidated"])

    def test_sin_resultados_previos_no_hay_aviso(self):
        state = {"model_defined": True, "model": ("m",), "solutions": {},
                 "sensitivity": None, "current_step": 0}
        invalidate_results(state)
        self.assertFalse(state.get("results_invalidated", False))

    def test_sensitivity_sola_tambien_activa_aviso(self):
        state = {"solutions": {}, "sensitivity": object(), "current_step": 0}
        invalidate_results(state)
        self.assertTrue(state["results_invalidated"])

    def test_funciona_con_state_vacio(self):
        state = {}
        invalidate_results(state)
        self.assertEqual(state["solutions"], {})
        self.assertEqual(state["current_step"], 0)


class TestDiscardStaleResults(unittest.TestCase):
    def test_huellas_coinciden_no_toca_nada(self):
        model = ("wyndor", 1)
        state = _state(model, hash(model))
        discard_stale_results(state)
        self.assertTrue(state["model_defined"])
        self.assertEqual(len(state["solutions"]), 1)
        self.assertEqual(state["current_step"], 3)
        self.assertFalse(state["results_invalidated"])

    def test_huella_distinta_descarta_pero_conserva_modelo(self):
        model = ("wyndor", 2)
        state = _state(model, hash(model) + 1)  # huella vieja, garantizado distinta
        discard_stale_results(state)
        self.assertTrue(state["model_defined"])
        self.assertEqual(state["model"], model)
        self.assertEqual(state["solutions"], {})
        self.assertEqual(state["current_step"], 0)
        self.assertTrue(state["results_invalidated"])

    def test_sin_modelo_o_sin_soluciones_es_no_op(self):
        cases = [{}, {"model": ("m",), "solutions": {}},
                 {"model": None,
                  "solutions": {"m": SimpleNamespace(model_fingerprint=1)}}]
        for state in cases:
            with self.subTest(state=state):
                before = dict(state)
                discard_stale_results(state)
                self.assertEqual(state, before)

class TestContratoConModelTab(unittest.TestCase):
    """El form de load_model_json debe tener la misma forma que LPExample.to_form()."""

    def test_mismas_claves_que_to_form(self):
        ex = get_example("wyndor")
        form, errors = load_model_json(export_model_json(ex.to_model()).data)
        self.assertEqual(errors, [])
        referencia = ex.to_form()
        self.assertEqual(set(form), set(referencia))                 # sense, n_variables, objective, constraints
        self.assertEqual(len(form["objective"]), form["n_variables"])
        self.assertEqual(len(form["constraints"]), len(referencia["constraints"]))
        for fila, esperada in zip(form["constraints"], referencia["constraints"]):
            self.assertEqual(set(fila), set(esperada))               # x1..xn, rel, rhs
            self.assertTrue(all(isinstance(v, str) for v in fila.values()))

if __name__ == "__main__":
    unittest.main()