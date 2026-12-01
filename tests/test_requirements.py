"""
Pruebas de requirements.txt (HU-13 y entregables): todas las dependencias con versión fija y solo las
cuatro que permite el documento. Streamlit Community Cloud instala la app desde este archivo, así que
un error aquí impide desplegarla.
"""
import os
import re
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ALLOWED = {"streamlit", "plotly", "fpdf2", "matplotlib"}


def _requirements():
    """Líneas de requirements.txt sin las vacías ni los comentarios."""
    with open(os.path.join(_ROOT, "requirements.txt"), encoding="utf-8") as fh:
        lines = [line.strip() for line in fh]
    return [line for line in lines if line and not line.startswith("#")]


class TestRequirements(unittest.TestCase):
    """Revisa el archivo requirements.txt de la raíz del proyecto."""

    def test_todas_con_version_fija(self):
        """
        Entrada: cada línea de requirements.txt.
        Salida esperada: el formato "paquete==versión" (por ejemplo fpdf2==2.9.0). Sin versión fija, una
        instalación nueva podría traer otra versión y romper la app.
        """
        for line in _requirements():
            with self.subTest(line=line):
                self.assertRegex(line, r"^[A-Za-z0-9_.\-]+==\d+(\.\d+)+$")

    def test_solo_las_dependencias_del_documento(self):
        """
        Entrada: los nombres de los paquetes de requirements.txt.
        Salida esperada: exactamente streamlit, plotly, fpdf2 y matplotlib (las que permite el documento).
        """
        names = {re.split(r"==", line)[0].lower() for line in _requirements()}
        self.assertEqual(names, _ALLOWED)


if __name__ == "__main__":
    unittest.main()
