"""Pruebas de HU-14: guardar y cargar problemas en JSON. Sin Streamlit."""
import json
import unittest

from application.use_cases.save_load_json import export_model_json, load_model_json
from domain.validation.parsing import validate_model_form
from utils.examples import get_example, list_all_examples


class TestRoundTrip(unittest.TestCase):
    def test_wyndor_roundtrip_exacto(self):
        model = get_example("wyndor").to_model()
        export = export_model_json(model)
        form, errors = load_model_json(export.data)
        self.assertEqual(errors, [])
        rebuilt, errs = validate_model_form(form)
        self.assertEqual(errs, [])
        self.assertEqual(rebuilt, model)          # igualdad exacta, incluidas fracciones

    def test_todos_los_ejemplos_roundtrip(self):
        for ex in list_all_examples():
            with self.subTest(ex=ex.key):
                model = ex.to_model()
                form, errors = load_model_json(export_model_json(model).data)
                self.assertEqual(errors, [])
                rebuilt, _ = validate_model_form(form)
                self.assertEqual(rebuilt, model)

    def test_numeros_son_texto(self):
        payload = json.loads(export_model_json(get_example("min_dieta").to_model()).data)
        self.assertEqual(payload["objetivo"], ["2/5", "1/2"])   # canónico, exacto
        for row in payload["restricciones"]:
            self.assertTrue(all(isinstance(v, str) for v in row["coef"]))
            self.assertIsInstance(row["rhs"], str)

    def test_nombre_del_archivo(self):
        export = export_model_json(get_example("wyndor").to_model())
        self.assertEqual(export.file_name, "problema_2x3.json")
        self.assertTrue(export.data.startswith(b"{"))


class TestCargaValida(unittest.TestCase):
    def test_acepta_coma_decimal_y_fracciones(self):
        raw = json.dumps({
            "sentido": "min",
            "objetivo": ["1,5", "3/2"],
            "restricciones": [{"coef": ["1", "0"], "rel": ">=", "rhs": "2"}],
        }).encode("utf-8")
        form, errors = load_model_json(raw)
        self.assertEqual(errors, [])
        self.assertEqual(form["objective"], ["1,5", "3/2"])   # el borrador conserva el texto

    def test_claves_extra_se_ignoran(self):
        payload = json.loads(export_model_json(get_example("wyndor").to_model()).data)
        payload["autor"] = "Cami"
        form, errors = load_model_json(json.dumps(payload).encode("utf-8"))
        self.assertEqual(errors, [])
    
    def test_notaciones_tolerantes_quedan_canonicas_en_el_borrador(self):
        raw = json.dumps({
            "sentido": "Maximizar",
            "objetivo": ["1,5", "3/2"],
            "restricciones": [
                {"coef": ["1", "0"], "rel": "≥", "rhs": "2"},
                {"coef": ["0", "1"], "rel": "GE", "rhs": "1"},
                {"coef": ["1", "1"], "rel": "==", "rhs": "1"},
            ],
        }).encode("utf-8")
        form, errors = load_model_json(raw)
        self.assertEqual(errors, [])
        self.assertEqual(form["sense"], "max")
        self.assertEqual([r["rel"] for r in form["constraints"]], [">=", ">=", "="])
        self.assertEqual(form["objective"], ["1,5", "3/2"])   # números siguen crudos

class TestCargaInvalida(unittest.TestCase):
    def _errores(self, payload_o_bytes):
        raw = (payload_o_bytes if isinstance(payload_o_bytes, bytes)
               else json.dumps(payload_o_bytes).encode("utf-8"))
        form, errors = load_model_json(raw)
        self.assertIsNone(form)
        self.assertTrue(errors)
        return errors

    def test_no_es_json(self):
        self.assertTrue(self._errores(b"esto no es json {"))

    def test_no_es_utf8(self):
        self.assertTrue(self._errores(b"\xff\xfe{"))

    def test_raiz_no_es_objeto(self):
        self._errores([1, 2, 3])

    def test_faltan_claves(self):
        errors = self._errores({})
        self.assertEqual(len(errors), 3)          # sentido, objetivo, restricciones

    def test_numero_json_en_vez_de_texto(self):
        errors = self._errores({
            "sentido": "max", "objetivo": [3, 5],
            "restricciones": [{"coef": ["1", "0"], "rel": "<=", "rhs": "4"}],
        })
        self.assertTrue(any("texto" in e for e in errors))

    def test_longitud_de_coef_distinta_al_objetivo(self):
        errors = self._errores({
            "sentido": "max", "objetivo": ["1", "1"],
            "restricciones": [{"coef": ["1"], "rel": "<=", "rhs": "4"}],
        })
        self.assertTrue(any("coef" in e for e in errors))

    def test_semantica_delegada_al_validador(self):
        # Estructura bien, contenido mal: los errores vienen de HU-02 con ubicación
        errors = self._errores({
            "sentido": "average", "objetivo": ["abc"],
            "restricciones": [{"coef": ["1"], "rel": "!=", "rhs": "1/0"}],
        })
        self.assertTrue(any("abc" in e for e in errors))
        self.assertTrue(any("Relación no válida" in e for e in errors))

    def test_codigo_como_coeficiente_se_rechaza(self):
        errors = self._errores({
            "sentido": "max", "objetivo": ["import os"],
            "restricciones": [{"coef": ["1"], "rel": "<=", "rhs": "4"}],
        })
        self.assertTrue(any("no es un número válido" in e for e in errors))

    def test_limites_de_tamano(self):
        self._errores({
            "sentido": "max", "objetivo": ["1"] * 21,
            "restricciones": [{"coef": ["1"] * 21, "rel": "<=", "rhs": "4"}],
        })