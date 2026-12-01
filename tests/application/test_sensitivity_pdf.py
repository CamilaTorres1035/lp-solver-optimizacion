"""
Pruebas del análisis de sensibilidad (HU-11/12) dentro del PDF (HU-13).

Revisan las tablas y textos de application/sensitivity_tables, cuándo se agrega la sección al PDF y
cómo export_pdf consigue el informe (reutilizarlo, calcularlo o seguir sin él si falla). La última
prueba protege contra un error que impedía abrir la app: importar con el prefijo "src.".
"""
import pathlib
import unittest
from unittest import mock

from application.pdf.document import MODE_DIRECT, Bullets, Heading, Table, build_document
from application.sensitivity_tables import (
    EFFECTS_ROWS,
    active_summary,
    constraint_rows,
    interpretations,
    variable_rows,
)
from application.use_cases import export_pdf as export_module
from application.use_cases.analyze_sensitivity import analyze_sensitivity
from application.use_cases.export_pdf import export_pdf
from application.use_cases.solve_lp import solve_lp
from domain.sensitivity.interpretation import interpret_variable
from domain.solver.solver_factory import SolverMethod
from utils.examples import get_example
from utils.formatting import DECIMAL_MODE, FRACTION_MODE


def _wyndor():
    """Modelo de Wyndor y su informe de sensibilidad."""
    model = get_example("wyndor").to_model()
    return model, analyze_sensitivity(model)


def _headings(document):
    """Textos de todos los títulos del documento."""
    return [b.text for b in document.blocks if isinstance(b, Heading)]


class TestSensitivityTables(unittest.TestCase):
    """Filas y textos de sensibilidad (application/sensitivity_tables)."""

    def test_filas_de_variables_y_restricciones_de_wyndor(self):
        """
        Entrada: el informe de sensibilidad de Wyndor.
        Salida esperada: x1 con valor 2, costo reducido 0, coeficiente 3 y rango [0, 15/2]; x2 con límite
        superior +∞; precios sombra 0, 3/2 y 1; y R1 con límite superior +∞ (los valores del libro).
        """
        _, report = _wyndor()
        variables = variable_rows(report)
        self.assertEqual(variables[0], {
            "Variable": "x1", "Valor Final": "2", "Costo Reducido": "0",
            "Coeficiente Objetivo": "3", "Límite Inferior": "0", "Límite Superior": "15/2",
        })
        self.assertEqual(variables[1]["Límite Superior"], "+∞")
        constraints = constraint_rows(report)
        self.assertEqual([r["Precio Sombra"] for r in constraints], ["0", "3/2", "1"])
        self.assertEqual(constraints[0]["Límite Superior"], "+∞")

    def test_decimal_en_tablas(self):
        """
        Entrada: las mismas tablas en modo Decimal.
        Salida esperada: 15/2 -> 7.5 y 3/2 -> 1.5.
        """
        _, report = _wyndor()
        self.assertEqual(variable_rows(report, DECIMAL_MODE)[0]["Límite Superior"], "7.5")
        self.assertEqual(constraint_rows(report, DECIMAL_MODE)[1]["Precio Sombra"], "1.5")

    def test_activas_e_inactivas(self):
        """
        Entrada: Wyndor.
        Salida esperada: activas R2 y R3; inactiva R1 con holgura 2.
        """
        model, report = _wyndor()
        self.assertEqual(active_summary(report, model), (["R2", "R3"], ["R1 (holgura: 2)"]))

    def test_exceso_en_restricciones_mayor_o_igual(self):
        """
        Entrada: la dieta (tiene una restricción ≥ que no se cumple con igualdad).
        Salida esperada: "R3 (exceso: 0.3)": en una ≥ lo que sobra se llama exceso, no holgura.
        """
        model = get_example("min_dieta").to_model()
        _, inactive = active_summary(analyze_sensitivity(model), model, DECIMAL_MODE)
        self.assertEqual(inactive, ["R3 (exceso: 0.3)"])

    def test_interpretaciones_respetan_el_formato(self):
        """
        Entrada: las interpretaciones de Wyndor en Decimal y en Fracción.
        Salida esperada: en Decimal sin \\frac y con 7.5; en Fracción con \\frac{15}{2} e idénticas a las
        de la pantalla.
        """
        model, report = _wyndor()
        variables, constraints = interpretations(report, model, DECIMAL_MODE)
        self.assertNotIn(r"\frac", " ".join(variables + constraints))
        self.assertIn("7.5", variables[0])
        variables, _ = interpretations(report, model, FRACTION_MODE)
        self.assertIn(r"\frac{15}{2}", variables[0])
        self.assertEqual(variables[0], report.variables[0].interpretation)   # igual a la pantalla

    def test_interpretacion_sin_formato_sigue_en_fraccion(self):
        """El parámetro nuevo es opcional: las llamadas del analizador no cambian."""
        from fractions import Fraction as F
        text = interpret_variable("x1", F(2), F(0), F(3), F(0), F(15, 2))
        self.assertIn(r"\frac{15}{2}", text)

    def test_sintesis_de_efectos(self):
        """
        Entrada: la tabla fija de síntesis de efectos.
        Salida esperada: 3 filas; cambiar un bᵢ cambia la solución.
        """
        self.assertEqual(len(EFFECTS_ROWS), 3)
        self.assertEqual(EFFECTS_ROWS[2]["Solución (X*)"], "Cambia")


class TestSensitivityInDocument(unittest.TestCase):
    """Cuándo el PDF lleva la sección de sensibilidad."""

    def test_solucion_optima_lleva_la_seccion(self):
        """
        Entrada: Wyndor óptimo con su informe, en modo Directa.
        Salida esperada: las secciones Análisis de sensibilidad, Variables, Restricciones, Síntesis de
        efectos y Notas, después de "Solución final", con las activas R2 y R3 y la tabla de efectos.
        """
        model, report = _wyndor()
        solution = solve_lp(model, SolverMethod.GRAN_M)
        doc = build_document(model, solution, method_label="Gran M", mode=MODE_DIRECT,
                             sensitivity=report)
        headings = _headings(doc)
        for section in ("Análisis de sensibilidad", "Variables", "Restricciones",
                        "Síntesis de efectos", "Notas de sensibilidad"):
            self.assertIn(section, headings)
        self.assertGreater(headings.index("Análisis de sensibilidad"), headings.index("Solución final"))
        bullets = " ".join(line for b in doc.blocks if isinstance(b, Bullets) for line in b.lines)
        self.assertIn("**Activas**: R2, R3", bullets)
        self.assertIn(EFFECTS_ROWS, [b.rows for b in doc.blocks if isinstance(b, Table)])

    def test_sin_informe_no_hay_seccion(self):
        """
        Entrada: Wyndor sin informe de sensibilidad.
        Salida esperada: el PDF no tiene la sección.
        """
        model, _ = _wyndor()
        solution = solve_lp(model, SolverMethod.GRAN_M)
        doc = build_document(model, solution, method_label="Gran M", mode=MODE_DIRECT)
        self.assertNotIn("Análisis de sensibilidad", _headings(doc))

    def test_no_optima_no_lleva_sensibilidad_aunque_haya_informe(self):
        """
        Entrada: un modelo no factible, pasando de todas formas un informe.
        Salida esperada: sin la sección (la sensibilidad solo tiene sentido con un óptimo).
        """
        _, report = _wyndor()
        model = get_example("no_factible_wyndor").to_model()
        solution = solve_lp(model, SolverMethod.GRAN_M)
        doc = build_document(model, solution, method_label="Gran M", sensitivity=report)
        self.assertNotIn("Análisis de sensibilidad", _headings(doc))


class TestExportWithSensitivity(unittest.TestCase):
    """Cómo consigue export_pdf el informe de sensibilidad."""

    def test_reutiliza_el_informe_de_la_pestana(self):
        """
        Entrada: exportar pasando el informe que ya calculó la pestaña.
        Salida esperada: no se vuelve a calcular (analyze_sensitivity no se llama).
        """
        model, report = _wyndor()
        solution = solve_lp(model, SolverMethod.GRAN_M)
        with mock.patch.object(export_module, "analyze_sensitivity") as analyze:
            result = export_pdf(model, solution, method_label="Gran M", mode=MODE_DIRECT,
                                number_format=FRACTION_MODE, sensitivity=report)
        analyze.assert_not_called()
        self.assertTrue(result.data.startswith(b"%PDF"))

    def test_la_calcula_si_no_existe(self):
        """
        Entrada: exportar el método gráfico sin informe.
        Salida esperada: se calcula una vez con el modelo.
        """
        model, report = _wyndor()
        solution = solve_lp(model, SolverMethod.GRAFICO)      # también para el método gráfico
        with mock.patch.object(export_module, "analyze_sensitivity", return_value=report) as analyze:
            export_pdf(model, solution, method_label="Gráfico", mode=None,
                       number_format=FRACTION_MODE, with_math=False)
        analyze.assert_called_once_with(model)

    def test_no_la_calcula_si_no_hay_optimo(self):
        """
        Entrada: exportar un modelo no factible.
        Salida esperada: no se intenta calcular la sensibilidad.
        """
        model = get_example("no_factible_wyndor").to_model()
        solution = solve_lp(model, SolverMethod.GRAN_M)
        with mock.patch.object(export_module, "analyze_sensitivity") as analyze:
            export_pdf(model, solution, method_label="Gran M", mode=MODE_DIRECT,
                       number_format=FRACTION_MODE, with_math=False)
        analyze.assert_not_called()

    def test_si_la_sensibilidad_falla_el_pdf_sale_igual(self):
        """
        Entrada: analyze_sensitivity falla a propósito (ValueError).
        Salida esperada: un aviso en el log y el PDF se genera igual, sin esa sección.
        """
        model, _ = _wyndor()
        solution = solve_lp(model, SolverMethod.GRAN_M)
        with mock.patch.object(export_module, "analyze_sensitivity", side_effect=ValueError("x")), \
                self.assertLogs("application.use_cases.export_pdf", level="WARNING"):
            result = export_pdf(model, solution, method_label="Gran M", mode=MODE_DIRECT,
                                number_format=FRACTION_MODE, with_math=False)
        self.assertTrue(result.data.startswith(b"%PDF"))


class TestImports(unittest.TestCase):
    """Que ningún archivo importe con el prefijo src."""

    def test_nadie_importa_con_el_prefijo_src(self):
        """`from src.domain...` solo funciona si se arranca desde la raíz con `python -m`;
        con `streamlit run` la app no abre (ModuleNotFoundError: No module named 'src')."""
        root = pathlib.Path(__file__).resolve().parents[2] / "src"
        offenders = [str(p.relative_to(root)) for p in root.rglob("*.py")
                     if any(line.lstrip().startswith(("from src.", "import src."))
                            for line in p.read_text(encoding="utf-8").splitlines())]
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
