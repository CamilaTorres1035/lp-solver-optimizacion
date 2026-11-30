# Rendimiento de la interfaz

Presupuesto (decisión 14): cada clic de navegación con 20×20 debe responder en menos de 1 s. El documento de partida citaba 2,6 s; en la medición de este sprint, en el navegador, el clic ya estaba en ≈0,8 s antes de cualquier cambio(ver Baseline).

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

Navegador, 20×20 (mediana de 5, DevTools → Performance, clic → pintado):
Siguiente 0,81 s · Anterior 0,76 s. No se midieron Última, Resolver ni carga inicial en navegador.

Dominio (ya medido en tests/test_performance.py): `BigMSimplexSolver.solve` completo en 20×20 (Gran M solve 20x20: 0.0647s) ≈ 0,04–0,07 s. El presupuesto de 2 s del solver se cumple con holgura: el cuello de botella es la presentación, no el algoritmo.

## Experimento de aislamiento

Para confirmar la causa se anuló temporalmente `render_model_tab()` (retorno inmediato tras `_ensure_form_state()`) y se repitió la medición.

### Resultado

```text
wyndor           carga  0.171s | resolver  0.033s | clic mediana  0.034s (min 0.027 / max 0.052) | text_input 0
grande_10x10     carga  0.150s | resolver  0.032s | clic mediana  0.029s (min 0.026 / max 0.037) | text_input 0
grande_15x15     carga  0.168s | resolver  0.114s | clic mediana  0.036s (min 0.027 / max 0.063) | text_input 0
grande_20x20     carga  0.162s | resolver  0.089s | clic mediana  0.033s (min 0.025 / max 0.043) | text_input 0
```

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

## Conclusión

**Qué se aplicó.** Ejecución perezosa de pestañas: `st.tabs(..., on_change="rerun")` y `if tab.open:` en `app.py`, de modo que solo se ejecuta la pestaña activa. Se añadió además el espejo `solve_method_choice` en `solve_tab.py` y pruebas en `tests/presentation/test_app_lazy_tabs.py`.

**Qué se logró (servidor, AppTest).** Con 20×20 el clic de navegación baja de 1,242 s a 0,020 s y `text_input` por rerun pasa de 440 a 0. El experimento de aislamiento confirmó que el formulario era la causa del costo, y que ese costo crece con el número de campos.

**Contra el presupuesto.** En el navegador, el clic de 20×20 ya medía ≈0,8 s antes del cambio, por debajo de 1 s. No se repitió la medición en navegador después del cambio, así que la mejora en navegador no está cuantificada; la evidencia del después es solo de servidor. Se espera una mejora porque el servidor deja de reconstruir 440 campos por clic, pero no está medida.

**Límites conocidos.**

- Cada cambio de pestaña es ahora un rerun al servidor. El costo de pasar a Definir Modelo con 20×20 no se midió.
- No se aplicó `@st.fragment`: con el presupuesto ya cumplido, no se justificaba el riesgo extra, y AppTest no puede medir reruns parciales.
- La medición en navegador depende de dónde se detenga el cronómetro; el primer paint puede ser anterior al tableau completo.

**Pendiente.**

- Si el HTML del tableau de 65 columnas resultara ser un cuello en otras máquinas, queda como mejora para columnas fijas (decisión 14).
- **Glitch Fracción/Decimal.** Al conmutar el formato en el sidebar, la primera pulsación se revertía. Causa probable: el radio no tenía `key` y su `index` dependía de su propia salida, lo que cambia la identidad del widget entre reruns. Se le asignó `key="number_format"` y se eliminó el `index`. AppTest no reproduce el síntoma, así que la confirmación se hizo a mano en el navegador.
