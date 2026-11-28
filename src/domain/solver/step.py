from dataclasses import dataclass
from fractions import Fraction
from typing import Tuple, Optional, Any

@dataclass(frozen=True)
class RatioRow:
    """Una fila de la prueba de razón mínima."""
    equation: int                          # 1-based: Ec 1, Ec 2, ...
    rhs: Fraction
    coefficient: Fraction                  # coeficiente de la columna que entra
    ratio: Optional[Fraction]              # None si coefficient <= 0

@dataclass(frozen=True)
class PivotReason:
    """Datos estructurados de la decisión de pivoteo de un paso."""
    entering_column: int
    entering_coefficient: Any              # Fraction | ValorM
    tied_columns: Tuple[int, ...]          # columnas empatadas (incluye la elegida)
    bland: bool                            # True si se usó regla de Bland
    ratio_rows: Tuple[RatioRow, ...]       # una por ecuación
    leaving_row: Optional[int]             # None si no acotado
    tied_rows: Tuple[int, ...]             # filas empatadas en razón mínima
    pivot_value: Optional[Fraction]        # None si no hay pivote

@dataclass(frozen=True)
class AugmentedEquation:
    """Una ecuación de la forma estándar aumentada."""
    index: int                             # 1-based
    coefficients: Tuple[Fraction, ...]     # solo variables de decisión
    added: Tuple[Tuple[str, Fraction], ...]  # ej: (("S1", 1),) o (("S2", -1), ("R2", 1))
    rhs: Fraction

@dataclass(frozen=True)
class FlippedConstraint:
    """Restricción multiplicada por -1 (RHS negativo)."""
    index: int                             # 1-based
    original_coefficients: Tuple[Fraction, ...]
    original_relation: str                 # "<=", ">=", "="
    original_rhs: Fraction
    transformed_coefficients: Tuple[Fraction, ...]
    transformed_relation: str
    transformed_rhs: Fraction

@dataclass(frozen=True)
class StandardForm:
    """Forma estándar completa del paso 0."""
    equations: Tuple[AugmentedEquation, ...]
    flipped: Tuple[FlippedConstraint, ...]
    row0_initial: Tuple[Any, ...]          # ValorM...
    row0_prepared: Optional[Tuple[Any, ...]]  # None si no hay artificiales

@dataclass(frozen=True)
class PivotInfo:
    row: int
    column: int

@dataclass(frozen=True)
class Step:
    iteration: int
    row_labels: Tuple[str, ...]
    column_labels: Tuple[str, ...]
    tableau: Tuple[Tuple[Any, ...], ...]  # Any puede ser Fraction o ValorM
    basic_variables: Tuple[str, ...]
    ratios: Tuple[Optional[Fraction], ...]  # None si el coeficiente es <= 0
    pivot: Optional[PivotInfo]
    notes: Tuple[str, ...]
    justification: str
    # HU-09: columna que entra en este paso. Coincide con pivot.column cuando hay pivote; también se llena cuando la variable entra pero no hay pivote (no acotado, límite de iteraciones) para poder resaltar la columna. None si ninguna variable entra (tableau final)
    entering_column: Optional[int] = None
    # HU-15: notas de la forma estándar (solo en el paso 0). Son un subconjunto de `notes`; la UI las muestra en su propia sección y no las repite en la iteración
    setup_notes: Tuple[str, ...] = ()
    # Decisión 13: datos estructurados (Sprint 3)
    reason: Optional[PivotReason] = None
    standard_form: Optional[StandardForm] = None
