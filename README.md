# Solver de Programación Lineal

Aplicación interactiva para resolver problemas de Programación Lineal (PL) mostrando el procedimiento paso a paso. Proyecto académico de Optimización, Universidad de Antioquia.

<div align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=flat&logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/Plotly-3F4F75?style=flat&logo=plotly&logoColor=white" alt="Plotly">
</div>

## Equipo/Autores

- **Camila Torres Chica**
- **Daniel Sánchez Escobar**
- **Jesica Estor Soto**

## Documentación y demo

- **Manual de usuario**: [PDF](docs/Manual_Usuario_Solver_PL.pdf) · [Word](docs/Manual_Usuario_Solver_PL.docx). Explica cómo definir un modelo, resolver dos problemas de ejemplo paso a paso, leer la sensibilidad y exportar.
- **Video de demostración** (con narración): [ver demo (MP4)](https://drive.google.com/file/d/1nlHiXpj0hFpQbEIl27WWkqX5U7cnj8ui/view?usp=sharing).

![Demo Solver PL](https://github.com/user-attachments/assets/f1549728-d0d2-4ab1-a61d-2439f1d4684a)
<img width="960" height="540" alt="demo_readme" src="https://github.com/user-attachments/assets/f1549728-d0d2-4ab1-a61d-2439f1d4684a" />

## Características

- **Método gráfico** (HU-04): rectas rotuladas, región factible, vértices FEV con su Z, recta de isoutilidad/isocosto en rojo y tabla de vértices.
- **Método Símplex Gran M**: resolución algebraica completa para modelos con restricciones ≤, ≥ e =, hasta 20 variables × 20 restricciones.
- **Aritmética exacta**: todo se calcula con `fractions.Fraction`; el valor M es simbólico (`a + bM`), no un número grande. Un selector muestra los números como fracción o decimal sin alterar el cálculo.
- **Modo Directa o Paso a paso** (HU-15): solo el resultado, o forma estándar + cada iteración con tableau, pivote resaltado (columna roja, fila azul, elemento amarillo, razón mínima) y justificación en viñetas con cifras reales. Navegación con botones y deslizador sin volver a resolver (HU-08/09).
- **Casos especiales con mensaje claro** (HU-10): no factible, no acotado, degeneración, óptimos múltiples (segundo vértice y segmento) y ciclado con cambio automático a la regla de Bland (ejemplo de Beale).
- **Análisis de sensibilidad** (HU-11/12): costos reducidos, precios sombra, rangos de optimalidad y de factibilidad, restricciones activas/inactivas e interpretaciones. Siempre se calcula con la base final de Gran M, sin importar el método usado.
- **Exportar a PDF** (HU-13): generado en memoria al pulsar el botón; incluye modelo, forma estándar, iteraciones, solución final y sensibilidad (o figura y vértices en el método gráfico). Respeta Fracción/Decimal.
- **Guardar y cargar JSON** (HU-14): números como texto exacto (`"3/2"`); la carga pasa por el mismo validador que la entrada manual.
- **Ejemplos precargados** (HU-03): clásicos, los 7 de la rúbrica y tres modelos grandes (10×10, 15×15, 20×20).
- **Estado de sesión robusto** (HU-05): si cambias el modelo, los resultados anteriores se descartan y se avisa que hay que resolver de nuevo. No hay persistencia en el servidor.

## Demo en línea

La aplicación está desplegada en Streamlit Cloud: **https://lp-solver-optimizacion.streamlit.app/**. No necesitas instalar nada para probarla; las secciones siguientes son para ejecutarla en tu equipo.

## Requisitos

- **Python 3.10+**
- Dependencias (versión fija en `requirements.txt`): `streamlit`, `plotly`, `fpdf2` y `matplotlib` (estas dos últimas solo se usan al exportar el PDF; sin matplotlib el PDF sale con fórmulas en texto plano y sin figura).
- Todo lo demás es biblioteca estándar de Python.

## Instalación

1. Clona el repositorio:

   ```bash
   git clone https://github.com/CamilaTorres1035/lp-solver-optimizacion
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

```bash
streamlit run src/presentation/app.py
```

La aplicación se abrirá automáticamente en el navegador (por defecto en `http://localhost:8501`).

### Recorrido rápido

1. **Definir Modelo**: carga un ejemplo, sube un JSON o escribe tu modelo; pulsa *Confirmar modelo e ir a resolver* (te lleva a **Resolver**).
2. **Resolver**: elige método (Gráfico o Gran M) y modo (Directa / Paso a paso); pulsa *Resolver*.
3. **Sensibilidad**: disponible si hay solución óptima.
4. **Exportar**: descarga el PDF del procedimiento o guarda el problema en JSON.

## Pruebas

```bash
# Todas las pruebas (desde la raíz del repositorio)
python -m unittest discover -s tests -t . -v
 
# Un módulo específico
python -m unittest tests.domain.test_big_m_simplex -v
python -m unittest tests.application.test_export_pdf -v
```

Las pruebas de interfaz usan `streamlit.testing` (AppTest). La prueba de rendimiento del PDF 20×20 (< 8 s) depende de la velocidad del equipo.

## Estructura del proyecto

```txt
.
├── src/
│   ├── domain/            # Lógica pura, sin Streamlit
│   │   ├── model/         # LPModel, Constraint, enums
│   │   ├── validation/    # parsing: texto -> Fraction y validate_model_form
│   │   ├── solver/        # Gran M, Gráfico, ValorM, linalg, Step, Solution, fábrica
│   │   └── sensitivity/   # SensitivityAnalyzer e interpretaciones (HU-11/12)
│   ├── application/       # Casos de uso y lógica de presentación sin UI
│   │   ├── use_cases/     # validate_model, solve_lp, analyze_sensitivity,
│   │   │                  # invalidate_results, export_pdf, save_load_json
│   │   ├── pdf/           # document (qué va), renderer (fpdf2), rich_text,
│   │   │                  # math_layout (fórmulas), tableau_pdf, plot_pdf
│   │   ├── step_navigation.py, step_description.py
│   │   └── result_tables.py, sensitivity_tables.py
│   ├── presentation/      # Única capa que conoce Streamlit
│   │   ├── app.py
│   │   ├── tabs/          # model_tab, solve_tab, sensitivity_tab, export_tab
│   │   └── components/    # plot_view, tableau_view, navigation, solution_view
│   └── utils/             # formatting (fracción/decimal/LaTeX), examples
├── docs/                  # Manual de usuario (PDF y Word) y video de demostración
├── tests/                 # unittest: domain, application, presentation, utils, rendimiento
├── README.md
└── requirements.txt
```

Las capas dependen solo hacia adentro: `presentation -> application -> domain`; `utils` es transversal y `domain` no depende de él.

## Decisiones técnicas clave

1. **Fracciones exactas** (`Fraction`) y **M simbólico** (`ValorM`): sin errores de redondeo; los empates de degeneración se detectan con exactitud.
2. **Inmutabilidad**: `@dataclass(frozen=True)` y tuplas en modelo, pasos y solución.
3. **Iteraciones precalculadas**: el solver devuelve todos los pasos; navegar solo cambia un índice.
4. **Solo memoria**: el estado vive en `st.session_state`; PDF y JSON se generan en memoria y se descargan sin escribir en disco.
5. **Una sola fuente para la notación**: el mismo LaTeX se muestra en pantalla (KaTeX) y en el PDF (fuentes Computer Modern vía matplotlib mathtext, como texto vectorial).
6. **Pestañas perezosas**: solo se ejecuta la pestaña abierta, para que un modelo 20×20 responda con fluidez.

## Límites conocidos

- Todas las variables cumplen x ≥ 0 (no hay variables libres).
- Máximo 20 variables y 20 restricciones.
- El método gráfico solo aplica con exactamente 2 variables.
- Diseñada para tema claro y uso en laptop/escritorio.
- En modelos grandes (hasta 20 variables), la vista de las ecuaciones en pantalla puede degradarse, sobre todo en la forma estándar al resolver y cuando una ecuación se multiplica por -1. El PDF exportado sí las muestra bien.

## Estado del proyecto

| Sprint | Estado | Entregable |
| --- | --- | --- |
| Sprint 0 | Completado | Tipos de dominio, `ValorM`, `linalg`, esqueleto ejecutable, pruebas de rendimiento |
| Sprint 1 | Completado | Modelo, validación, estado de sesión, método gráfico |
| Sprint 2 | Completado | Gran M y casos especiales, navegación y tableau (HU-08/09) y modo Directa / Paso a paso (HU-15) listos |
| Sprint 3 | Completado | Fórmulas LaTeX, sensibilidad (HU-11/12), PDF (HU-13) y JSON (HU-14) listas. |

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
