"""Pruebas de la ejecución perezosa de pestañas (decisión 14, T6)."""
import os
import unittest

from streamlit.testing.v1 import AppTest

from domain.solver.solver_factory import SolverMethod
from utils.examples import get_example

_APP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "src", "presentation", "app.py",
)
_TAB_MODELO = ":material/edit_note: Definir Modelo"
_TAB_RESOLVER = ":material/play_arrow: Resolver"


def _app(key):
    ex = get_example(key)
    at = AppTest.from_file(_APP, default_timeout=180)
    at.session_state["model_form"] = ex.to_form()
    at.session_state["form_version"] = 0
    at.session_state["model"] = ex.to_model()
    at.session_state["model_defined"] = True
    return at


def _ir_a(at, pestana):
    at.session_state["seccion_activa"] = pestana
    at.run()


class TestPestanaPerezosa(unittest.TestCase):

    def test_con_modelo_confirmado_abre_en_resolver_sin_dibujar_el_formulario(self):
        at = _app("grande_20x20")
        at.run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(len(at.text_input), 0)
        self.assertEqual(len(at.radio(key="solve_method").options), 2)

    def test_sin_modelo_confirmado_abre_en_definir_modelo(self):
        at = AppTest.from_file(_APP, default_timeout=60)
        at.run()
        self.assertEqual(len(at.exception), 0)
        self.assertGreater(len(at.text_input), 0)

    def test_las_cuatro_pestanas_siguen_visibles(self):
        at = _app("wyndor")
        at.run()
        self.assertEqual(len(at.tabs), 4)

    def test_volver_al_formulario_dibuja_todos_los_campos_y_conserva_los_datos(self):
        at = _app("grande_20x20")
        at.run()
        _ir_a(at, _TAB_MODELO)
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(len(at.text_input), 20 + 20 * (20 + 1))
        self.assertTrue(at.session_state["model_defined"])  # no se invalidó al volver
        self.assertEqual(
            at.session_state["model_form"]["constraints"][2]["x7"],
            get_example("grande_20x20").to_form()["constraints"][2]["x7"],
        )

    def test_el_metodo_elegido_sobrevive_a_visitar_otra_pestana(self):
        at = _app("wyndor")
        at.run()
        at.radio(key="solve_method").set_value(SolverMethod.GRAN_M).run()
        next(b for b in at.button if b.label == "Resolver").click().run()
        _ir_a(at, _TAB_MODELO)
        _ir_a(at, _TAB_RESOLVER)
        self.assertEqual(at.radio(key="solve_method").value, SolverMethod.GRAN_M)
        self.assertEqual(at.session_state["current_step"], 0)
        self.assertEqual(len(at.session_state["solutions"]), 1)  # la solución sigue vigente


if __name__ == "__main__":
    unittest.main()