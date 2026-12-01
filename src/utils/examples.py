"""
Ejemplos precargados (HU-03).

Tres grupos, que el selector de model_tab muestra con el prefijo indicado:
- PUBLIC_EXAMPLES -> "Clásicos": Wyndor y sus variantes (igualdad, no factible, no
  acotado, óptimos múltiples, empate al entrar), dieta (Min con <=, = y >=) y Beale (ciclado).
- RUBRIC_EXAMPLES -> "Rúbrica": los 7 de la rúbrica más ejemplo_2x4 y sensibilidad_con_ge.
- LARGE_EXAMPLES  -> "Grandes": 10×10, 15×15 y 20×20 generados con semilla fija
  (generate_large_example, un LCG propio: mismo resultado en cualquier versión de Python).

ALL_EXAMPLES es la unión y get_example(key) busca en todos. Todo ejemplo pasa por
validate_model_form (LPExample.to_model), el mismo camino que la entrada manual,
así que un ejemplo nunca puede producir un modelo que el formulario rechazaría.
"""
from dataclasses import dataclass
from typing import Tuple

from domain.model.enums import OptimizationSense
from domain.model.lp_model import LPModel
from domain.validation.parsing import validate_model_form

@dataclass(frozen=True)
class ConstraintExample:
    coefficients: Tuple[str, ...]
    relation: str
    rhs: str


@dataclass(frozen=True)
class LPExample:
    key: str
    name: str
    description: str
    sense: str
    objective: Tuple[str, ...]
    constraints: Tuple[ConstraintExample, ...]

    def to_form(self) -> dict:
        """El ejemplo como borrador de formulario (mismo formato que model_tab)."""
        return {
            "sense": self.sense,
            "n_variables": len(self.objective),
            "objective": list(self.objective),
            "constraints": [
                {
                    **{
                        f"x{index + 1}": coefficient
                        for index, coefficient in enumerate(constraint.coefficients)
                    },
                    "rel": constraint.relation,
                    "rhs": constraint.rhs,
                }
                for constraint in self.constraints
            ],
        }

    def to_model(self) -> LPModel:
        """Construye el LPModel pasando por el mismo validador que la entrada manual."""
        model, errors = validate_model_form(self.to_form())
        if errors or model is None:
            raise ValueError(
                f"El ejemplo '{self.key}' no es válido: " + "; ".join(errors)
            )
        return model

# Generador determinista de modelos grandes (Sprint 3)

def _lcg_next(state: int) -> int:
    """Un paso del generador lineal congruencial (determinista)."""
    return (state * 1103515245 + 12345) & 0x7FFFFFFF

def generate_large_example(n: int, m: int, seed: int) -> LPExample:
    """
    Genera un modelo determinista, factible y acotado con n variables y m restricciones.
    Construye las restricciones alrededor de un punto testigo x* >= 0.
    """
    state = seed

    def rand(lo: int, hi: int) -> int:
        nonlocal state
        state = _lcg_next(state)
        return lo + state % (hi - lo + 1)

    # 1. Punto testigo factible x* >= 1
    feasible_x = [rand(1, 5) for _ in range(n)]

    objective = tuple(str(rand(-5, 5) or 1) for _ in range(n))
    constraints = []

    for i in range(m):
        # La primera restricción tiene coeficientes >= 1 y relación <=
        # Esto acota todas las variables (sum a_j x_j <= rhs, x_j >= 0) y evita modelos no acotados.
        if i == 0:
            coeffs_int = [rand(1, 3) for _ in range(n)]
            rel = "<="
        else:
            coeffs_int = [rand(-3, 3) for _ in range(n)]
            # Evitar filas completamente nulas
            if all(c == 0 for c in coeffs_int):
                coeffs_int[rand(0, n - 1)] = 1

            r = rand(0, 9)
            rel = "<=" if r < 6 else (">=" if r < 8 else "=")

        # 2. Evaluar A_i * x*
        lhs_val = sum(c * x for c, x in zip(coeffs_int, feasible_x))

        # 3. Ajustar rhs para que x* satisfaga la restricción
        slack = rand(0, 10)
        if rel == "=":
            rhs_val = lhs_val
        elif rel == "<=":
            rhs_val = lhs_val + slack
        else:  # ">="
            rhs_val = lhs_val - slack

        coeffs = tuple(str(c) for c in coeffs_int)
        constraints.append(ConstraintExample(coeffs, rel, str(rhs_val)))

    key = f"grande_{n}x{m}"
    return LPExample(
        key=key,
        name=f"Modelo grande {n}×{m}",
        description=(
            f"Generado determinísticamente (semilla {seed}) con "
            f"{n} variables y {m} restricciones (≤, ≥ e =). Factible y acotado."
        ),
        sense="max",
        objective=objective,
        constraints=tuple(constraints),
    )

# EJEMPLOS CLÁSICOS (grupo "Clásicos" del selector)

PUBLIC_EXAMPLES: Tuple[LPExample, ...] = (
    LPExample(
        key="wyndor",
        name="Mezcla de productos (Wyndor)",
        description=(
            "Problema clásico de Hillier & Lieberman. "
            "Maximizar la ganancia de dos productos con tres restricciones de capacidad."
        ),
        sense="max",
        objective=("3", "5"),
        constraints=(
            ConstraintExample(("1", "0"), "<=", "4"),
            ConstraintExample(("0", "2"), "<=", "12"),
            ConstraintExample(("3", "2"), "<=", "18"),
        ),
    ),
    LPExample(
        key="wyndor_igualdad",
        name="Wyndor con restricción de igualdad",
        description=(
            "Variante del problema Wyndor donde la tercera restricción "
            "se vuelve una igualdad exacta."
        ),
        sense="max",
        objective=("3", "5"),
        constraints=(
            ConstraintExample(("1", "0"), "<=", "4"),
            ConstraintExample(("0", "2"), "<=", "12"),
            ConstraintExample(("3", "2"), "=", "18"),
        ),
    ),
    LPExample(
        key="min_dieta",
        name="Problema de la dieta",
        description=(
            "Problema clásico de minimización de costos con restricciones "
            "≤, = y ≥. Requiere variables artificiales."
        ),
        sense="min",
        objective=("0.4", "0.5"),
        constraints=(
            ConstraintExample(("0.3", "0.1"), "<=", "2.7"),  # antes "="
            ConstraintExample(("0.5", "0.5"), "=", "6"),
            ConstraintExample(("0.6", "0.4"), ">=", "6"),
        ),
    ),
    LPExample(
        key="no_factible_wyndor",
        name="Problema no factible",
        description=(
            "Variante de Wyndor con una restricción adicional incompatible. "
            "No existe solución que satisfaga todas las restricciones."
        ),
        sense="max",
        objective=("3", "5"),
        constraints=(
            ConstraintExample(("1", "0"), "<=", "4"),
            ConstraintExample(("0", "2"), "<=", "12"),
            ConstraintExample(("3", "2"), "<=", "18"),
            ConstraintExample(("3", "5"), ">=", "50"),
        ),
    ),
    LPExample(
        key="no_acotado_wyndor",
        name="Problema no acotado",
        description=(
            "Variante de Wyndor con una sola restricción. "
            "La función objetivo puede crecer sin límite."
        ),
        sense="max",
        objective=("3", "5"),
        constraints=(
            ConstraintExample(("1", "0"), "<=", "4"),
        ),
    ),
    LPExample(
        key="optimos_multiples_wyndor",
        name="Problema con óptimos múltiples",
        description=(
            "Variante de Wyndor donde la función objetivo es paralela "
            "a una restricción activa. Existen infinitas soluciones óptimas."
        ),
        sense="max",
        objective=("3", "2"),
        constraints=(
            ConstraintExample(("1", "0"), "<=", "4"),
            ConstraintExample(("0", "2"), "<=", "12"),
            ConstraintExample(("3", "2"), "<=", "18"),
        ),
    ),
    LPExample(
        key="empate_entrar_wyndor",
        name="Empate al entrar (Wyndor)",
        description=(
            "Variante de Wyndor con empate en el coeficiente más negativo de la "
            "fila 0: se resuelve por la regla del menor índice. No es degeneración; "
            "la degeneración es empate en la razón mínima."
        ),
        sense="max",
        objective=("3", "3"),
        constraints=(
            ConstraintExample(("1", "0"), "<=", "4"),
            ConstraintExample(("0", "2"), "<=", "12"),
            ConstraintExample(("3", "2"), "<=", "18"),
        ),
    ),
    LPExample(
        key="beale_ciclado",
        name="Ciclado (ejemplo de Beale)",
        description=(
            "Ejemplo clásico de Beale: con la regla de Dantzig el símplex vuelve a "
            "la base inicial y cicla indefinidamente. Al detectar la base repetida, "
            "Gran M cambia a la regla de Bland y termina en x = (1, 0, 1, 0) con "
            "Z = −5/4."
        ),
        sense="min",
        objective=("-3/4", "20", "-1/2", "6"),
        constraints=(
            ConstraintExample(("1/4", "-8", "-1", "9"), "<=", "0"),
            ConstraintExample(("1/2", "-12", "-1/2", "3"), "<=", "0"),
            ConstraintExample(("0", "0", "1", "0"), "<=", "1"),
        ),
    ),
)


# EJEMPLOS DE RÚBRICA (grupo "Rúbrica": criterios de HU-06 y HU-10, más dos de apoyo)

RUBRIC_EXAMPLES: Tuple[LPExample, ...] = (
    LPExample(
        key="rubrica_1",
        name="Rúbrica 1 — estándar, redundante, gráfico",
        description="Max 50x1 + 80x2 con restricciones <=.",
        sense="max",
        objective=("50", "80"),
        constraints=(
            ConstraintExample(("2", "1"), "<=", "100"),
            ConstraintExample(("1", "3"), "<=", "90"),
            ConstraintExample(("0", "1"), "<=", "40"),
        ),
    ),
    LPExample(
        key="rubrica_2",
        name="Rúbrica 2 — Min, =, >=, RHS negativo",
        description="Min 4x1 + x2 con igualdad, >= y RHS negativo.",
        sense="min",
        objective=("4", "1"),
        constraints=(
            ConstraintExample(("3", "1"), "=", "3"),
            ConstraintExample(("4", "3"), ">=", "6"),
            ConstraintExample(("-1", "-2"), ">=", "-4"),
        ),
    ),
    LPExample(
        key="rubrica_3",
        name="Rúbrica 3 — tres variables",
        description="Max 3x1 + 2x2 + 5x3.",
        sense="max",
        objective=("3", "2", "5"),
        constraints=(
            ConstraintExample(("1", "2", "1"), "<=", "430"),
            ConstraintExample(("3", "0", "2"), "<=", "460"),
            ConstraintExample(("1", "4", "0"), "<=", "420"),
        ),
    ),
    LPExample(
        key="rubrica_4",
        name="Rúbrica 4 — no factible",
        description="Max x1 + x2 con restricciones incompatibles.",
        sense="max",
        objective=("1", "1"),
        constraints=(
            ConstraintExample(("1", "1"), "<=", "2"),
            ConstraintExample(("1", "1"), ">=", "5"),
        ),
    ),
    LPExample(
        key="rubrica_5",
        name="Rúbrica 5 — no acotado",
        description="Max x1 + x2 con región no acotada.",
        sense="max",
        objective=("1", "1"),
        constraints=(
            ConstraintExample(("1", "-1"), "<=", "1"),
            ConstraintExample(("-1", "1"), "<=", "2"),
        ),
    ),
    LPExample(
        key="rubrica_6",
        name="Rúbrica 6 — óptimos múltiples",
        description="Max 2x1 + 4x2.",
        sense="max",
        objective=("2", "4"),
        constraints=(
            ConstraintExample(("1", "2"), "<=", "5"),
            ConstraintExample(("1", "1"), "<=", "4"),
        ),
    ),
    LPExample(
        key="rubrica_7",
        name="Rúbrica 7 — degenerado",
        description="Max 3x1 + 9x2 con empate en razón mínima.",
        sense="max",
        objective=("3", "9"),
        constraints=(
            ConstraintExample(("1", "4"), "<=", "8"),
            ConstraintExample(("1", "2"), "<=", "4"),
        ),
    ),
    LPExample(
        key="ejemplo_2x4",
        name="Ejemplo 2×4 (2 variables, 4 restricciones)",
        description="Max 5x1 + 4x2 con cuatro restricciones ≤.",
        sense="max",
        objective=("5", "4"),
        constraints=(
            ConstraintExample(("6", "4"), "<=", "24"),
            ConstraintExample(("1", "2"), "<=", "6"),
            ConstraintExample(("-1", "1"), "<=", "1"),
            ConstraintExample(("0", "1"), "<=", "2"),
        ),
    ),
    LPExample(
        key="sensibilidad_con_ge",
        name="Sensibilidad con <= y >=",
        description="Max 5x1 + 4x2 con restricción >=.",
        sense="max",
        objective=("5", "4"),
        constraints=(
            ConstraintExample(("2", "1"), "<=", "20"),
            ConstraintExample(("1", "1"), "<=", "18"),
            ConstraintExample(("1", "2"), ">=", "12"),
        ),
    ),
)

# EJEMPLOS GRANDES (grupo "Grandes": prueba de escala 20×20, sección 7.3)
LARGE_EXAMPLES: Tuple[LPExample, ...] = (
    generate_large_example(10, 10, 42),
    generate_large_example(15, 15, 42),
    generate_large_example(20, 20, 42),
)

# UNIÓN: la usan el selector y las pruebas que recorren todos los ejemplos

ALL_EXAMPLES: Tuple[LPExample, ...] = PUBLIC_EXAMPLES + RUBRIC_EXAMPLES + LARGE_EXAMPLES

# Funciones públicas

def list_public_examples() -> Tuple[LPExample, ...]:
    """Solo el grupo "Clásicos" (el selector de la app usa list_all_examples)."""
    return PUBLIC_EXAMPLES


def list_all_examples() -> Tuple[LPExample, ...]:
    """Clásicos + rúbrica + grandes: lo que ofrece el selector y recorren las pruebas."""
    return ALL_EXAMPLES


def get_example(key: str) -> LPExample:
    """Busca un ejemplo por su key en todos los disponibles"""
    for example in ALL_EXAMPLES:
        if example.key == key:
            return example

    raise KeyError(f"No existe un ejemplo con key='{key}'")
