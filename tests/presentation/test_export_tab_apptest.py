"""
Pruebas de integración de la pestaña Exportar (HU-13) con AppTest.

El PDF se genera al pulsar el botón (una función diferida que Streamlit ejecuta aparte), así que aquí se
comprueba sobre todo lo que se ve; el contenido del PDF se prueba en tests/application/test_export_pdf.py.
La última prueba sí ejecuta la función del botón, como lo haría Streamlit, para probar la descarga de
punta a punta.

Las pestañas son perezosas desde el PR #17 (solo se dibuja la que está abierta): por eso se resuelve en
Resolver y luego se abre Exportar.
"""
import threading
import unittest
from unittest import mock

from streamlit.runtime.media_file_manager import MediaFileManager

from domain.solver.solver_factory import SolverMethod
from streamlit.testing.v1 import AppTest
from tests.presentation.test_solve_tab_apptest import _APP, _example_app, _solve_gran_m

_TAB_RESOLVER = ":material/play_arrow: Resolver"
_TAB_EXPORTAR = ":material/download: Exportar"


def _go_to(at, tab):
    """Abre una pestaña (escribe la pestaña activa en el estado) y vuelve a ejecutar la app."""
    at.session_state["seccion_activa"] = tab
    at.run()
    return at


def _download_buttons(at):
    """Los botones "Descargar PDF" visibles."""
    return [b for b in at.get("download_button") if b.proto.label == "Descargar PDF"]


def _export_radios(at):
    """Los selectores de la pestaña Exportar visibles, por clave."""
    return {r.key: r for r in at.radio if r.key in ("export_method", "export_mode")}


def _solve_with(at, method):
    """Resuelve con el método dado en la pestaña Resolver y abre la pestaña Exportar."""
    _go_to(at, _TAB_RESOLVER)
    at.radio(key="solve_method").set_value(method).run()
    next(b for b in at.button if b.label == "Resolver").click().run()
    return _go_to(at, _TAB_EXPORTAR)


class TestExportTab(unittest.TestCase):
    """Lo que muestra la pestaña Exportar en cada situación y el botón de descarga."""

    def test_sin_resolver_no_hay_boton(self):
        """
        Entrada: Wyndor confirmado pero sin resolver, en la pestaña Exportar.
        Salida esperada: sin errores, sin botón de descarga y con el aviso "Resuelve el modelo...".
        """
        at = _go_to(_example_app("wyndor"), _TAB_EXPORTAR)
        self.assertFalse(at.exception)
        self.assertEqual(_download_buttons(at), [])
        self.assertTrue(any("Resuelve el modelo" in i.value for i in at.info))

    def test_gran_m_muestra_boton_y_modo(self):
        """
        Entrada: Wyndor resuelto con Gran M.
        Salida esperada: un botón "Descargar PDF" que no vuelve a ejecutar la página al pulsarlo, el
        selector de contenido en "Paso a paso" y sin selector de resultado (solo hay uno).
        """
        at = _go_to(_solve_gran_m(_example_app("wyndor")), _TAB_EXPORTAR)
        self.assertFalse(at.exception)
        buttons = _download_buttons(at)
        self.assertEqual(len(buttons), 1)
        self.assertFalse(buttons[0].proto.ignore_rerun)       # ahora hay callback (toast): la app se re-ejecuta tras descargar       # descargar no vuelve a ejecutar la app
        radios = _export_radios(at)
        self.assertEqual(radios["export_mode"].value, "Paso a paso")
        self.assertNotIn("export_method", radios)            # solo hay un resultado

    def test_modo_por_defecto_sigue_al_de_resolver(self):
        """
        Entrada: resolver Wyndor en modo Directa y abrir Exportar.
        Salida esperada: el selector de contenido arranca en "Directa".
        """
        at = _example_app("wyndor")
        at.run()
        at.radio(key="solve_method").set_value(SolverMethod.GRAN_M).run()
        at.radio(key="solve_mode").set_value("Directa").run()
        next(b for b in at.button if b.label == "Resolver").click().run()
        _go_to(at, _TAB_EXPORTAR)
        self.assertEqual(_export_radios(at)["export_mode"].value, "Directa")

    def test_grafico_sin_selector_de_modo_y_dos_resultados(self):
        """
        Entrada: resolver con el método gráfico y después también con Gran M.
        Salida esperada: con solo el gráfico no hay selector de contenido; con los dos aparece el selector
        "Resultado a exportar" y un solo botón de descarga.
        """
        at = _example_app("wyndor")
        at.run()
        _solve_with(at, SolverMethod.GRAFICO)
        self.assertNotIn("export_mode", _export_radios(at))
        _solve_with(at, SolverMethod.GRAN_M)
        radios = _export_radios(at)
        self.assertIn("export_method", radios)               # se elige cuál exportar
        self.assertEqual(len(_download_buttons(at)), 1)


    def test_pulsar_descargar_genera_el_pdf_en_otro_hilo_y_lo_guarda_en_cache(self):
        """
        Ejecuta la función del botón como lo hace Streamlit al pulsarlo (MediaFileManager.execute_deferred, en otro hilo). Usa detalles internos de Streamlit 1.66 (versión fija): si cambian, la prueba se omite.
        """
        managers = []
        original_init = MediaFileManager.__init__

        def spy_init(self, *args, **kwargs):
            """Crea el MediaFileManager normal y lo guarda para poder ejecutar la descarga después."""
            original_init(self, *args, **kwargs)
            managers.append(self)

        with mock.patch.object(MediaFileManager, "__init__", spy_init):
            at = _go_to(_solve_gran_m(_example_app("wyndor")), _TAB_EXPORTAR)
        file_id = _download_buttons(at)[0].proto.deferred_file_id
        manager = next((m for m in reversed(managers)
                        if file_id in getattr(m, "_deferred_callables", {})), None)
        if manager is None or not hasattr(manager, "_storage"):
            self.skipTest("cambió la API interna de descargas de Streamlit")

        result = {}
        worker = threading.Thread(target=lambda: result.update(url=manager.execute_deferred(file_id)))
        worker.start()
        worker.join(timeout=60)
        stored = manager._storage.get_file(result["url"].rsplit("/", 1)[-1].split(".")[0])
        self.assertTrue(stored.content.startswith(b"%PDF"))
        self.assertEqual(stored.mimetype, "application/pdf")
        self.assertEqual(stored.filename, "procedimiento_gran_m_paso_a_paso.pdf")
        self.assertEqual(len(at.session_state["pdf_cache"]), 1)   # la segunda descarga no regenera

class TestGuardarJson(unittest.TestCase):
    """HU-14: el botón de guardar JSON depende del modelo, no de la solución."""

    def test_json_disponible_sin_resolver(self):
        at = _go_to(_example_app("wyndor"), _TAB_EXPORTAR)   # confirmado, sin solución
        self.assertFalse(at.exception)
        botones = [b for b in at.get("download_button")
                   if b.proto.label == "Guardar problema (JSON)"]
        self.assertEqual(len(botones), 1)
        self.assertFalse(botones[0].proto.disabled)
        self.assertEqual(_download_buttons(at), [])          # el PDF sí exige resolver

    def test_json_no_disponible_sin_modelo(self):
        at = AppTest.from_file(_APP, default_timeout=60)
        at.session_state["seccion_activa"] = _TAB_EXPORTAR
        at.run()
        self.assertFalse(at.exception)
        botones = [b for b in at.get("download_button")
                   if b.proto.label == "Guardar problema (JSON)"]
        self.assertEqual(botones, [])
        self.assertTrue(any("Confirma un modelo" in i.value for i in at.info))

if __name__ == "__main__":
    unittest.main()
