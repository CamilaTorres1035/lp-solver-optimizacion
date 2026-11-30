"""Mide el rerun del servidor con AppTest

Uso:  python tools/medir_rendimiento.py
No se importa desde la app ni desde las pruebas
"""

import logging
import os
import statistics
import sys
import time

_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_RAIZ, "src"))

from streamlit.testing.v1 import AppTest

from domain.solver.solver_factory import SolverMethod
from utils.examples import get_example

# oculta avisos "missing ScriptRunContext"
logging.getLogger("streamlit").setLevel(logging.ERROR)

_APP = os.path.join(_RAIZ, "src", "presentation", "app.py")

def _app_grande(key: str) -> AppTest:
    ex = get_example(key)
    at = AppTest.from_file(_APP, default_timeout=180)
    at.session_state["model_form"] = ex.to_form()
    at.session_state["form_version"] = 0
    at.session_state["model"] = ex.to_model()
    at.session_state["model_defined"] = True
    return at

def _medir(key: str, clics: int = 6) -> None:
    at = _app_grande(key)
    
    t0 = time.perf_counter()
    at.run()
    carga = time.perf_counter() - t0
    
    at.radio(key= "solve_method").set_value(SolverMethod.GRAN_M).run()
    
    t0 = time.perf_counter()
    next(b for b in at.button if b.label == "Resolver").click().run()
    resolver = time.perf_counter() - t0
    
    if at.exception:
        print(f"{key}: EXCEPCIÓN -> {at.exception}")
        return
    
    # Iteración intermedia -> botones Anterior y Siguiente quedan habilitados y los clics son comparables
    at.slider(key="nav_slider").set_value(1).run()
    
    tiempos = []
    for i in range(clics):
        boton = "nav_next" if i%2 == 0 else "nav_prev"
        t0 = time.perf_counter()
        at.button(key=boton).click().run()
        tiempos.append(time.perf_counter() - t0)
        
    print(
        f"{key:16} carga {carga:6.3f}s | resolver {resolver:6.3f}s | "
        f"clic mediana {statistics.median(tiempos):6.3f}s "
        f"(min {min(tiempos):.3f} / max {max(tiempos):.3f}) | "
        f"text_input {len(at.text_input)}"
    )
    
if __name__ == "__main__":
    print("(calentamiento, descartar)")
    _medir("wyndor", clics=2)
    print("--- medición ---")
    for clave in ("wyndor", "grande_10x10", "grande_15x15", "grande_20x20"):
        _medir(clave)
    