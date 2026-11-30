# Rendimiento de la interfaz

Presupuesto (decisión 14): cada clic de navegación con 20×20 debe responder en menos de 1 s.

## Entorno

- Streamlit 1.66.1, Python 3.x, Windows 11, Chrome
- Servidor: `tools/medir_rendimiento.py` (AppTest, mediana de 6 clics)
- Navegador: DevTools → Performance, clic → pintado, mediana de 5

## Baseline (antes de cualquier cambio)

| Ejemplo | Carga | Resolver | Clic (mediana) | text_input |
|---|---|---|---|---|
| wyndor | 0.158s | 0.030s | 0.043s (min 0.030 / max 0.066) | 11 |
| grande_10x10 | 0.186s | 0.128s | 0.148s (min 0.141 / max 0.207) | 120 |
| grande_15x15 | 0.346s | 0.456s | 0.312s (min 0.298 / max 0.318) | 255 |
| grande_20x20 | 0.488s | 1.614s | 1.242s (min 1.118 / max 1.500) | 440 |

Navegador, 20×20 (mediana de 5): Siguiente 0.81155 s · Anterior 0,763988 s

Dominio (ya medido en tests/test_performance.py): `BigMSimplexSolver.solve` completo en 20×20 (Gran M solve 20x20: 0.0647s) ≈ 0,04–0,07 s. El presupuesto de 2 s del solver se cumple con holgura: el cuello de botella es la presentación, no el algoritmo.

## Experimento de aislamiento

Para confirmar la causa se anuló temporalmente `render_model_tab()` (retorno inmediato tras `_ensure_form_state()`) y se repitió la medición.

### Resultado

wyndor           carga  0.171s | resolver  0.033s | clic mediana  0.034s (min 0.027 / max 0.052) | text_input 0
grande_10x10     carga  0.150s | resolver  0.032s | clic mediana  0.029s (min 0.026 / max 0.037) | text_input 0
grande_15x15     carga  0.168s | resolver  0.114s | clic mediana  0.036s (min 0.027 / max 0.063) | text_input 0
grande_20x20     carga  0.162s | resolver  0.089s | clic mediana  0.033s (min 0.025 / max 0.043) | text_input 0

### Interpretación

Sin el formulario, el clic de 20×20 baja de 1,242 s a 0,033 s en servidor (≈37×) y `text_input` pasa de 440 a 0. La causa queda confirmada: el formulario dominaba el costo de cada rerun, y ese costo crece con el número de campos (120 → 0,148 s; 255 → 0,312 s; 440 → 1,242 s). Lo que queda sin formulario (tableau, sidebar, resto de la app) cuesta ≈0,03 s en todos los tamaños.

El experimento se revirtió y no se commiteó.

## Luego de Lazy Tabs

| Ejemplo | Carga | Resolver | Clic (mediana) | text_input |
|---|---|---|---|---|
| wyndor | 0.111s | 0.030s | 0.022s (min 0.020 / max 0.025) | 0 |
| grande_10x10 | 0.099s | 0.023s | 0.018s (min 0.015 / max 0.024) | 0 |
| grande_15x15 | 0.106s | 0.098s | 0.029s (min 0.022 / max 0.035) | 0 |
| grande_20x20 | 0.096s | 0.089s | 0.020s (min 0.018 / max 0.028) | 0 |

Efecto secundario corregido: al dejar de dibujarse, el radio de método perdía su valor al cambiar de pestaña (volvía a Gráfico). Se aplicó el mismo patrón de espejo que ya usaba `solve_mode` (`solve_method_choice`).
