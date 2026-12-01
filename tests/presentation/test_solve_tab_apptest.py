"""
Pruebas de integración de la pestaña Resolver con streamlit.testing (AppTest).

Cubren lo que no se puede probar con funciones puras:
- HU-08: botones y deslizador muestran siempre la misma iteración, y navegar NO vuelve a ejecutar el solver
- HU-15: Directa no muestra iteraciones; cambiar de modo no vuelve a resolver
- Casos borde: una sola iteración (sin deslizador) y no acotado

El solver se espía con mock.patch(wraps=...) para contar cuántas veces se ejecuta
"""
import os
import unittest
from unittest import mock

from streamlit.testing.v1 import AppTest

import presentation.tabs.solve_tab as solve_tab
from domain.model.lp_model import build_model
from domain.solver.solver_factory import SolverMethod
from utils.examples import get_example

_APP = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "src", "presentation", "app.py",
)


def _app_with_model(form, model):
    """App con el modelo ya confirmado (como si el usuario hubiera pulsado Confirmar)."""
    at = AppTest.from_file(_APP, default_timeout=30)
    at.session_state["model_form"] = form
    at.session_state["form_version"] = 0
    at.session_state["model"] = model
    at.session_state["model_defined"] = True
    return at


def _example_app(key):
    """App con un ejemplo de la app ya confirmado como modelo."""
    ex = get_example(key)
    return _app_with_model(ex.to_form(), ex.to_model())


def _solve_gran_m(at):
    """Ejecuta la app, elige Gran M y pulsa Resolver."""
    at.run()
    at.radio(key="solve_method").set_value(SolverMethod.GRAN_M).run()
    next(b for b in at.button if b.label == "Resolver").click().run()
    return at


def _markdown(at):
    """Textos de todos los st.markdown visibles."""
    return [m.value for m in at.markdown]


def _title(at):
    """Título de la iteración visible (el markdown que empieza con **Iteración)."""
    return next(v for v in _markdown(at) if v.startswith("**Iteración"))


def _slider(at):
    """Valor actual del deslizador de iteraciones."""
    return at.slider(key="nav_slider").value

def _columnas(at):
    """Nombres de columna de cada st.dataframe visible (AppTest los expone como pandas)."""
    return [tuple(df.value.columns) for df in at.dataframe]


def _columnas_tabla(at):
    """Nombres de columna de cada st.table visible (holgura o exceso)."""
    return [tuple(t.value.columns) for t in at.table]

class TestNavegacion(unittest.TestCase):
    """
    Navegación entre iteraciones de Wyndor (HU-08) y selector de modo (HU-15).
    Cada prueba empieza con Wyndor ya resuelto por Gran M y con un espía sobre solve_lp.
    """

    def setUp(self):
        """Espía solve_lp (sigue funcionando, pero cuenta las llamadas) y resuelve Wyndor."""
        patcher = mock.patch.object(solve_tab, "solve_lp", wraps=solve_tab.solve_lp)
        self.spy = patcher.start()
        self.addCleanup(patcher.stop)
        self.at = _solve_gran_m(_example_app("wyndor"))

    def assertShowing(self, index, title):
        """
        Comprueba que se ve la iteración `index`: en el estado, en el deslizador, en el título y en el texto "Iteración k de 2".
        """
        self.assertEqual(self.at.session_state["current_step"], index)
        self.assertEqual(_slider(self.at), index)
        self.assertEqual(_title(self.at), f"**{title}**")
        self.assertIn(f"Iteración {index} de 2", " ".join(_markdown(self.at)))

    def test_por_defecto_paso_a_paso_en_la_iteracion_0(self):
        """
        Entrada: Wyndor recién resuelto.
        Salida esperada: sin errores, modo Paso a paso, iteración 0 visible, un solo tableau y el botón
        "Anterior" deshabilitado.
        """
        self.assertEqual(len(self.at.exception), 0)
        self.assertEqual(self.at.radio(key="solve_mode").value, "Paso a paso")
        self.assertShowing(0, "Iteración 0: entra x2, sale S2")
        self.assertEqual(len(self.at.get("html")), 1)            # un solo tableau visible
        self.assertTrue(self.at.button(key="nav_prev").disabled)

    def test_botones_y_deslizador_sincronizados_sin_resolver_de_nuevo(self):
        """
        Entrada: Siguiente, deslizador en 2, Anterior, Primera y Última.
        Salida esperada: después de cada acción, botones, deslizador y título muestran la misma iteración,
        y el solver se ejecutó una sola vez (navegar no vuelve a resolver).
        """
        self.at.button(key="nav_next").click().run()
        self.assertShowing(1, "Iteración 1: entra x1, sale S3")

        self.at.slider(key="nav_slider").set_value(2).run()
        self.assertShowing(2, "Iteración 2: tableau final")
        self.assertTrue(self.at.button(key="nav_next").disabled)

        self.at.button(key="nav_prev").click().run()
        self.assertShowing(1, "Iteración 1: entra x1, sale S3")

        self.at.button(key="nav_first").click().run()
        self.assertShowing(0, "Iteración 0: entra x2, sale S2")

        self.at.button(key="nav_last").click().run()
        self.assertShowing(2, "Iteración 2: tableau final")

        self.assertEqual(self.spy.call_count, 1)                 # solo el clic en Resolver

    def test_modo_directa_no_muestra_iteraciones_ni_resuelve(self):
        """
        Entrada: ir a la iteración 1, cambiar a Directa y volver a Paso a paso.
        Salida esperada: en Directa no hay tableau, ni deslizador, ni títulos de iteración; sí el vector en
        LaTeX y la tabla de holguras. Al volver, sigue en la iteración 1. El solver corrió una sola vez.
        """
        self.at.button(key="nav_next").click().run()
        self.at.radio(key="solve_mode").set_value("Directa").run()
        self.assertEqual(len(self.at.exception), 0)
        self.assertEqual(len(self.at.get("html")), 0)
        self.assertEqual(len(self.at.slider), 0)
        self.assertFalse(any(v.startswith("**Iteración") for v in _markdown(self.at)))
        # Solución final: con 2 variables el vector va en LaTeX (no tabla) + holgura o exceso en st.table; sin tableau
        self.assertEqual(len(self.at.dataframe), 0)
        self.assertIn("$x_{1} = 2$, $x_{2} = 6$", _markdown(self.at))
        self.assertEqual(_columnas_tabla(self.at), [("Restricción", "Expresión", "Tipo", "Valor")])
        self.assertEqual(self.spy.call_count, 1)

        # Al volver, se conserva la iteración que se estaba viendo
        self.at.radio(key="solve_mode").set_value("Paso a paso").run()
        self.assertShowing(1, "Iteración 1: entra x1, sale S3")
        self.assertEqual(self.spy.call_count, 1)

    def test_el_modo_se_conserva_al_pasar_por_el_grafico(self):
        """
        Entrada: elegir Directa, cambiar al método gráfico (el selector de modo desaparece) y volver a Gran M.
        Salida esperada: el selector vuelve con Directa (no se pierde la elección).
        """
        self.at.radio(key="solve_mode").set_value("Directa").run()
        self.at.radio(key="solve_method").set_value(SolverMethod.GRAFICO).run()
        self.assertEqual(len([r for r in self.at.radio if r.key == "solve_mode"]), 0)
        self.at.radio(key="solve_method").set_value(SolverMethod.GRAN_M).run()
        self.assertEqual(self.at.radio(key="solve_mode").value, "Directa")


class TestCasosBorde(unittest.TestCase):
    """Casos borde de la pestaña Resolver."""

    def test_una_sola_iteracion_no_dibuja_deslizador(self):
        """
        Entrada: un modelo cuyo tableau inicial ya es óptimo (max −x1 con x1 ≤ 4).
        Salida esperada: sin errores, sin deslizador (fallaría con mínimo = máximo), el texto
        "Iteración 0 de 0" y el título "tableau final".
        """
        model = build_model("max", ["-1"], [
            {"coefficients": ["1"], "relation": "<=", "rhs": "4"}])
        form = {"sense": "max", "n_variables": 1, "objective": ["-1"],
                "constraints": [{"x1": "1", "rel": "<=", "rhs": "4"}]}
        at = _solve_gran_m(_app_with_model(form, model))
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(len(at.slider), 0)
        self.assertTrue(any("Iteración 0 de 0" in c.value for c in at.caption))
        self.assertEqual(_title(at), "**Iteración 0: tableau final**")

    def test_no_acotado_muestra_la_columna_que_entra(self):
        """
        Entrada: rubrica_5 (no acotado), en la última iteración.
        Salida esperada: el título dice "no se pivotea" y la columna que intentó entrar está resaltada.
        """
        at = _solve_gran_m(_example_app("rubrica_5"))
        at.button(key="nav_last").click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertIn("no se pivotea", _title(at))
        self.assertIn('class="lp-col"', at.get("html")[0].proto.body)

    def test_grafico_sin_selector_de_modo_y_con_holguras(self):
        """
        Entrada: Wyndor resuelto con el método gráfico.
        Salida esperada: sin selector de modo; la tabla de vértices, el vector en LaTeX y la tabla de
        holguras, con la expresión "x₁ ≤ 4" (sin términos 0·x₂ ni coeficientes 1).
        """
        at = _example_app("wyndor")
        at.run()
        next(b for b in at.button if b.label == "Resolver").click().run()
        self.assertEqual(len(at.exception), 0)
        self.assertEqual(len([r for r in at.radio if r.key == "solve_mode"]), 0)
        # Vértices en st.dataframe; vector en LaTeX (2 variables); holgura o exceso en st.table
        self.assertEqual(len(at.dataframe), 1)
        self.assertTrue(any("Vértice" in c for c in _columnas(at)))
        self.assertIn("$x_{1} = 2$, $x_{2} = 6$", _markdown(at))
        self.assertEqual(len(at.table), 1)
        expresiones = list(at.table[0].value["Expresión"])
        self.assertEqual(expresiones[0], "x₁ ≤ 4")                # sin '0·x₂' ni '1·x₁'

    def test_justificacion_en_vinetas(self):
        """
        Entrada: Wyndor resuelto en Paso a paso.
        Salida esperada: la justificación en viñetas con LaTeX (Entra x2, la razón 12/2 = 6 como mínima) y
        la forma estándar visible.
        """
        at = _solve_gran_m(_example_app("wyndor"))
        texto = " ".join(i.value for i in at.info)
        self.assertIn("**Entra $x_{2}$**", texto)
        self.assertIn(r"$\frac{12}{2} = 6$ ← **mínima**", texto)
        self.assertTrue(any("$x_{1} + S_{1} = 4$" in m for m in _markdown(at)))   # forma estándar

    def test_modelo_grande_tabla_y_expansor(self):
        """
        Entrada: el ejemplo de 20×20.
        Salida esperada: sin errores, la forma estándar dentro de un expansor ("20 ecuaciones") y, si es
        óptimo, el vector en tabla (más de 6 variables).
        """
        at = _solve_gran_m(_example_app("grande_20x20"))
        self.assertEqual(len(at.exception), 0)
        self.assertTrue(any("20 ecuaciones" in e.label for e in at.expander))
        if at.session_state["solutions"][SolverMethod.GRAN_M].status.value == "Óptima":
            self.assertIn(("Variable", "Valor"), _columnas(at))      # n = 20 > 6: tabla

    def test_minimizacion_con_m(self):
        """
        Entrada: la dieta (minimización con artificiales).
        Salida esperada: el tableau muestra "−Z" y el coeficiente con M "-11/10 M + 2/5".
        """
        at = _solve_gran_m(_example_app("min_dieta"))
        self.assertEqual(len(at.exception), 0)
        body = at.get("html")[0].proto.body
        self.assertIn("−Z", body)
        self.assertIn("-11/10 M + 2/5", body)


if __name__ == "__main__":
    unittest.main()
