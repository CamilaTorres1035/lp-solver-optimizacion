# Solver de Programación Lineal

Aplicación interactiva para resolver problemas de **Programación Lineal (PL)** con visualización paso a paso del procedimiento de resolución.

<div align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=flat&logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/Plotly-3F4F75?style=flat&logo=plotly&logoColor=white" alt="Plotly">
</div>

## Características

- **Método Gráfico** (2 variables): visualización interactiva de la región factible, vértices y recta de isoutilidad.
- **Método Símplex Gran M**: resolución algebraica completa para modelos con restricciones ≤, ≥ e =.
- **Aritmética exacta**: todos los cálculos se realizan con fracciones (`fractions.Fraction`), eliminando errores de redondeo.
- **M simbólico**: el valor M del Gran M se trata como un símbolo algebraico (`a + bM`), no como un número arbitrariamente grande.
- **Análisis de sensibilidad**: costos reducidos, precios sombra y rangos de optimalidad/factibilidad.
- **Casos especiales**: no factible, no acotado, degeneración, óptimos múltiples y ciclado con cambio a la regla de Bland.
- **Navegación interactiva** (HU-08/09): avanza y retrocede entre iteraciones sin recalcular.
- **Exportar a PDF** (HU-13): pestaña *Exportar y guardar* → **Descargar PDF**. El PDF se genera en memoria al pulsar el botón e incluye el modelo, la forma estándar, cada iteración con su tableau resaltado y la justificación del pivote (o la figura y la tabla de vértices en el método gráfico) y la solución final; si la solución es óptima, agrega el análisis de sensibilidad (tablas de variables y restricciones, activas/inactivas, interpretaciones y síntesis de efectos). Respeta el formato Fracción/Decimal, también en las interpretaciones; los tableaux anchos se parten en bloques de columnas que repiten *Ec #* y *VB*.
- **Guardar y cargar en JSON** (HU-14): Exportar y guardar → "Guardar problema (JSON)" descarga el modelo confirmado en memoria (números como texto exacto, p. ej. "3/2"). En Definir Modelo, "Cargar problema (JSON)" valida la estructura y llena el formulario; la notación libre del formulario también vale (≥, ge, ==, coma decimal, fracciones).
- **Ejemplos precargados**: problemas clásicos de clase (Wyndor, dieta, casos especiales como degeneración o no acotados).

## Requisitos

- **Python 3.10+**
- Las dependencias se listan en `requirements.txt`, con versión fija:
  - `streamlit` — interfaz gráfica
  - `plotly` — gráficas interactivas 2D
  - `fpdf2` — exportación a PDF en memoria (HU-13)
  - `matplotlib` — fórmulas del PDF (`mathtext` con fuentes Computer Modern) y figura del método gráfico en el PDF (HU-13). Se importa solo al exportar; sin él el PDF sale con las fórmulas en texto plano y sin figura

> **Nota**: Todo lo demás es **biblioteca estándar de Python** (`fractions`, `dataclasses`, `typing`, `enum`, `unittest`, `io`), cumpliendo con la restricción de mínimas dependencias externas.

## Instalación

1. Clona el repositorio:

   ```bash
   git clone <url-del-repositorio>
   cd lp-solver-optimizacion
   ```

2. Crea y activa un entorno virtual:

   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1
   # Linux / macOS
   source .venv/bin/activate
   ```

3. Instala las dependencias:

   ```bash
   pip install -r requirements.txt
   ```

## Ejecución

### Aplicación Streamlit

```bash
streamlit run src/presentation/app.py
```

La aplicación se abrirá automáticamente en el navegador (por defecto en `http://localhost:8501`).

### Pruebas unitarias

```bash
# Todas las pruebas (comando oficial, desde la raíz)
python -m unittest discover -s tests -t . -v

# Un módulo específico
python -m unittest tests.domain.test_linalg -v
python -m unittest tests.domain.test_symbolic -v
python -m unittest tests.domain.test_big_m_simplex -v

# Stress test de rendimiento
python -m unittest tests.test_performance -v

# Exportación a PDF (incluye 20×20 en menos de 8 s y 1.5 MB)
python -m unittest tests.application.test_export_pdf -v
```

## Estructura del proyecto

```txt
.
├── src/
│   ├── application/         # Casos de uso, sin Streamlit
│   │   ├── use_cases/  # validate_model, solve_lp, invalidate_results, export_pdf, save_load_json
│   │   ├── pdf/             # HU-13: document (contenido), renderer (fpdf2), rich_text,
│   │   │                    # math_layout (fórmulas), tableau_pdf (bloques), plot_pdf (figura)
│   │   ├── step_navigation.py # índice de iteración (HU-08) y qué resaltar (HU-09)
│   │   ├── step_description.py # justificación y forma estándar en viñetas LaTeX (decisión 13)
│   │   ├── result_tables.py # filas de holgura, solución y vértices (pantalla y PDF)
│   │   └── sensitivity_tables.py # filas e interpretaciones de sensibilidad para el PDF
│   ├── domain/              # Lógica pura, sin dependencias externas
│   │   ├── model/           # LPModel, Constraint, enums
│   │   ├── sensitivity/     # SensitivityAnalyzer (HU-11/12)
│   │   ├── solver/          # Protocol Solver, fábrica, Gran M, Gráfico,
│   │   │                    # ValorM, linalg, Step, Solution
│   │   └── validation/      # parsing y validate_model_form
│   ├── presentation/        # Única capa que conoce Streamlit
│   │   ├── components/      # plot_view (gráfico), tableau_view (colores del tableau),
│   │   │                    # navigation (botones + deslizador), solution_view
│   │   ├── tabs/            # model_tab, solve_tab, export_tab
│   │   └── app.py
│   └── utils/               # formatting, examples
├── tests/                   # unittest: domain, application, presentation,
│                            # utils y rendimiento
├── README.md
└── requirements.txt
```

## Decisiones técnicas clave

1. **Aritmética exacta con `fractions.Fraction`**: evita errores de redondeo y garantiza resultados reproducibles.
2. **M simbólico (`ValorM`)**: representa `a + bM` sin usar un número grande.
3. **Inmutabilidad total**: `@dataclass(frozen=True)` y tuplas en lugar de listas.
4. **Iteraciones precalculadas**: el solver calcula todos los pasos de una vez, permitiendo navegación instantánea.
5. **Operación en memoria**: no hay persistencia; el estado se maneja con `st.session_state`. El PDF y el JSON tampoco se escriben en disco.
6. **Fórmulas del PDF como texto vectorial**: cada símbolo se escribe con su fuente Computer Modern embebida una sola vez (en lugar de insertar un SVG por fórmula). Un 20×20 paso a paso sale en ~5 s y ~450 KB; con SVG tardaba entre 13 y 18 s y pesaba hasta 4 MB.

## Estado del proyecto

| Sprint | Estado | Entregable |
| --- | --- | --- |
| Sprint 0 | Completado | Tipos de dominio, `ValorM`, `linalg`, esqueleto ejecutable, pruebas de rendimiento |
| Sprint 1 | Completado | Modelo, validación, estado de sesión, método gráfico |
| Sprint 2 | Completado | Gran M y casos especiales, navegación y tableau (HU-08/09) y modo Directa / Paso a paso (HU-15) listos |
| Sprint 3 | En progreso | Fórmulas LaTeX, sensibilidad (HU-11/12), PDF (HU-13) y JSON (HU-14) listas. |

## Equipo/Autores

- **Camila Torres Chica**
- **Daniel Sanchez Escobar**
- **Jesica Estor Soto**

## Referencias

- Taha, H. A. (2017). *Investigación de Operaciones*. Pearson Educación.
- Hillier, F. S., & Lieberman, G. J. (2010). *Introducción a la Investigación de Operaciones*. McGraw-Hill.
- Martin, R. C. (2018). *Clean Architecture*. Prentice Hall.
- Ortiz, R. A. *Investigación de Operaciones I* (diapositivas de clase, UdeA).

### Uso de herramientas de IA

Se usó diferentes modelos de IA como apoyo en la revisión de PRs y diseño de implementación/pruebas de HUs.
Todo el código fue revisado, probado y es explicable por el equipo.

---

<div align="center">
Proyecto académico — Optimización — Universidad de Antioquia.
</div>
