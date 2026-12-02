"""
Demo automática del Solver de PL: recorre la app con Playwright, graba el video, guarda las
capturas del manual y, opcionalmente, añade voz (edge-tts + ffmpeg).

Preparación (una vez):
    pip install playwright edge-tts
    playwright install chromium
    winget install Gyan.FFmpeg        # solo para --audio (reinicia la terminal después)

Uso:
    1) En otra terminal:   streamlit run src/presentation/app.py
    2) Aquí:               python tools/demo_playwright.py                      # sin voz
                           python tools/demo_playwright.py --pace 1.5           # más lento
                           python tools/demo_playwright.py --only r2,r6         # solo algunas escenas
                           python tools/demo_playwright.py --strict             # se detiene en el primer error
                           python tools/demo_playwright.py --audio --voice es-CO-SalomeNeural --rate=-5% --pitch=-2Hz --pace 1.4

    Nota: con valores que empiezan por "-" usa la forma --rate=-5% (con "="), si no argparse falla.

Escenas (--only): manual, r2, r6, casos, sens, export, json, grande, reset

Salida (carpeta demo_out/):
    demo.webm                 video de toda la demo
    demo_narrado.mp4          video con voz (solo con --audio)
    NN_....png                capturas para el manual
    descargas/                PDF y JSON que descarga la demo

Voz: cada say("...") es una frase del guion. Con --audio se sintetizan antes de abrir el
navegador (deben ser literales de UNA línea con comillas dobles) y se mezclan en el segundo
exacto en que se dijeron durante la grabación.

Si una escena falla, se guarda ERROR_<escena>.png y se sigue con la siguiente (sin --strict).
"""
import argparse
import re
import shutil
import sys
from pathlib import Path
import asyncio
import hashlib
import subprocess
import time

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8501")
ap.add_argument("--out", default="demo_out")
ap.add_argument("--pace", type=float, default=1.0, help="multiplicador de pausas (>1 = más lento)")
ap.add_argument("--only", default="", help="escenas separadas por coma: manual,r2,r6,casos,sens,export,json,grande,reset")
ap.add_argument("--headless", action="store_true")
ap.add_argument("--no-video", action="store_true")
ap.add_argument("--strict", action="store_true")
ap.add_argument("--audio", action="store_true", help="narración con edge-tts + mezcla con ffmpeg")
ap.add_argument("--voice", default="es-CO-SalomeNeural")   # o es-CO-GonzaloNeural
ap.add_argument("--rate", default="+0%", help='velocidad de la voz, p. ej. "-10%%"')
ap.add_argument("--audio-offset", type=float, default=0.0, help="segundos para adelantar (-) o atrasar (+) la voz")
ap.add_argument("--pitch", default="+0Hz", help='tono, p. ej. "-2Hz"')
ARGS = ap.parse_args()

OUT = Path(ARGS.out)
DOWNLOADS = OUT / "descargas"
DOWNLOADS.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- utilidades

def pause(page, seconds: float) -> None:
    page.wait_for_timeout(int(seconds * 1000 * ARGS.pace))


def settle(page, extra: float = 0.8) -> None:
    """Espera a que Streamlit termine de re-ejecutar (el indicador 'Running' desaparece)."""
    page.wait_for_timeout(400)  # dar tiempo a que empiece el rerun
    try:
        page.locator('[data-testid="stStatusWidget"]').wait_for(state="hidden", timeout=90_000)
    except PWTimeout:
        pass
    pause(page, extra)


def dismiss_overlays(page, rounds: int = 3) -> None:
    """Cierra diálogos o avisos que Streamlit muestra al abrir (modales, novedades, banners)."""
    close_names = re.compile(
        r"^(close|cerrar|dismiss|got it|entendido|skip|omitir|no thanks|maybe later|not now|ahora no)$", re.I
    )
    for _ in range(rounds):
        dialog = page.locator('[role="dialog"], [data-testid="stModal"]')
        if dialog.count() == 0:
            return
        page.keyboard.press("Escape")          # lo más común: Esc cierra el modal
        page.wait_for_timeout(500)
        if dialog.count() == 0:
            return
        for btn in dialog.first.get_by_role("button").all():   # si no, botón de cerrar/omitir
            label = (btn.get_attribute("aria-label") or btn.inner_text() or "").strip()
            if close_names.match(label):
                btn.click()
                page.wait_for_timeout(500)
                break
    if page.locator('[role="dialog"], [data-testid="stModal"]').count():
        print("   ⚠️  Sigue habiendo un diálogo abierto; ciérralo a mano o ajusta dismiss_overlays().")

def shot(page, name: str) -> None:
    page.screenshot(path=str(OUT / f"{name}.png"))
    print(f"   📸 {name}.png")

TTS_DIR = OUT / "_tts"
CLIPS: dict[str, tuple[Path, float]] = {}   # texto -> (mp3, duración)
SPEECH: list[tuple[float, Path]] = []       # (segundo de inicio, mp3)
_st = {"t0": 0.0, "end": 0.0, "page": None}

_SPOKEN = [  # lo que el TTS lee mal; ajusta a gusto
    (r"(\d+)×(\d+)", r"\1 por \2"), (r"(\d+)/(\d+)", r"\1 sobre \2"),
    ("≥", " mayor o igual que "), ("≤", " menor o igual que "),
    ("×(−1)", " por menos uno"), ("−", " menos "), (" = ", " igual a "),
    ("RHS", "lado derecho"), ("Z\\*", "Z óptima"),
]


def spoken(text: str) -> str:
    for pat, rep in _SPOKEN:
        text = re.sub(pat, rep, text)
    return text


def prewarm_audio() -> None:
    import edge_tts
    TTS_DIR.mkdir(parents=True, exist_ok=True)
    texts = re.findall(r'say\(\s*"([^"\n]+)"\s*\)', Path(__file__).read_text(encoding="utf-8"))
    for text in dict.fromkeys(texts):
        key = hashlib.md5(f"{ARGS.voice}|{ARGS.rate}|{ARGS.pitch}|{text}".encode()).hexdigest()[:12]
        mp3 = TTS_DIR / f"{key}.mp3"
        if not mp3.exists():
            asyncio.run(edge_tts.Communicate(spoken(text), ARGS.voice, rate=ARGS.rate, pitch=ARGS.pitch).save(str(mp3)))
        dur = float(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(mp3)],
            capture_output=True, text=True, check=True).stdout.strip())
        CLIPS[text] = (mp3, dur)
    print(f"🔊 {len(CLIPS)} frases sintetizadas ({ARGS.voice})")


def say(text: str) -> None:
    print(f"   🎙  {text}")
    page = _st["page"]
    if not ARGS.audio or page is None:
        return
    if text not in CLIPS:
        print("   ⚠️  frase sin audio (¿no es un literal de una línea?)")
        return
    mp3, dur = CLIPS[text]
    now = time.monotonic() - _st["t0"]
    if now < _st["end"]:                       # la frase anterior sigue sonando
        page.wait_for_timeout(int((_st["end"] - now) * 1000))
        now = time.monotonic() - _st["t0"]
    SPEECH.append((max(0.0, now + ARGS.audio_offset), mp3))
    _st["end"] = now + dur + 0.3


def mux_audio(video: Path, out_mp4: Path) -> None:
    if not SPEECH:
        return
    cmd = ["ffmpeg", "-y", "-i", str(video)]
    for _, mp3 in SPEECH:
        cmd += ["-i", str(mp3)]
    delays = [f"[{i + 1}:a]adelay={int(t * 1000)}|{int(t * 1000)}[a{i}]" for i, (t, _) in enumerate(SPEECH)]
    labels = "".join(f"[a{i}]" for i in range(len(SPEECH)))
    fc = ";".join(delays) + f";{labels}amix=inputs={len(SPEECH)}:normalize=0[mix];[mix]loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
    cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out_mp4)]
    subprocess.run(cmd, check=True)
    print(f"🔊 Video con voz: {out_mp4}")

def tab(page, label: str) -> None:
    page.get_by_role("tab", name=re.compile(label)).first.click()
    settle(page, 1.0)


def button(page, pattern: str, timeout: int = 30_000):
    loc = page.get_by_role("button", name=re.compile(pattern)).first
    loc.wait_for(state="visible", timeout=timeout)
    return loc


def click_button(page, pattern: str, extra: float = 0.8) -> None:
    button(page, pattern).click()
    settle(page, extra)


def choose_radio(page, label: str, sidebar: bool = False) -> None:
    """Los radios de Streamlit ocultan el input: se hace clic en la etiqueta."""
    scope = page.locator('[data-testid="stSidebar"]') if sidebar else page.locator('[data-testid="stMain"], section.main').first
    scope.locator('[data-testid="stRadio"] label').filter(
        has_text=re.compile(rf"^\s*{re.escape(label)}\s*$")
    ).first.click()
    settle(page, 0.8)


def pick_example(page, name_regex) -> None:
    """Abre el selectbox de ejemplos (el primero de la pestaña), filtra y elige."""
    page.locator('[data-testid="stSelectbox"]').first.click()
    pause(page, 0.4)
    pattern = name_regex if isinstance(name_regex, re.Pattern) else re.compile(name_regex)
    page.get_by_role("option", name=pattern).first.click()
    pause(page, 0.5)


def solve(page, method: str, mode: str | None = None) -> None:
    tab(page, "Resolver")
    choose_radio(page, method)
    if mode:
        choose_radio(page, mode)
    click_button(page, r"Resolver$", 2.0)


def walk_iterations(page, max_steps: int = 40, stop_when_text: str | None = None) -> int:
    """Pulsa 'Siguiente' hasta que se deshabilite (o aparezca el texto indicado)."""
    steps = 0
    while steps < max_steps:
        nxt = page.get_by_role("button", name=re.compile("Siguiente")).first
        if nxt.count() == 0 or not nxt.is_enabled():
            break
        if stop_when_text and page.get_by_text(re.compile(stop_when_text)).count():
            break
        nxt.click()
        settle(page, 0.9)
        steps += 1
    return steps


def scroll_to_text(page, pattern: str, block: str = "start") -> None:
    loc = page.get_by_text(re.compile(pattern)).first
    loc.wait_for(state="attached", timeout=15_000)
    loc.evaluate(f"e => e.scrollIntoView({{block: '{block}'}})")
    pause(page, 0.4)


def scroll_to(page, selector: str) -> None:
    page.locator(selector).first.evaluate("e => e.scrollIntoView({block: 'start'})")
    pause(page, 0.4)


def try_click(page, pattern: str, timeout: int = 4_000, extra: float = 0.8) -> bool:
    try:
        button(page, pattern, timeout).click(timeout=timeout)
    except PWTimeout:
        return False
    settle(page, extra)
    return True


def load_and_confirm(page, name_regex: str) -> None:
    tab(page, "Definir Modelo")
    pick_example(page, name_regex)
    try_click(page, "Cargar ejemplo", 5_000, 1.2)     # si el selectbox ya carga solo, no falla
    try_click(page, "Confirmar modelo", 8_000, 1.2)   # si ya estaba confirmado, no aparece


def ensure_model(page, name_regex: str = "Mezcla de productos") -> None:
    if page.locator('[data-testid="stSidebar"]').get_by_text("Modelo confirmado").count() == 0:
        load_and_confirm(page, name_regex)


def last_iteration(page) -> None:
    b = page.get_by_role("button", name=re.compile("Última")).first
    if b.count() and b.is_enabled():
        b.click()
        settle(page, 1.0)


# ---------------------------------------------------------------- escenas

def escena_sens(page) -> None:
    say("En sensibilidad, los rangos siempre salen de la base final de Gran M, aunque el modelo se haya resuelto con el método gráfico.")
    load_and_confirm(page, "Mezcla de productos")
    solve(page, "Gráfico")
    tab(page, "Sensibilidad")
    shot(page, "12_sensibilidad_variables")
    scroll_to_text(page, "Síntesis de efectos")
    shot(page, "13_sensibilidad_sintesis")

def escena_manual(page) -> None:
    say("Empecemos definiendo un modelo a mano. Elegimos minimizar y escribimos los coeficientes. Si ponemos algo inválido, la aplicación lo marca de inmediato y no deja confirmar.")
    tab(page, "Definir Modelo")
    choose_radio(page, "Minimizar")
    obj = page.locator('[class*="st-key-obj_"] input')
    obj.nth(0).fill("abc")
    obj.nth(0).press("Enter")
    settle(page, 1.0)
    scroll_to_text(page, "Modelo con errores", block="center")
    shot(page, "19_validacion_error")
    say("Lo corregimos, y fíjate que acepta fracciones y coma decimal. La vista previa se actualiza sola, y también podemos agregar restricciones.")
    obj.nth(0).fill("3/2")
    obj.nth(0).press("Enter")
    settle(page, 0.8)
    obj.nth(1).fill("2,5")
    obj.nth(1).press("Enter")
    settle(page, 0.8)
    page.get_by_role("button", name=re.compile("Agregar restricción")).first.click()
    settle(page, 1.0)
    scroll_to_text(page, "Coeficientes de cada variable en Z")
    shot(page, "20_manual_modelo")


def escena_r2(page) -> None:
    say("Ahora, un ejemplo más exigente: minimizar, con una igualdad, una restricción de mayor o igual, y un lado derecho negativo. La vista previa está en LaTeX, y el modelo se valida antes de confirmarlo.")
    load_and_confirm(page, r"Rúbrica 2\b")
    shot(page, "01_modelo_r2")
    say("Lo resolvemos con Gran M, paso a paso. Primero aparece la forma estándar, con la nota del producto por menos uno, y la fila cero de menos Z.")
    solve(page, "Gran M", "Paso a paso")
    shot(page, "02_forma_estandar_r2")
    scroll_to_text(page, "Iteraciones")
    shot(page, "03_tableau_it0_r2")
    say("Ya en el tableau inicial, entra la variable con el coeficiente más negativo, empezando por las M. Y la razón mínima decide cuál sale de la base.")
    page.get_by_role("button", name=re.compile("Siguiente")).first.click()
    settle(page, 1.5)
    shot(page, "04_tableau_it1_r2")
    say("Podemos movernos entre iteraciones con Anterior, Primera, Última, o con el deslizador. Vamos directo a la última.")
    page.get_by_role("button", name=re.compile("Anterior")).first.click()
    settle(page, 0.8)
    last_iteration(page)
    scroll_to_text(page, "Solución final")
    shot(page, "05_solucion_final_r2")
    say("Y llegamos a la solución final: Z vale diecisiete quintos, en dos quintos, nueve quintos. Las holguras se calculan sobre el modelo original, y si cambiamos a decimal, solo cambia el formato.")
    choose_radio(page, "Decimal", sidebar=True)
    shot(page, "06_decimal_r2")
    choose_radio(page, "Fracción", sidebar=True)


def escena_r6(page) -> None:
    say("Ahora, un caso con óptimos múltiples. Gran M hace un pivote extra y guarda el segundo vértice óptimo.")
    load_and_confirm(page, r"Rúbrica 6\b")
    solve(page, "Gran M", "Paso a paso")
    last_iteration(page)
    scroll_to_text(page, "Segundo vértice óptimo", block="center")
    shot(page, "07_optimos_multiples_gran_m_r6")
    say("El mismo modelo, pero con el método gráfico. El segmento naranja une los dos óptimos, y la recta de isoutilidad va en rojo.")
    solve(page, "Gráfico")
    scroll_to(page, '[data-testid="stPlotlyChart"]')
    shot(page, "08_grafico_r6")
    scroll_to_text(page, "Vértices")
    shot(page, "09_tabla_vertices_r6")


def escena_casos(page) -> None:
    say("También maneja los casos difíciles. El ejemplo de Beale cicla con la regla de Dantzig, así que cuando se repite una base se activa la regla de Bland, y el método termina.")
    load_and_confirm(page, "Ciclado")
    solve(page, "Gran M", "Paso a paso")
    walk_iterations(page, stop_when_text=r"Bland|[Cc]icl")
    try:
        scroll_to_text(page, r"Bland|[Cc]icl", block="center")
    except PWTimeout:
        print("   ⚠️  No apareció el aviso de Bland/ciclado: ajusta el texto.")
    shot(page, "10_bland_beale")
    say("Y cuando el problema no es factible, el método no lanza una excepción: explica por qué.")
    load_and_confirm(page, r"Rúbrica 4\b")
    solve(page, "Gran M", "Paso a paso")
    last_iteration(page)
    scroll_to_text(page, "¿Por qué", block="center")
    page.get_by_text(re.compile("¿Por qué")).first.click()
    pause(page, 0.8)
    shot(page, "11_no_factible_r4")


def escena_export(page) -> None:
    say("Para terminar, exportamos. El PDF y el JSON se generan en memoria, y con modelos grandes el PDF puede tardar unos segundos.")
    ensure_model(page)
    solve(page, "Gran M", "Paso a paso")        # con 2 resultados aparece "Resultado a exportar"
    tab(page, "Exportar")
    if page.get_by_text("Resultado a exportar").count():
        choose_radio(page, "Gran M")
    shot(page, "14_exportar")
    with page.expect_download(timeout=120_000) as dl:
        button(page, "Descargar PDF").click()
    dl.value.save_as(str(DOWNLOADS / "procedimiento.pdf"))
    print("   ⬇️  procedimiento.pdf")
    pause(page, 1.0)
    with page.expect_download(timeout=30_000) as dl:
        button(page, r"Guardar problema \(JSON\)").click()
    dl.value.save_as(str(DOWNLOADS / "problema.json"))
    print("   ⬇️  problema.json")


def escena_json(page) -> None:
    say("Ese JSON se puede volver a cargar, y pasa por el mismo validador que la entrada manual.")
    json_path = DOWNLOADS / "problema.json"
    if not json_path.exists():
        print("   (omitida: primero corre la escena 'export')")
        return
    tab(page, "Definir Modelo")
    page.get_by_text("¿Qué formato acepta el archivo?").first.click()
    pause(page, 1.2)
    shot(page, "15a_formato_json")
    page.locator('input[type="file"]').first.set_input_files(str(json_path))
    settle(page, 1.5)
    shot(page, "15_json_cargado")


def escena_grande(page) -> None:
    say("Veamos qué tan grande puede ser el modelo. Hasta veinte por veinte, resuelto en menos de dos segundos, con el formulario organizado en bloques de seis.")
    tab(page, "Definir Modelo")
    pick_example(page, re.compile(r"grande.*20", re.I))
    try_click(page, "Cargar ejemplo", 5_000, 2.0)
    scroll_to_text(page, "Coeficientes de cada variable en Z")
    shot(page, "16_formulario_20x20")
    try_click(page, "Confirmar modelo", 8_000, 1.5)
    tab(page, "Resolver")
    say("Aquí el método gráfico se bloquea porque hay más de dos variables, y la aplicación lo explica.")
    choose_radio(page, "Gráfico")
    shot(page, "16b_grafico_no_aplica")
    solve(page, "Gran M", "Paso a paso")
    exp = page.get_by_text(re.compile(r"Ver las \d+ ecuaciones")).first
    if exp.count():
        exp.scroll_into_view_if_needed()
        exp.click()
        pause(page, 0.8)
        shot(page, "17a_ecuaciones_20x20")
    scroll_to_text(page, "Iteraciones")
    shot(page, "17_tableau_20x20")
    say("Y en modo directa, con más de seis variables, la solución se muestra en una tabla.")
    choose_radio(page, "Directa")
    scroll_to(page, ".st-key-result_card")
    shot(page, "18_directa_20x20")


def escena_reset(page) -> None:
    say("Y si queremos empezar de cero, reiniciar la sesión limpia el modelo, la solución y la configuración. Gracias por ver la demo.")
    page.get_by_role("button", name=re.compile("Reiniciar sesión")).first.click()
    pause(page, 0.8)
    shot(page, "21_reiniciar_popover")
    click_button(page, "Sí, reiniciar todo", 1.5)
    shot(page, "22_sesion_reiniciada")


SCENES = {
    "manual": escena_manual, "r2": escena_r2, "r6": escena_r6, "casos": escena_casos,
    "sens": escena_sens, "export": escena_export, "json": escena_json,
    "grande": escena_grande, "reset": escena_reset,
}


# ---------------------------------------------------------------- main

def main() -> int:
    wanted = [s.strip() for s in ARGS.only.split(",") if s.strip()] or list(SCENES)
    unknown = [s for s in wanted if s not in SCENES]
    if unknown:
        print(f"Escenas desconocidas: {unknown}. Válidas: {list(SCENES)}")
        return 2
    
    if ARGS.audio:
        prewarm_audio()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=ARGS.headless)
        ctx_args = dict(viewport={"width": 1366, "height": 768}, accept_downloads=True)

        # Pasada previa SIN video: abre la app, cierra el diálogo inicial y guarda el estado del
        # navegador (localStorage/cookies). Si Streamlit recuerda que ya lo viste, en la pasada
        # grabada no vuelve a salir.
        state_file = OUT / "_state.json"
        warm = browser.new_context(**ctx_args)
        warm_page = warm.new_page()
        warm_page.goto(ARGS.url)
        settle(warm_page, 2.0)
        dismiss_overlays(warm_page)
        warm_page.wait_for_timeout(1000)
        warm.storage_state(path=str(state_file))
        warm.close()
        ctx_args["storage_state"] = str(state_file)

        if not ARGS.no_video:
            ctx_args.update(record_video_dir=str(OUT / "_video"), record_video_size={"width": 1366, "height": 768})
        ctx = browser.new_context(**ctx_args)
        _st["t0"] = time.monotonic()
        page = ctx.new_page()
        _st["page"] = page
        page.set_default_timeout(30_000)
        page.goto(ARGS.url)
        settle(page, 2.0)
        dismiss_overlays(page)   # por si el diálogo reaparece en cada sesión
        say("Hola. Este es el Solver de Programación Lineal. Resuelve con el método gráfico o con Gran M, usa aritmética exacta con fracciones, y todo ocurre en memoria.")
        shot(page, "00_inicio")

        failures = []
        for key in wanted:
            print(f"\n▶ Escena: {key}")
            try:
                SCENES[key](page)
            except Exception as exc:  # noqa: BLE001 - queremos seguir grabando
                print(f"   ❌ {key}: {exc}")
                failures.append(key)
                try:
                    page.screenshot(path=str(OUT / f"ERROR_{key}.png"))
                except Exception:
                    pass
                if ARGS.strict:
                    break

        remaining = _st["end"] - (time.monotonic() - _st["t0"])
        if ARGS.audio and remaining > 0:
            page.wait_for_timeout(int(remaining * 1000))
        
        pause(page, 1.5)
        video = page.video
        ctx.close()  # el video se escribe al cerrar el contexto
        if video and not ARGS.no_video:
            shutil.move(video.path(), OUT / "demo.webm")
            shutil.rmtree(OUT / "_video", ignore_errors=True)
            print(f"\n🎬 Video: {OUT / 'demo.webm'}")
            if ARGS.audio:
                mux_audio(OUT / "demo.webm", OUT / "demo_narrado.mp4")
        browser.close()

    print("\nListo." if not failures else f"\nTerminó con fallos en: {failures}")
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())