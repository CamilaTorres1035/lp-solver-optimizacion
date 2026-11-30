# Rendimiento de la interfaz

Presupuesto (decisión 14): cada clic de navegación con 20×20 debe responder en menos de 1 s. Medición previa del documento: 2,6 s.

## Entorno

- Streamlit 1.66.1, Python 3.x, Windows 11, Chrome
- Servidor: `tools/medir_rendimiento.py` (AppTest, mediana de 6 clics)
- Navegador: DevTools → Performance, clic → pintado, mediana de 5

## Baseline (antes de cualquier cambio)

| Ejemplo | Carga | Resolver | Clic (mediana) | text_input |
|---|---|---|---|---|
| wyndor | 2.356s | 2.125s | 0.045s (min 0.033 / max 0.063) | 11 |
| grande_10x10 | 0.186s | 0.128s | 0.148s (min 0.141 / max 0.207) | 120 |
| grande_15x15 | 0.346s | 0.456s | 0.312s (min 0.298 / max 0.318) | 255 |
| grande_20x20 | 0.488s | 1.614s | 1.242s (min 1.118 / max 1.500) | 440 |

Navegador, 20×20 (mediana de 5): Siguiente 0.81155 s · Anterior 0,763988 s

Dominio (ya medido en tests/test_performance.py): `BigMSimplexSolver.solve` completo en 20×20 (Gran M solve 20x20: 0.0647s) ≈ 0,04–0,07 s. El presupuesto de 2 s del solver se cumple con holgura: el cuello de botella es la presentación, no el algoritmo.
