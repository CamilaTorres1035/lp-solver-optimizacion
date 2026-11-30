"""
requirements.txt (HU-13 y entregables): todas las dependencias con versión fija y solo las cuatro que permite el documento. En Streamlit Community Cloud la app se instala desde este archivo.
"""
import os
import re
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ALLOWED = {"streamlit", "plotly", "fpdf2", "matplotlib"}


def _requirements():
    with open(os.path.join(_ROOT, "requirements.txt"), encoding="utf-8") as fh:
        lines = [line.strip() for line in fh]
    return [line for line in lines if line and not line.startswith("#")]


class TestRequirements(unittest.TestCase):
    def test_todas_con_version_fija(self):
        for line in _requirements():
            with self.subTest(line=line):
                self.assertRegex(line, r"^[A-Za-z0-9_.\-]+==\d+(\.\d+)+$")

    def test_solo_las_dependencias_del_documento(self):
        names = {re.split(r"==", line)[0].lower() for line in _requirements()}
        self.assertEqual(names, _ALLOWED)


if __name__ == "__main__":
    unittest.main()
