"""Pruebas de HU-13: exportar el procedimiento en PDF (sin Streamlit)."""
import time
import unittest
from unittest import mock

from application.pdf import renderer
from application.pdf.document import (
    MODE_DIRECT,
    MODE_STEP_BY_STEP,
    Bullets,
    Figure,
    Heading,
    Paragraph,
    Table,
    Tableau,
    build_document,
    document_file_name,
)
from application.pdf.math_layout import (
    latex_to_mathtext,
    latex_to_plain,
    layout_math,
    math_available,
)
from application.pdf.tableau_pdf import FIXED_COLUMNS, FONT_SIZE, split_columns
from application.use_cases.export_pdf import export_pdf, pdf_cache_key
from application.use_cases.solve_lp import solve_lp
from domain.solver.solver_factory import SolverMethod
from utils.examples import ALL_EXAMPLES, get_example
from utils.formatting import DECIMAL_MODE, FRACTION_MODE

_LABELS = {SolverMethod.GRAN_M: "Gran M", SolverMethod.GRAFICO: "Gráfico"}


def _solve(key, method=SolverMethod.GRAN_M):
    model = get_example(key).to_model()
    return model, solve_lp(model, method)


def _text_of(document) -> str:
    """Todo el texto de los bloques (para buscar fórmulas y títulos)."""
    parts = []
    for block in document.blocks:
        if isinstance(block, (Heading, Paragraph)):
            parts.append(block.text)
        elif isinstance(block, Bullets):
            parts.extend(block.lines)
        elif isinstance(block, Table):
            parts.extend(" ".join(row) for row in block.rows)
    return "\n".join(parts)


def _headings(document):
    return [b.text for b in document.blocks if isinstance(b, Heading)]


class TestLatexTranslation(unittest.TestCase):
    def test_le_ge_a_mathtext_sin_tocar_left(self):
        rows = latex_to_mathtext(r"\left(x_{1}\right) \le 3 \ge 1")
        self.assertEqual(rows, [r"\left(x_{1}\right) \leq 3 \geq 1"])

    def test_aligned_se_parte_en_renglones(self):
        rows = latex_to_mathtext(r"Z = \begin{aligned}&3x_{1} + x_{2}\\&+ x_{3}\end{aligned}")
        self.assertEqual(len(rows), 2)
        self.assertNotIn("&", "".join(rows))

    def test_texto_plano(self):
        plain = latex_to_plain(r"\frac{3}{2}x_{1} \le \text{?}")
        self.assertIn("3/2", plain)
        self.assertIn("x1", plain)
        self.assertIn("≤", plain)
        self.assertNotIn("\\", plain)


class TestDrawMath(unittest.TestCase):
    @unittest.skipUnless(math_available(), "requiere matplotlib")
    def test_dibujar_una_fraccion_no_cambia_colores_ni_fuente(self):
        """La raya de una fracción se rellena con el color del texto; si ese relleno se quedaba
        puesto, la tabla de holguras que venía después salía con las filas en negro."""
        from fpdf import FPDF

        from application.pdf.math_layout import draw_math

        pdf = FPDF(unit="pt")
        pdf.add_page()
        pdf.set_font("Helvetica", "", 9)
        before = (pdf.fill_color, pdf.text_color, pdf.font_family, pdf.font_size_pt)
        layout = layout_math(r"x_{1} = \frac{15}{2}")
        self.assertTrue(layout.rects)                       # sí tiene raya de fracción
        draw_math(pdf, layout, 40, 100)
        self.assertEqual((pdf.fill_color, pdf.text_color, pdf.font_family, pdf.font_size_pt), before)


class TestSplitColumns(unittest.TestCase):
    def test_tableau_ancho_se_parte_en_bloques_que_caben(self):
        widths = [20.0, 24.0] + [40.0] * 63          # 65 columnas, como un 20×20 con holguras y artificiales
        usable = 770.0                               # A4 apaisado menos márgenes
        blocks = split_columns(widths, usable)
        self.assertGreaterEqual(len(blocks), 2)
        fixed = sum(widths[i] for i in FIXED_COLUMNS)
        for block in blocks:
            self.assertTrue(block)
            self.assertLessEqual(fixed + sum(widths[j] for j in block), usable)
            self.assertFalse(set(block) & set(FIXED_COLUMNS))   # Ec # y VB se repiten aparte
        moving = [j for block in blocks for j in block]
        self.assertEqual(moving, list(range(2, 65)))          # todas, una vez, en orden

    def test_tableau_pequeno_cabe_en_un_bloque(self):
        self.assertEqual(len(split_columns([20, 24, 30, 30, 30], 770)), 1)

    def test_fuente_del_tableau_legible(self):
        self.assertGreaterEqual(FONT_SIZE, 7)


class TestDocument(unittest.TestCase):
    def test_paso_a_paso_tiene_todas_las_secciones(self):
        model, solution = _solve("wyndor")
        doc = build_document(model, solution, method_label="Gran M", mode=MODE_STEP_BY_STEP)
        headings = _headings(doc)
        for section in ("Modelo", "Forma estándar", "Iteraciones", "Solución final"):
            self.assertIn(section, headings)
        tableaus = [b for b in doc.blocks if isinstance(b, Tableau)]
        self.assertEqual(len(tableaus), len(solution.steps))
        self.assertIn("Razones", _text_of(doc))

    def test_directa_no_lleva_iteraciones(self):
        model, solution = _solve("wyndor")
        doc = build_document(model, solution, method_label="Gran M", mode=MODE_DIRECT)
        self.assertNotIn("Iteraciones", _headings(doc))
        self.assertFalse(any(isinstance(b, Tableau) for b in doc.blocks))
        self.assertIn("Solución final", _headings(doc))

    def test_grafico_lleva_figura_y_vertices(self):
        model, solution = _solve("wyndor", SolverMethod.GRAFICO)
        doc = build_document(model, solution, method_label="Gráfico", mode=None)
        self.assertTrue(any(isinstance(b, Figure) for b in doc.blocks))
        self.assertFalse(any(isinstance(b, Tableau) for b in doc.blocks))
        self.assertIn("Vértices", _headings(doc))
        self.assertNotIn("Modo", _text_of(doc))

    def test_respeta_fraccion_y_decimal(self):
        model, solution = _solve("min_dieta")
        fraction = _text_of(build_document(model, solution, method_label="Gran M",
                                           number_format=FRACTION_MODE))
        decimal = _text_of(build_document(model, solution, method_label="Gran M",
                                          number_format=DECIMAL_MODE))
        self.assertIn(r"\frac", fraction)
        self.assertNotIn(r"\frac", decimal)
        self.assertIn("0.3", decimal)

    def test_no_factible_explica_por_que(self):
        model, solution = _solve("no_factible_wyndor")
        headings = _headings(build_document(model, solution, method_label="Gran M"))
        self.assertTrue(any(h.startswith("¿Por qué?") for h in headings), headings)

    def test_nombre_del_archivo(self):
        self.assertEqual(document_file_name("Gran M", MODE_STEP_BY_STEP),
                         "procedimiento_gran_m_paso_a_paso.pdf")
        self.assertEqual(document_file_name("Gráfico", None), "procedimiento_gráfico.pdf")


class TestExportPdf(unittest.TestCase):
    def test_todos_los_ejemplos_generan_un_pdf(self):
        for example in ALL_EXAMPLES:
            if example.key.startswith("grande_"):
                continue                                  # los grandes van en la prueba de rendimiento
            model = example.to_model()
            methods = [SolverMethod.GRAN_M]
            if model.n_variables == 2:
                methods.append(SolverMethod.GRAFICO)
            for method in methods:
                with self.subTest(example=example.key, method=method.name):
                    solution = solve_lp(model, method)
                    mode = None if method == SolverMethod.GRAFICO else MODE_STEP_BY_STEP
                    result = export_pdf(model, solution, method_label=_LABELS[method],
                                        mode=mode, number_format=FRACTION_MODE)
                    self.assertTrue(result.data.startswith(b"%PDF"))
                    self.assertEqual(result.with_math, math_available())

    def test_sin_matplotlib_sale_en_texto_plano(self):
        for key, method in (("min_dieta", SolverMethod.GRAN_M), ("wyndor", SolverMethod.GRAFICO)):
            with self.subTest(key=key):
                model, solution = _solve(key, method)
                result = export_pdf(model, solution, method_label=_LABELS[method],
                                    mode=None if method == SolverMethod.GRAFICO else MODE_STEP_BY_STEP,
                                    number_format=DECIMAL_MODE, with_math=False)
                self.assertTrue(result.data.startswith(b"%PDF"))
                self.assertFalse(result.with_math)

    def test_si_fallan_las_formulas_se_reintenta_en_texto_plano(self):
        model, solution = _solve("wyndor")
        original = renderer.render_pdf

        def flaky(document, with_math=True):
            if with_math:
                raise RuntimeError("fuente rota")
            return original(document, with_math=False)

        with mock.patch.object(renderer, "render_pdf", side_effect=flaky), \
                self.assertLogs("application.use_cases.export_pdf", level="ERROR"):
            result = export_pdf(model, solution, method_label="Gran M",
                                mode=MODE_DIRECT, number_format=FRACTION_MODE, with_math=True)
        self.assertTrue(result.data.startswith(b"%PDF"))
        self.assertFalse(result.with_math)

    def test_clave_de_cache(self):
        _, solution = _solve("wyndor")
        base = pdf_cache_key(solution, "GRAN_M", MODE_STEP_BY_STEP, FRACTION_MODE)
        self.assertEqual(base, pdf_cache_key(solution, "GRAN_M", MODE_STEP_BY_STEP, FRACTION_MODE))
        self.assertNotEqual(base, pdf_cache_key(solution, "GRAN_M", MODE_DIRECT, FRACTION_MODE))
        self.assertNotEqual(base, pdf_cache_key(solution, "GRAN_M", MODE_STEP_BY_STEP, DECIMAL_MODE))
        self.assertEqual(base[0], solution.model_fingerprint)


class TestConcurrency(unittest.TestCase):
    @unittest.skipUnless(math_available(), "requiere matplotlib")
    def test_varios_usuarios_a_la_vez_conservan_las_formulas(self):
        """Streamlit genera cada PDF en un hilo aparte; matplotlib no es seguro entre hilos (va con candado)."""
        from concurrent.futures import ThreadPoolExecutor

        layout_math.cache_clear()                 # que de verdad se use el parser en paralelo
        jobs = [("wyndor", SolverMethod.GRAFICO), ("min_dieta", SolverMethod.GRAN_M),
                ("rubrica_6", SolverMethod.GRAN_M), ("beale_ciclado", SolverMethod.GRAN_M)] * 2

        def export(job):
            key, method = job
            model, solution = _solve(key, method)
            return export_pdf(model, solution, method_label=_LABELS[method],
                              mode=None if method == SolverMethod.GRAFICO else MODE_STEP_BY_STEP,
                              number_format=FRACTION_MODE)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(export, jobs))
        self.assertTrue(all(r.with_math for r in results))   # ninguno cayó a texto plano


class TestPdfPerformance(unittest.TestCase):
    def test_20x20_paso_a_paso_en_menos_de_8_s_y_1_5_mb(self):
        model, solution = _solve("grande_20x20")
        start = time.perf_counter()
        result = export_pdf(model, solution, method_label="Gran M",
                            mode=MODE_STEP_BY_STEP, number_format=FRACTION_MODE)
        elapsed = time.perf_counter() - start
        self.assertTrue(result.data.startswith(b"%PDF"))
        self.assertLess(elapsed, 8.0)
        self.assertLess(len(result.data), 1.5 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
