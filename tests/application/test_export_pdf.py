"""
Pruebas de HU-13: exportar el procedimiento en PDF, sin Streamlit.

Cubren cada pieza del paquete application/pdf:
- math_layout: traducción del LaTeX y dibujo de fórmulas.
- tableau_pdf: reparto del tableau en bloques de columnas.
- document: qué secciones lleva el PDF en cada caso (Paso a paso, Directa, gráfico, Fracción/Decimal).
- export_pdf: que todos los ejemplos generen un PDF, el respaldo sin matplotlib, la caché, la
  concurrencia y el rendimiento.
"""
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
    """Resuelve un ejemplo con el método dado y devuelve (modelo, solución)."""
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
    """Textos de todos los títulos del documento."""
    return [b.text for b in document.blocks if isinstance(b, Heading)]


class TestLatexTranslation(unittest.TestCase):
    """Conversión del LaTeX de la pantalla a mathtext y a texto plano (math_layout)."""

    def test_le_ge_a_mathtext_sin_tocar_left(self):
        """
        Entrada: una fórmula con \\left(, \\le y \\ge.
        Salida esperada: \\le -> \\leq y \\ge -> \\geq, sin cambiar \\left (que también empieza con "\\le").
        """
        rows = latex_to_mathtext(r"\left(x_{1}\right) \le 3 \ge 1")
        self.assertEqual(rows, [r"\left(x_{1}\right) \leq 3 \geq 1"])

    def test_aligned_se_parte_en_renglones(self):
        """
        Entrada: una expresión dentro de \\begin{aligned} con dos renglones.
        Salida esperada: dos tramos y ningún "&" (mathtext no entiende aligned).
        """
        rows = latex_to_mathtext(r"Z = \begin{aligned}&3x_{1} + x_{2}\\&+ x_{3}\end{aligned}")
        self.assertEqual(len(rows), 2)
        self.assertNotIn("&", "".join(rows))

    def test_texto_plano(self):
        """
        Entrada: \\frac{3}{2}x_{1} \\le \\text{?}.
        Salida esperada: texto plano con "3/2", "x1" y "≤", sin barras invertidas.
        """
        plain = latex_to_plain(r"\frac{3}{2}x_{1} \le \text{?}")
        self.assertIn("3/2", plain)
        self.assertIn("x1", plain)
        self.assertIn("≤", plain)
        self.assertNotIn("\\", plain)


class TestDrawMath(unittest.TestCase):
    """Dibujar una fórmula no debe cambiar el estado del PDF."""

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
    """Reparto de las columnas del tableau en bloques (decisión 17)."""

    def test_tableau_ancho_se_parte_en_bloques_que_caben(self):
        """
        Entrada: 65 columnas (como un 20×20 con holguras y artificiales) en el ancho de un A4 horizontal.
        Salida esperada: al menos 2 bloques; cada uno cabe junto a Ec # y VB, ninguno las repite dentro, y
        entre todos están todas las columnas, una vez y en orden.
        """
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
        """
        Entrada: 5 columnas angostas.
        Salida esperada: un solo bloque.
        """
        self.assertEqual(len(split_columns([20, 24, 30, 30, 30], 770)), 1)

    def test_fuente_del_tableau_legible(self):
        """
        Entrada: el tamaño de letra del tableau.
        Salida esperada: al menos 7 pt (decisión 17).
        """
        self.assertGreaterEqual(FONT_SIZE, 7)


class TestDocument(unittest.TestCase):
    """Contenido del PDF (los bloques), sin dibujar nada."""

    def test_paso_a_paso_tiene_todas_las_secciones(self):
        """
        Entrada: Wyndor resuelto con Gran M en Paso a paso.
        Salida esperada: las secciones Modelo, Forma estándar, Iteraciones y Solución final; un tableau por
        paso; y las razones en las viñetas.
        """
        model, solution = _solve("wyndor")
        doc = build_document(model, solution, method_label="Gran M", mode=MODE_STEP_BY_STEP)
        headings = _headings(doc)
        for section in ("Modelo", "Forma estándar", "Iteraciones", "Solución final"):
            self.assertIn(section, headings)
        tableaus = [b for b in doc.blocks if isinstance(b, Tableau)]
        self.assertEqual(len(tableaus), len(solution.steps))
        self.assertIn("Razones", _text_of(doc))

    def test_directa_no_lleva_iteraciones(self):
        """
        Entrada: Wyndor en modo Directa.
        Salida esperada: sin "Iteraciones" ni tableaux, pero con "Solución final".
        """
        model, solution = _solve("wyndor")
        doc = build_document(model, solution, method_label="Gran M", mode=MODE_DIRECT)
        self.assertNotIn("Iteraciones", _headings(doc))
        self.assertFalse(any(isinstance(b, Tableau) for b in doc.blocks))
        self.assertIn("Solución final", _headings(doc))

    def test_grafico_lleva_figura_y_vertices(self):
        """
        Entrada: Wyndor resuelto con el método gráfico.
        Salida esperada: una figura, la sección "Vértices", ningún tableau y sin la palabra "Modo".
        """
        model, solution = _solve("wyndor", SolverMethod.GRAFICO)
        doc = build_document(model, solution, method_label="Gráfico", mode=None)
        self.assertTrue(any(isinstance(b, Figure) for b in doc.blocks))
        self.assertFalse(any(isinstance(b, Tableau) for b in doc.blocks))
        self.assertIn("Vértices", _headings(doc))
        self.assertNotIn("Modo", _text_of(doc))

    def test_respeta_fraccion_y_decimal(self):
        """
        Entrada: la dieta exportada en Fracción y en Decimal.
        Salida esperada: en Fracción aparece \\frac; en Decimal no, y aparece 0.3.
        """
        model, solution = _solve("min_dieta")
        fraction = _text_of(build_document(model, solution, method_label="Gran M",
                                           number_format=FRACTION_MODE))
        decimal = _text_of(build_document(model, solution, method_label="Gran M",
                                          number_format=DECIMAL_MODE))
        self.assertIn(r"\frac", fraction)
        self.assertNotIn(r"\frac", decimal)
        self.assertIn("0.3", decimal)

    def test_no_factible_explica_por_que(self):
        """
        Entrada: un modelo no factible.
        Salida esperada: la sección "¿Por qué?" con la explicación del último paso.
        """
        model, solution = _solve("no_factible_wyndor")
        headings = _headings(build_document(model, solution, method_label="Gran M"))
        self.assertTrue(any(h.startswith("¿Por qué?") for h in headings), headings)

    def test_nombre_del_archivo(self):
        """
        Entrada: ("Gran M", "Paso a paso") y ("Gráfico", None).
        Salida esperada: procedimiento_gran_m_paso_a_paso.pdf y procedimiento_gráfico.pdf.
        """
        self.assertEqual(document_file_name("Gran M", MODE_STEP_BY_STEP),
                         "procedimiento_gran_m_paso_a_paso.pdf")
        self.assertEqual(document_file_name("Gráfico", None), "procedimiento_gráfico.pdf")


class TestExportPdf(unittest.TestCase):
    """El caso de uso export_pdf de punta a punta (genera PDFs de verdad)."""

    def test_todos_los_ejemplos_generan_un_pdf(self):
        """
        Entrada: todos los ejemplos (menos los grandes), con Gran M y, si tienen 2 variables, también con
        el método gráfico.
        Salida esperada: siempre un PDF válido (empieza con %PDF), con fórmulas si matplotlib está instalado.
        """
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
        """
        Entrada: la dieta y Wyndor gráfico forzando with_math=False (como si no hubiera matplotlib).
        Salida esperada: un PDF válido marcado como sin fórmulas; no lanza errores.
        """
        for key, method in (("min_dieta", SolverMethod.GRAN_M), ("wyndor", SolverMethod.GRAFICO)):
            with self.subTest(key=key):
                model, solution = _solve(key, method)
                result = export_pdf(model, solution, method_label=_LABELS[method],
                                    mode=None if method == SolverMethod.GRAFICO else MODE_STEP_BY_STEP,
                                    number_format=DECIMAL_MODE, with_math=False)
                self.assertTrue(result.data.startswith(b"%PDF"))
                self.assertFalse(result.with_math)

    def test_si_fallan_las_formulas_se_reintenta_en_texto_plano(self):
        """
        Entrada: render_pdf falla a propósito cuando se pide con fórmulas (mock).
        Salida esperada: el error queda en el log, se reintenta en texto plano y sale un PDF válido.
        """
        model, solution = _solve("wyndor")
        original = renderer.render_pdf

        def flaky(document, with_math=True):
            """Falla con fórmulas y funciona sin ellas."""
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
        """
        Entrada: la clave de caché con los mismos datos, con otro modo y con otro formato.
        Salida esperada: igual con los mismos datos, distinta si cambia el modo o el formato, y su primer
        elemento es la huella del modelo.
        """
        _, solution = _solve("wyndor")
        base = pdf_cache_key(solution, "GRAN_M", MODE_STEP_BY_STEP, FRACTION_MODE)
        self.assertEqual(base, pdf_cache_key(solution, "GRAN_M", MODE_STEP_BY_STEP, FRACTION_MODE))
        self.assertNotEqual(base, pdf_cache_key(solution, "GRAN_M", MODE_DIRECT, FRACTION_MODE))
        self.assertNotEqual(base, pdf_cache_key(solution, "GRAN_M", MODE_STEP_BY_STEP, DECIMAL_MODE))
        self.assertEqual(base[0], solution.model_fingerprint)


class TestConcurrency(unittest.TestCase):
    """Varios PDF generados a la vez, como cuando varios usuarios descargan en clase."""

    @unittest.skipUnless(math_available(), "requiere matplotlib")
    def test_varios_usuarios_a_la_vez_conservan_las_formulas(self):
        """Streamlit genera cada PDF en un hilo aparte; matplotlib no es seguro entre hilos (va con candado)."""
        from concurrent.futures import ThreadPoolExecutor

        layout_math.cache_clear()                 # que de verdad se use el parser en paralelo
        jobs = [("wyndor", SolverMethod.GRAFICO), ("min_dieta", SolverMethod.GRAN_M),
                ("rubrica_6", SolverMethod.GRAN_M), ("beale_ciclado", SolverMethod.GRAN_M)] * 2

        def export(job):
            """Exporta un ejemplo (se ejecuta en un hilo del grupo)."""
            key, method = job
            model, solution = _solve(key, method)
            return export_pdf(model, solution, method_label=_LABELS[method],
                              mode=None if method == SolverMethod.GRAFICO else MODE_STEP_BY_STEP,
                              number_format=FRACTION_MODE)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(export, jobs))
        self.assertTrue(all(r.with_math for r in results))   # ninguno cayó a texto plano


class TestPdfPerformance(unittest.TestCase):
    """
    Presupuesto de rendimiento del Notion: un 20×20 en menos de 8 s y 1,5 MB.
    Ojo: en computadores lentos (unas 2,5 veces más lentos que GitHub Actions) esta prueba puede pasar
    de 8 s. La mayor parte del tiempo se va en que matplotlib lea cada fórmula; la optimización
    (acomodar directamente las fórmulas sencillas) está pendiente.
    """

    def test_20x20_paso_a_paso_en_menos_de_8_s_y_1_5_mb(self):
        """
        Entrada: el ejemplo de 20×20 en Paso a paso.
        Salida esperada: un PDF válido en menos de 8 segundos y de menos de 1,5 MB.
        """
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
