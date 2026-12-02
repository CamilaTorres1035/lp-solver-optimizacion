"""
Caso de uso: guardar y cargar problemas en JSON (HU-14).

Formato:
    {"sentido": "max", "objetivo": ["3","5"],
     "restricciones": [{"coef": ["1","0"], "rel": "<=", "rhs": "4"}, ...]}
Los números van como TEXTO ("3/2"), así las fracciones se conservan exactas.

- export_model_json: LPModel -> bytes UTF-8, en memoria (str(Fraction) es exacto).
- load_model_json  : bytes -> (borrador, errores), en dos etapas:
    1) estructura (claves, tipos, longitudes)  -> _structure_errors; las claves extra se ignoran.
    2) contenido (números, relaciones, tamaño) -> validate_model_form, el MISMO validador de
       la entrada manual (HU-02), con errores ubicados por fila y columna.
El borrador devuelto tiene la forma de model_tab.model_form: la carga reutiliza el flujo
normal (editar, confirmar, invalidar). Sentido y relación se normalizan (p. ej. "≥" -> ">=")
porque en la interfaz son widgets de opción fija; los números siguen como texto crudo.
Seguridad: nada se escribe en disco y el contenido nunca se evalúa como código.
"""

import json
from dataclasses import dataclass
from typing import Optional, Any
from domain.model.lp_model import LPModel
from domain.validation.parsing import validate_model_form

@dataclass(frozen=True)
class JsonExport:
    data: bytes
    file_name: str
    
def export_model_json(model: LPModel) -> JsonExport:
    """Modelo confirmado -> JSON canónico (str(Fraction) es exacto: '3/2', '4')"""
    payload = {
        "sentido": model.sense.value,
        "objetivo": [str(c) for c in model.objective],
        "restricciones": [
            {
                "coef": [str(a) for a in c.coefficients],
                "rel": c.relation.value,
                "rhs": str(c.rhs),
            } for c in model.constraints
        ],
    }
    
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return JsonExport(data=data, file_name=f"problema_{model.n_variables}x{model.n_constraints}.json")

def load_model_json(raw: bytes) -> tuple[Optional[dict], list[str]]:
    """bytes -> (borrador, errores). Borrador None si hay cualquier error."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, ["El archivo no está codificado en UTF-8."]
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        return None, [f"JSON inválido: {error.msg} "
                      f"(línea {error.lineno}, columna {error.colno})."]
    
    errors = _structure_errors(payload) 
    if errors:
        return None, errors
    
    form = _to_form(payload)
    model, semantic_errors = validate_model_form(form)
    if semantic_errors:
        return None, semantic_errors
    # Sentido y relación son widgets de opción fija (radio/selectbox): deben ir canónicos. Los números siguen siendo texto crudo del archivo.
    form["sense"] = model.sense.value
    for row, constraint in zip(form["constraints"], model.constraints):
        row["rel"] = constraint.relation.value
    return form, []
    
def _structure_errors(payload: Any) -> list[str]:
    """Claves, tipos y consistencia de longitudes. Las claves extra se ignoran."""
    if not isinstance(payload, dict):
        return ["El JSON debe ser un objeto con 'sentido', 'objetivo' y 'restricciones'."]
    
    errors: list[str] = []
    
    if not isinstance(payload.get("sentido"), str):
        errors.append("Falta 'sentido' o no es texto ('max' o 'min').")
        
    objetivo = payload.get("objetivo")
    n: Optional[int] = None
    if not isinstance(objetivo, list) or not objetivo:
        errors.append("'objetivo' debe ser una lista no vacía de coeficientes como texto.")
    else:
        n = len(objetivo)
        for i, value in enumerate(objetivo, start=1):
            if not isinstance(value, str):
                errors.append(f"objetivo[{i}] debe ser texto, p. ej. \"3/2\" "
                              "(los números JSON no se aceptan).")
    
    restricciones = payload.get("restricciones")
    if not isinstance(restricciones, list) or not restricciones:
        errors.append("'restricciones' debe ser una lista no vacía.")
        return errors
    
    for k, row in enumerate(restricciones, start=1):
        if not isinstance(row, dict):
            errors.append(f"restricciones[{k}] debe ser un objeto.")
            continue
        coef = row.get("coef")
        if not isinstance(coef, list):
            errors.append(f"restricciones[{k}]: 'coef' debe ser una lista.")
        else:
            if n is not None and len(coef) != n:
                errors.append(f"restricciones[{k}]: 'coef' tiene {len(coef)} valores "
                              f"pero 'objetivo' tiene {n}.")
            for i, value in enumerate(coef, start=1):
                if not isinstance(value, str):
                    errors.append(f"restricciones[{k}].coef[{i}] debe ser texto.")
        if not isinstance(row.get("rel"), str):
            errors.append(f"restricciones[{k}]: falta 'rel' o no es texto.")
        if not isinstance(row.get("rhs"), str):
            errors.append(f"restricciones[{k}]: falta 'rhs' o no es texto.")
    return errors

def _to_form(payload: dict) -> dict:
    """Esquema del archivo -> forma del borrador de model_tab (mismo DTO de HU-02)."""
    return {
        "sense": payload["sentido"],
        "n_variables": len(payload["objetivo"]),
        "objective": list(payload["objetivo"]),
        "constraints": [
            {
                **{f"x{i + 1}": value for i, value in enumerate(row["coef"])},
                "rel": row["rel"],
                "rhs": row["rhs"],
            }
            for row in payload["restricciones"]
        ],
    }