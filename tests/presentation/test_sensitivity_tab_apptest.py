import os
import unittest
from fractions import Fraction as F

from streamlit.testing.v1 import AppTest

from domain.solver.big_m_simplex import BigMSimplexSolver
from domain.solver.solution import SolutionStatus
from domain.solver.solver_factory import SolverMethod
from domain.validation.parsing import validate_model_form
from utils.examples import get_example

_APP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "src",
    "presentation",
    "app.py",
)

VARIABLE_COLUMNS = (
    "Variable",
    "Valor Final",
    "Costo Reducido",
    "Coeficiente Objetivo",
    "Límite Inferior",
    "Límite Superior",
)
CONSTRAINT_COLUMNS = (
    "Restricción",
    "Valor Final",
    "Precio Sombra",
    "Lado Derecho",
    "Límite Inferior",
    "Límite Superior",
)


class TestSensitivityTab(unittest.TestCase):
    def test_muestra_las_columnas_y_20_filas_en_modelo_20x20(self):
        """Entrada: modelo de maximización 20x20 con restricciones xi = i,
        para i de 1 a 20.

        Salida esperada: la app no genera errores y muestra 20 filas en
        cada tabla, con las columnas definidas para variables y restricciones.
        Los límites infinitos se muestran como -∞ y +∞, y las interpretaciones
        aparecen en expansores al superar ocho filas.
        """
        size = 20
        constraints = []
        for row in range(size):
            coefficients = {
                f"x{column + 1}": "1" if column == row else "0"
                for column in range(size)
            }
            constraints.append(
                {**coefficients, "rel": "=", "rhs": str(row + 1)}
            )
        form = {
            "sense": "max",
            "n_variables": size,
            "objective": ["1"] * size,
            "constraints": constraints,
        }
        model, errors = validate_model_form(form)
        self.assertEqual(errors, [])

        solution = BigMSimplexSolver().solve(model)
        self.assertEqual(solution.status, SolutionStatus.OPTIMA)
        self.assertEqual(
            tuple(value for _, value in solution.values),
            tuple(F(i) for i in range(1, size + 1)),
        )

        at = AppTest.from_file(_APP, default_timeout=30)
        at.session_state["model_form"] = form
        at.session_state["form_version"] = 0
        at.session_state["model"] = model
        at.session_state["model_defined"] = True
        at.session_state["solutions"] = {SolverMethod.GRAN_M: solution}
        at.session_state["seccion_activa"] = ":material/query_stats: Sensibilidad"
        at.run()

        self.assertEqual(len(at.exception), 0)
        sensibilidad = at.tabs[2]
        tables = {
            tuple(frame.value.columns): frame.value
            for frame in sensibilidad.dataframe
        }
        self.assertEqual(tuple(tables[VARIABLE_COLUMNS].shape), (size, len(VARIABLE_COLUMNS)))
        self.assertEqual(
            tuple(tables[CONSTRAINT_COLUMNS].shape),
            (size, len(CONSTRAINT_COLUMNS)),
        )
        self.assertTrue(
            all(value == "-∞" for value in tables[VARIABLE_COLUMNS]["Límite Inferior"])
        )
        self.assertTrue(
            all(value == "+∞" for value in tables[VARIABLE_COLUMNS]["Límite Superior"])
        )
        expander_labels = [expander.label for expander in at.expander]
        self.assertIn("Interpretaciones de variables", expander_labels)
        self.assertIn("Interpretaciones de restricciones", expander_labels)

    def test_informa_cuando_no_hay_solucion_optima(self):
        """Entrada: el ejemplo rubrica_4, un modelo no factible resuelto con
        Gran M, precargado en el estado de la aplicación.

        Salida esperada: la app no genera errores y muestra un mensaje indicando
        que el modelo no tiene una solución óptima, en vez de mostrar el análisis.
        """
        example = get_example("rubrica_4")
        model = example.to_model()
        solution = BigMSimplexSolver().solve(model)

        at = AppTest.from_file(_APP, default_timeout=30)
        at.session_state["model_form"] = example.to_form()
        at.session_state["form_version"] = 0
        at.session_state["model"] = model
        at.session_state["model_defined"] = True
        at.session_state["solutions"] = {SolverMethod.GRAN_M: solution}
        at.session_state["seccion_activa"] = ":material/query_stats: Sensibilidad"
        at.run()

        self.assertEqual(len(at.exception), 0)

        mensajes = [info.value for info in at.tabs[2].info]
        self.assertTrue(
            any("no tiene una solución óptima" in texto for texto in mensajes)
        )

if __name__ == "__main__":
    unittest.main()

