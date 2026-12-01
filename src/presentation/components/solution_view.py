"""
Tablas de la solución final (HU-15).

La lógica vive en application/result_tables.py, que la comparten la pantalla y el PDF. Este archivo solo
vuelve a exportar esas funciones para que el código que ya las importaba desde aquí siga funcionando
sin cambios. El "# noqa: F401" le dice al revisor de estilo (pyflakes/flake8) que estos imports sin
usar son a propósito.
"""
from application.result_tables import (  # noqa: F401
    TABLE_THRESHOLD,
    build_slack_rows,
    build_solution_rows,
    latex_solution_vector,
    uses_table,
)
