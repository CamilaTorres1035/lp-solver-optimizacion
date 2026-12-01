"""
Caso de uso: exportar el procedimiento a PDF (HU-13, decisión 11).

Es el único punto de entrada que usa la interfaz (presentation/tabs/export_tab.py). Pasos:
1. Si la solución es óptima, consigue el análisis de sensibilidad (HU-11/12): usa el informe que ya
   calculó la pestaña Sensibilidad o, si no existe, lo calcula aquí (siempre con la base de Gran M,
   igual que la pestaña).
2. document.build_document arma QUÉ va en el PDF (bloques), con el mismo contenido de la pantalla.
3. renderer.render_pdf lo dibuja con fpdf2 en memoria: nunca escribe en disco.
4. Si matplotlib no está instalado, el PDF sale con fórmulas en texto plano (with_math=False) y la
   interfaz muestra un aviso.
5. Si el dibujo con fórmulas fallara por cualquier motivo, se intenta de nuevo en texto plano antes de
   rendirse: la descarga ocurre en un hilo aparte y es mejor un PDF sin fórmulas que ningún PDF.

La caché de PDFs ya generados vive en st.session_state.pdf_cache (la maneja la pestaña) con la clave
de pdf_cache_key; invalidate_results la vacía cuando cambia el modelo (HU-05).
"""
import logging
from dataclasses import dataclass
from typing import Optional, Tuple

from application.pdf.document import build_document
from application.pdf.math_layout import math_available
from application.use_cases.analyze_sensitivity import analyze_sensitivity
from domain.model.lp_model import LPModel
from domain.sensitivity.analyzer import SensitivityReport
from domain.solver.solution import Solution, SolutionStatus

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PdfExport:
    """
    Resultado de exportar.

    data: el PDF como bytes.
    file_name: nombre sugerido para la descarga.
    with_math: True si salió con fórmulas de LaTeX; False si salió en texto plano (sin matplotlib o
        porque falló el dibujo de las fórmulas).
    """
    data: bytes
    file_name: str
    with_math: bool


def pdf_cache_key(solution: Solution, method: str, mode: Optional[str], number_format: str) -> Tuple:
    """
    Clave para guardar un PDF ya generado: (huella del modelo, método, modo, formato).

    Si cambia cualquiera de esas cuatro cosas el PDF es distinto y se genera de nuevo; si no cambia
    nada, se reutiliza el que ya estaba. La huella (model_fingerprint) cambia cuando cambia el modelo.
    """
    return (solution.model_fingerprint, method, mode, number_format)


def export_pdf(
    model: LPModel,
    solution: Solution,
    *,
    method_label: str,
    mode: Optional[str],
    number_format: str,
    with_math: Optional[bool] = None,
    sensitivity: Optional[SensitivityReport] = None,
) -> PdfExport:
    """
    Genera el PDF del procedimiento.

    Parámetros:
        model: el modelo del usuario.
        solution: la solución que se exporta.
        method_label: nombre del método para mostrar ("Gran M", "Gráfico").
        mode: "Paso a paso", "Directa" o None (método gráfico).
        number_format: "Fracción" o "Decimal".
        with_math: None = automático (con fórmulas si matplotlib está instalado); True/False lo fuerza
            (las pruebas usan False para probar el respaldo).
        sensitivity: informe de sensibilidad ya calculado, para no repetir el cálculo. Si es None y la
            solución es óptima, se calcula aquí.

    Devuelve:
        Un PdfExport con los bytes, el nombre del archivo y si salió con fórmulas.
    """
    from application.pdf.renderer import render_pdf   # importación perezosa: fpdf2 solo al exportar

    if sensitivity is None and solution.status == SolutionStatus.OPTIMA:
        sensitivity = _try_sensitivity(model)
    document = build_document(model, solution, method_label=method_label, mode=mode,
                              number_format=number_format, sensitivity=sensitivity)
    use_math = math_available() if with_math is None else with_math
    try:
        data = render_pdf(document, with_math=use_math)
    except Exception:
        # Respaldo: si falló con fórmulas, se reintenta en texto plano y el error queda en el log.
        # Si ya era texto plano, no hay a qué volver y el error sube.
        if not use_math:
            raise
        _log.exception("PDF con fórmulas falló; se genera en texto plano")
        data, use_math = render_pdf(document, with_math=False), False
    return PdfExport(data=data, file_name=document.file_name, with_math=use_math)


def _try_sensitivity(model: LPModel) -> Optional[SensitivityReport]:
    """
    Calcula la sensibilidad sin dejar que un error impida el PDF: si falla (ValueError), el error
    queda registrado en el log y el PDF sale sin esa sección.
    """
    try:
        return analyze_sensitivity(model)
    except ValueError:
        _log.warning("No se pudo calcular la sensibilidad para el PDF", exc_info=True)
        return None
