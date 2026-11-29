"""Pruebas del layout del formulario (bloques de 6)."""
import unittest
from presentation.tabs.model_tab import chunk_indices


class TestChunkIndices(unittest.TestCase):
    def test_una_variable(self):
        self.assertEqual([list(c) for c in chunk_indices(1)], [[0]])

    def test_seis_variables_un_bloque(self):
        self.assertEqual([list(c) for c in chunk_indices(6)], [[0, 1, 2, 3, 4, 5]])

    def test_siete_variables_dos_bloques(self):
        chunks = chunk_indices(7)
        self.assertEqual(len(chunks), 2)
        self.assertEqual([len(c) for c in chunks], [6, 1])

    def test_veinte_variables_cuatro_bloques(self):
        chunks = chunk_indices(20)
        self.assertEqual(len(chunks), 4)
        self.assertEqual([len(c) for c in chunks], [6, 6, 6, 2])
        self.assertEqual(list(chunks[3]), [18, 19])


if __name__ == "__main__":
    unittest.main()