"""
Tablas de la solución final (HU-15). La lógica vive en application/result_tables.py, que comparten la pantalla y el PDF; aquí solo se reexporta para no cambiar los imports existentes.
"""
from application.result_tables import (  # noqa: F401
    TABLE_THRESHOLD,
    build_slack_rows,
    build_solution_rows,
    latex_solution_vector,
    uses_table,
)
