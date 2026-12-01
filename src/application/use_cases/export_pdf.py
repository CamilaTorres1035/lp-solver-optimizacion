"""
Caso de uso: exportar el procedimiento a PDF (HU-13, decisión 11).

1. document.build_document arma QUÉ va (bloques), con el mismo contenido de la pantalla
2. renderer.render_pdf lo dibuja con fpdf2 en memoria (BytesIO): nunca escribe en disco
3. Si matplotlib no está instalado, sale en texto plano (`with_math=False`) y la interfaz lo avisa
4. Si el renderizado con fórmulas fallara, se intenta en texto plano antes de rendirse: la descarga ocurre en un hilo aparte y un PDF roto sería peor que uno sin fórmulas

La caché vive en `st.session_state.pdf_cache` (la maneja la pestaña) con la clave de `pdf_cache_key`; `invalidate_results` la vacía cuando cambia el modelo (HU-05).
"""
import logging
from dataclasses import dataclass
from typing import Optional, Tuple

from application.pdf.document import build_document
from application.pdf.math_layout import math_available
from domain.model.lp_model import LPModel
from domain.solver.solution import Solution

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class PdfExport:
    data: bytes
    file_name: str
    with_math: bool        # False = fórmulas en texto plano (sin matplotlib)


def pdf_cache_key(solution: Solution, method: str, mode: Optional[str], number_format: str) -> Tuple:
    """(huella del modelo, método, modo, formato): el PDF cambia si cambia cualquiera."""
    return (solution.model_fingerprint, method, mode, number_format)


def export_pdf(
    model: LPModel,
    solution: Solution,
    *,
    method_label: str,
    mode: Optional[str],
    number_format: str,
    with_math: Optional[bool] = None,
) -> PdfExport:
    from application.pdf.renderer import render_pdf

    document = build_document(model, solution, method_label=method_label, mode=mode,
                              number_format=number_format)
    use_math = math_available() if with_math is None else with_math
    try:
        data = render_pdf(document, with_math=use_math)
    except Exception:
        if not use_math:
            raise
        _log.exception("PDF con fórmulas falló; se genera en texto plano")
        data, use_math = render_pdf(document, with_math=False), False
    return PdfExport(data=data, file_name=document.file_name, with_math=use_math)
