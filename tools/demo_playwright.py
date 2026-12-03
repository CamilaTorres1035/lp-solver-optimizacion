"""
Demo automática del Solver de PL: recorre la app con Playwright, graba el video continuo,
corta cada escena en clips independientes para locución y guarda las capturas del manual.

Preparación (una vez):
    pip install playwright edge-tts
    playwright install chromium
    winget install Gyan.FFmpeg        # para codificar MP4 a 30 fps y cortar escenas (reinicia la terminal)

Uso:
    1) En otra terminal:   streamlit run src/presentation/app.py
    2) Aquí:               python tools/demo_playwright.py --split-scenes --pace 1.15   # ~5 min + clips por escena
                           python tools/demo_playwright.py --only manual,r6 --split-scenes
                           python tools/demo_playwright.py --no-cursor                  # sin cursor animado
                           python tools/demo_playwright.py --strict                     # se detiene en el primer error
                           python tools/demo_playwright.py --audio --voice es-CO-SalomeNeural --rate=-5% --pitch=-2Hz --pace 1.15

    Nota: con valores que empiezan por "-" usa la forma --rate=-5% (con "="), si no argparse falla.

Escenas (--only): manual, r2, r6, casos, sens, export, json, grande, reset

Salida (carpeta demo_out/):
    demo.webm                 grabación cruda de Playwright (fps variable)
    demo.mp4                  video continuo a 30 fps constantes (crf 18, ideal para README)
    demo_narrado.mp4          video continuo con voz TTS (solo con --audio + ffmpeg)
    escenas/01_....mp4        clips individuales a 30 fps constantes (con --split-scenes)
    escenas/guion_escenas.txt guion agrupado por escena y sugerencia de reparto para 3 voces
    timeline.json             marcas de tiempo exactas (en segundos) de cada frase del guion
    guion.srt                 subtítulos generados a partir del guion y sus tiempos
    NN_....png                capturas para el manual
    descargas/                PDF y JSON que descarga la demo

Si una escena falla, se guarda ERROR_<escena>.png y se sigue con la siguiente (sin --strict).
"""
import argparse
import asyncio
import hashlib
import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8501")
ap.add_argument("--out", default="demo_out")
ap.add_argument("--pace", type=float, default=1.15, help="multiplicador de pausas (~1.15 para ~5 min)")
ap.add_argument("--only", default="", help="escenas separadas por coma: manual,r2,r6,casos,sens,export,json,grande,reset")
ap.add_argument("--headless", action="store_true")
ap.add_argument("--no-video", action="store_true")
ap.add_argument("--no-cursor", action="store_true", help="sin cursor falso ni deslizamiento")
ap.add_argument("--split-scenes", action="store_true", help="exporta además un MP4 independiente por cada escena")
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
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        if dialog.count() == 0:
            return
        for btn in dialog.first.get_by_role("button").all():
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


CURSOR_JS = r"""
(() => {
  if (window.top !== window) return;
  const init = () => {
    if (document.getElementById('__cur')) return;
    const c = document.createElement('div');
    c.id = '__cur';
    c.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;transform:translate(-100px,-100px);will-change:transform;';
    c.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" style="margin:-2px 0 0 -3px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.45))"><path d="M3 2l7 19 3-8 8-3z" fill="#111" stroke="#fff" stroke-width="1.5" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(c);

    addEventListener('mousemove', e => {
      c.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`;
    }, true);

    addEventListener('mousedown', e => {
      const r = document.createElement('div');
      r.style.cssText = `position:fixed;left:${e.clientX - 16}px;top:${e.clientY - 16}px;width:32px;height:32px;border-radius:50%;border:2.5px solid rgba(255,75,75,.85);pointer-events:none;z-index:2147483646;transition:transform .4s ease-out,opacity .4s ease-out;`;
      document.documentElement.appendChild(r);
      requestAnimationFrame(() => { r.style.transform = 'scale(1.9)'; r.style.opacity = '0'; });
      setTimeout(() => r.remove(), 420);
    }, true);
  };
  if (document.documentElement) init(); else addEventListener('DOMContentLoaded', init);
})();
"""

_mouse = {"x": 680.0, "y": 380.0}


def smooth_scroll_to_locator(loc, block: str = "center", duration_ms: int = 750) -> None:
    """Desplaza suavemente el contenedor real de Streamlit hasta el elemento usando requestAnimationFrame."""
    loc.wait_for(state="attached", timeout=15_000)
    did_scroll = loc.evaluate(
        """(el, opts) => {
            let scroller = el.parentElement;
            while (scroller && scroller !== document.body) {
                const st = getComputedStyle(scroller);
                if ((st.overflowY === 'auto' || st.overflowY === 'scroll') && scroller.scrollHeight > scroller.clientHeight + 5) {
                    break;
                }
                scroller = scroller.parentElement;
            }
            if (!scroller || scroller === document.body) {
                scroller = document.scrollingElement || document.documentElement;
            }

            const sRect = scroller === document.documentElement
                ? { top: 0, height: window.innerHeight }
                : scroller.getBoundingClientRect();
            const eRect = el.getBoundingClientRect();

            const margin = 80;
            if (eRect.top >= sRect.top + margin && eRect.bottom <= sRect.top + sRect.height - margin) {
                return false;
            }

            let offsetInScroller = eRect.top - sRect.top;
            if (opts.block === 'center') {
                offsetInScroller -= (sRect.height / 2 - eRect.height / 2);
            } else {
                offsetInScroller -= 70;
            }

            const startY = scroller.scrollTop;
            const maxScroll = scroller.scrollHeight - scroller.clientHeight;
            const targetY = Math.max(0, Math.min(maxScroll, startY + offsetInScroller));
            const delta = targetY - startY;

            if (Math.abs(delta) < 4) return false;

            const dur = Math.min(1100, Math.max(380, Math.abs(delta) * 0.75, opts.duration));
            const t0 = performance.now();

            return new Promise(resolve => {
                function step(now) {
                    const p = Math.min(1, (now - t0) / dur);
                    const ease = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
                    scroller.scrollTop = startY + delta * ease;
                    if (p < 1) {
                        requestAnimationFrame(step);
                    } else {
                        resolve(true);
                    }
                }
                requestAnimationFrame(step);
            });
        }""",
        {"block": block, "duration": duration_ms},
    )
    if did_scroll:
        loc.page.wait_for_timeout(160)


def glide_to(page, tx: float, ty: float) -> None:
    """Mueve el cursor siguiendo una curva de Bézier con aceleración y frenado humano."""
    sx, sy = _mouse["x"], _mouse["y"]
    dist = math.hypot(tx - sx, ty - sy)
    if dist < 2:
        return

    spread = min(140.0, dist * 0.28)
    side = random.choice([-1, 1])
    nx, ny = -(ty - sy) / dist, (tx - sx) / dist

    cx1 = sx + (tx - sx) * 0.30 + nx * spread * side * random.uniform(0.4, 1.0)
    cy1 = sy + (ty - sy) * 0.30 + ny * spread * side * random.uniform(0.4, 1.0)
    cx2 = sx + (tx - sx) * 0.75 + nx * spread * side * random.uniform(0.1, 0.5)
    cy2 = sy + (ty - sy) * 0.75 + ny * spread * side * random.uniform(0.1, 0.5)

    steps = max(18, min(45, int(dist / 16)))
    total_ms = min(750, max(240, dist * 0.85))
    step_delay = total_ms / steps

    for i in range(1, steps + 1):
        u = i / steps
        t = u * u * (3.0 - 2.0 * u)
        mt = 1.0 - t

        bx = (mt**3) * sx + 3 * (mt**2) * t * cx1 + 3 * mt * (t**2) * cx2 + (t**3) * tx
        by = (mt**3) * sy + 3 * (mt**2) * t * cy1 + 3 * mt * (t**2) * cy2 + (t**3) * ty

        if i < steps:
            bx += random.uniform(-0.8, 0.8)
            by += random.uniform(-0.8, 0.8)

        page.mouse.move(bx, by)
        page.wait_for_timeout(int(step_delay))

    page.wait_for_timeout(random.randint(60, 120))
    _mouse.update(x=tx, y=ty)


_orig_click = Locator.click


def _glide_click(self, *args, **kwargs):
    if not ARGS.no_cursor:
        try:
            smooth_scroll_to_locator(self, block="center", duration_ms=650)
            box = self.bounding_box(timeout=5_000)
            if box:
                rx = box["x"] + box["width"] * random.uniform(0.35, 0.65)
                ry = box["y"] + box["height"] * random.uniform(0.35, 0.65)
                glide_to(self.page, rx, ry)
        except Exception:  # noqa: BLE001
            pass
    return _orig_click(self, *args, **kwargs)


Locator.click = _glide_click


def human_type(page, text: str, delay: int = 65, press_enter: bool = True) -> None:
    """Escribe carácter por carácter con cadencia humana en el campo actualmente enfocado."""
    page.keyboard.press("Control+A")
    page.wait_for_timeout(random.randint(80, 160))
    for ch in text:
        page.keyboard.type(ch)
        page.wait_for_timeout(random.randint(int(delay * 0.6), int(delay * 1.6)))
    page.wait_for_timeout(random.randint(90, 180))
    if press_enter:
        page.keyboard.press("Enter")


def type_into(loc, text: str, delay: int = 65, press_enter: bool = True) -> None:
    loc.click()
    human_type(loc.page, text, delay=delay, press_enter=press_enter)


TTS_DIR = OUT / "_tts"
CLIPS: dict[str, tuple[Path, float]] = {}   # texto -> (mp3, duración)
TIMELINE: list[tuple[float, str]] = []      # (segundo del video, frase)
SCENE_RANGES: list[tuple[str, float, float]] = []   # (nombre_escena, inicio_s, fin_s)
_st = {"t0": 0.0, "dur": 0.0, "page": None}

_SPOKEN = [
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
    TIMELINE.append((round(time.monotonic() - _st["t0"], 2), text))


def write_timeline() -> None:
    (OUT / "timeline.json").write_text(
        json.dumps([{"t": t, "text": x} for t, x in TIMELINE], ensure_ascii=False, indent=1), encoding="utf-8")

    def ts(s: float) -> str:
        return f"{int(s // 3600):02}:{int(s % 3600 // 60):02}:{s % 60:06.3f}".replace(".", ",")

    lines = []
    for i, (t, x) in enumerate(TIMELINE, 1):
        nxt = TIMELINE[i][0] if i < len(TIMELINE) else t + 6
        end = min(nxt, t + max(3.0, len(x) / 14))
        lines += [str(i), f"{ts(t)} --> {ts(end)}", x, ""]
    (OUT / "guion.srt").write_text("\n".join(lines), encoding="utf-8")


def encode_video(video: Path, out_mp4: Path, with_audio: bool) -> None:
    placed, free = [], 0.0
    if with_audio:
        for t, text in TIMELINE:
            if text not in CLIPS:
                continue
            mp3, dur = CLIPS[text]
            start = max(t + ARGS.audio_offset, free, 0.0)
            placed.append((start, mp3))
            free = start + dur + 0.25
    extra = max(0.0, free - _st["dur"])
    vf = "fps=30" + (f",tpad=stop_mode=clone:stop_duration={extra:.2f}" if extra else "")
    cmd = ["ffmpeg", "-y", "-i", str(video)]
    if placed:
        for _, mp3 in placed:
            cmd += ["-i", str(mp3)]
        delays = [f"[{i + 1}:a]adelay={int(t * 1000)}|{int(t * 1000)}[a{i}]" for i, (t, _) in enumerate(placed)]
        labels = "".join(f"[a{i}]" for i in range(len(placed)))
        fc = (f"[0:v]{vf}[v];" + ";".join(delays) +
              f";{labels}amix=inputs={len(placed)}:normalize=0[mix];[mix]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[aout]", "-c:a", "aac"]
    else:
        cmd += ["-vf", vf]
    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", str(out_mp4)]
    subprocess.run(cmd, check=True)
    print(f"🎞  {out_mp4}")


def split_scenes(master_mp4: Path) -> None:
    """Corta el MP4 maestro (30 fps) en clips individuales por escena para facilitar el voice over."""
    scenes_dir = OUT / "escenas"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    voice_map = {
        "manual": "Voz 1 (Definición y Gran M paso a paso)",
        "r2": "Voz 1 (Definición y Gran M paso a paso)",
        "r6": "Voz 2 (Método gráfico, casos especiales y sensibilidad)",
        "casos": "Voz 2 (Método gráfico, casos especiales y sensibilidad)",
        "sens": "Voz 2 (Método gráfico, casos especiales y sensibilidad)",
        "export": "Voz 3 (Exportación, JSON, escalabilidad 20×20 y cierre)",
        "json": "Voz 3 (Exportación, JSON, escalabilidad 20×20 y cierre)",
        "grande": "Voz 3 (Exportación, JSON, escalabilidad 20×20 y cierre)",
        "reset": "Voz 3 (Exportación, JSON, escalabilidad 20×20 y cierre)",
    }

    guide = [
        f"Duración total del video: {_st['dur']:.1f} s ({_st['dur'] / 60:.2f} min)",
        "Reparto sugerido para 3 voces:",
        "  - Voz 1: 01_manual + 02_r2",
        "  - Voz 2: 03_r6 + 04_casos + 05_sens",
        "  - Voz 3: 06_export + 07_json + 08_grande + 09_reset",
        "",
    ]

    for idx, (name, t_start, t_end) in enumerate(SCENE_RANGES, 1):
        out_clip = scenes_dir / f"{idx:02}_{name}.mp4"
        dur = max(0.5, t_end - t_start)
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{t_start:.3f}", "-i", str(master_mp4),
             "-t", f"{dur:.3f}", "-c", "copy", str(out_clip)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        print(f"✂️  {out_clip} ({dur:.1f}s)")

        frases = [txt for t, txt in TIMELINE if t_start <= t <= t_end + 0.1]
        who = voice_map.get(name, "Locutor")
        guide.append(f"=== {idx:02}_{name}.mp4 ({t_start:.1f}s - {t_end:.1f}s | {dur:.1f}s) — {who} ===")
        guide.extend(f"  - {f}" for f in frases)
        guide.append("")

    (scenes_dir / "guion_escenas.txt").write_text("\n".join(guide), encoding="utf-8")


# ---------------------------------------------------------------- helpers UI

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


def open_load_expander(page) -> None:
    """Abre el expander donde viven cargar ejemplo y cargar JSON si está cerrado."""
    main = page.locator('[data-testid="stMain"], section.main').first
    # Si ya está visible el selectbox o el uploader de archivos, ya está abierto
    if main.locator('[data-testid="stSelectbox"]').first.is_visible():
        return
    exp = main.locator('[data-testid="stExpander"]').first
    if exp.count():
        exp.locator("summary").first.click()
        pause(page, 0.5)


def pick_example(page, name_regex) -> None:
    """Abre el expander si hace falta, despliega el selectbox de ejemplos y elige."""
    open_load_expander(page)
    page.locator('[data-testid="stSelectbox"]').first.click()
    pause(page, 0.4)
    pattern = name_regex if isinstance(name_regex, re.Pattern) else re.compile(name_regex)
    page.get_by_role("option", name=pattern).first.click()
    pause(page, 0.5)


def solve(page, method: str, mode: str | None = None) -> None:
    if page.get_by_role("tab", name=re.compile("Resolver")).first.get_attribute("aria-selected") != "true":
        tab(page, "Resolver")
    choose_radio(page, method)
    if mode:
        choose_radio(page, mode)
    click_button(page, r"^Resolver$", 2.0)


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
    smooth_scroll_to_locator(loc, block=block, duration_ms=850)


def scroll_to(page, selector: str) -> None:
    loc = page.locator(selector).first
    smooth_scroll_to_locator(loc, block="start", duration_ms=850)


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
    try_click(page, "Cargar ejemplo", 4_000, 1.0)
    # En la nueva UI el botón principal es "Confirmar modelo e ir a resolver" (y abre Resolver solo)
    if not try_click(page, r"Confirmar modelo", 6_000, 1.2):
        try_click(page, r"Ir a Resolver", 4_000, 1.0)


def ensure_model(page, name_regex: str = "Mezcla de productos") -> None:
    if page.locator('[data-testid="stSidebar"]').get_by_text("Modelo confirmado").count() == 0:
        load_and_confirm(page, name_regex)


def last_iteration(page) -> None:
    b = page.get_by_role("button", name=re.compile("Última")).first
    if b.count() and b.is_enabled():
        b.click()
        settle(page, 1.0)


# ---------------------------------------------------------------- escenas

def escena_manual(page) -> None:
    say("Empecemos definiendo un modelo a mano. Elegimos minimizar y escribimos los coeficientes. Si ponemos algo inválido, la aplicación lo marca de inmediato y no deja confirmar.")
    tab(page, "Definir Modelo")
    choose_radio(page, "Minimizar")
    obj = page.locator('[class*="st-key-obj_"] input')
    type_into(obj.nth(0), "abc")
    settle(page, 1.2)
    scroll_to_text(page, "Modelo con errores", block="center")
    shot(page, "19_validacion_error")
    pause(page, 1.0)

    say("Lo corregimos y pulsamos Enter: el foco salta solo al siguiente campo. Acepta fracciones y coma decimal, actualiza la vista previa en tiempo real y permite agregar restricciones.")
    type_into(obj.nth(0), "3/2", press_enter=True)
    settle(page, 0.9)
    # Aprovecha el salto automático de foco por Enter en el formulario (app.py)
    human_type(page, "2,5", press_enter=True)
    settle(page, 0.9)

    page.get_by_role("button", name=re.compile("Agregar restricción")).first.click()
    settle(page, 1.2)
    scroll_to_text(page, "Coeficientes de cada variable en Z")
    shot(page, "20_manual_modelo")
    pause(page, 1.2)


def escena_r2(page) -> None:
    say("Ahora carguemos un ejemplo más exigente desde el panel plegable: minimizar, con igualdad, mayor o igual y lado derecho negativo. Con un clic confirmamos y pasamos directo a resolver.")
    tab(page, "Definir Modelo")
    pick_example(page, r"Rúbrica 2\b")
    try_click(page, "Cargar ejemplo", 4_000, 1.0)
    shot(page, "01_modelo_r2")
    pause(page, 1.0)

    click_button(page, r"Confirmar modelo e ir a resolver", 1.2)

    say("Lo resolvemos con Gran M, paso a paso. Primero aparece la forma estándar, con la nota del producto por menos uno y la fila cero de menos Z.")
    solve(page, "Gran M", "Paso a paso")
    shot(page, "02_forma_estandar_r2")
    pause(page, 1.2)

    scroll_to_text(page, "Iteraciones")
    shot(page, "03_tableau_it0_r2")
    pause(page, 1.2)

    say("En el tableau inicial entra la variable con el coeficiente más negativo, empezando por las M, y la razón mínima decide cuál sale de la base.")
    page.get_by_role("button", name=re.compile("Siguiente")).first.click()
    settle(page, 1.6)
    shot(page, "04_tableau_it1_r2")
    pause(page, 1.0)

    say("Podemos movernos entre iteraciones con Anterior, Primera, Última, o con el deslizador. Vamos directo a la última.")
    page.get_by_role("button", name=re.compile("Anterior")).first.click()
    settle(page, 0.9)
    last_iteration(page)
    scroll_to_text(page, "Solución final")
    shot(page, "05_solucion_final_r2")
    pause(page, 1.2)

    say("Llegamos a la solución final: Z vale diecisiete quintos, en dos quintos, nueve quintos. Las holguras se calculan sobre el modelo original, y si cambiamos a decimal, solo cambia el formato.")
    choose_radio(page, "Decimal", sidebar=True)
    pause(page, 1.0)
    shot(page, "06_decimal_r2")
    choose_radio(page, "Fracción", sidebar=True)
    pause(page, 0.8)


def escena_r6(page) -> None:
    say("Ahora veamos un caso con óptimos múltiples. Gran M realiza un pivote adicional y muestra los dos vértices óptimos.")
    load_and_confirm(page, r"Rúbrica 6\b")
    solve(page, "Gran M", "Paso a paso")
    last_iteration(page)
    scroll_to_text(page, "Segundo vértice óptimo", block="center")
    shot(page, "07_optimos_multiples_gran_m_r6")
    pause(page, 1.2)

    say("El mismo modelo con el método gráfico. Podemos animar o mover el deslizador de isoutilidad para ver cómo avanza la recta hasta tocar todo el segmento óptimo.")
    solve(page, "Gráfico")
    chart = page.locator('[data-testid="stPlotlyChart"]').first
    smooth_scroll_to_locator(chart, block="center", duration_ms=850)
    pause(page, 0.8)

    try:
        anim_btn = chart.locator("g.updatemenu-button").filter(has_text="Animar").first
        if anim_btn.count():
            box = anim_btn.bounding_box(timeout=3_000)
            if box and not ARGS.no_cursor:
                glide_to(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            anim_btn.dispatch_event("click")
            pause(page, 3.6)

            opt_btn = chart.locator("g.updatemenu-button").filter(has_text="Óptimo").first
            if opt_btn.count():
                box = opt_btn.bounding_box(timeout=3_000)
                if box and not ARGS.no_cursor:
                    glide_to(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                opt_btn.dispatch_event("click")
                pause(page, 0.8)
    except Exception as exc:  # noqa: BLE001
        print(f"   ⚠️  No se pudo animar el deslizador de Plotly: {exc}")

    shot(page, "08_grafico_r6")
    pause(page, 1.0)

    scroll_to_text(page, "Vértices")
    shot(page, "09_tabla_vertices_r6")
    pause(page, 1.0)


def escena_casos(page) -> None:
    say("También maneja los casos difíciles. El ejemplo de Beale cicla con la regla de Dantzig, así que cuando se repite una base se activa la regla de Bland y el método termina.")
    load_and_confirm(page, "Ciclado")
    solve(page, "Gran M", "Paso a paso")
    walk_iterations(page, stop_when_text=r"Bland|[Cc]icl")
    try:
        scroll_to_text(page, r"Bland|[Cc]icl", block="center")
    except PWTimeout:
        print("   ⚠️  No apareció el aviso de Bland/ciclado: ajusta el texto.")
    shot(page, "10_bland_beale")
    pause(page, 1.2)

    say("Y cuando el problema no es factible, el método no lanza una excepción: explica paso a paso por qué.")
    load_and_confirm(page, r"Rúbrica 4\b")
    solve(page, "Gran M", "Paso a paso")
    last_iteration(page)
    scroll_to_text(page, "¿Por qué", block="center")
    page.get_by_text(re.compile("¿Por qué")).first.click()
    pause(page, 1.2)
    shot(page, "11_no_factible_r4")
    pause(page, 1.0)


def escena_sens(page) -> None:
    say("En sensibilidad, los rangos siempre salen de la base final de Gran M, aunque el modelo se haya resuelto con el método gráfico. Desde la barra de estado saltamos directo.")
    load_and_confirm(page, "Mezcla de productos")
    solve(page, "Gráfico")
    # Usa el nuevo botón de navegación rápida en la barra lateral
    if not try_click(page, r"Ver sensibilidad", 4_000, 1.2):
        tab(page, "Sensibilidad")
    shot(page, "12_sensibilidad_variables")
    pause(page, 1.2)
    scroll_to_text(page, "Síntesis de efectos")
    shot(page, "13_sensibilidad_sintesis")
    pause(page, 1.2)


def escena_export(page) -> None:
    say("Para exportar, la barra lateral nos lleva de vuelta a Resolver si queremos comparar métodos, o pasamos a la pestaña Exportar para generar el PDF y el JSON en memoria.")
    ensure_model(page)
    if not try_click(page, r"Ir a Resolver", 4_000, 1.0):
        tab(page, "Resolver")
    solve(page, "Gran M", "Paso a paso")
    tab(page, "Exportar")
    if page.get_by_text("Resultado a exportar").count():
        choose_radio(page, "Gran M")
    shot(page, "14_exportar")
    pause(page, 1.0)

    with page.expect_download(timeout=120_000) as dl:
        button(page, "Descargar PDF").click()
    dl.value.save_as(str(DOWNLOADS / "procedimiento.pdf"))
    print("   ⬇️  procedimiento.pdf")
    pause(page, 1.2)

    with page.expect_download(timeout=30_000) as dl:
        button(page, r"Guardar problema \(JSON\)").click()
    dl.value.save_as(str(DOWNLOADS / "problema.json"))
    print("   ⬇️  problema.json")
    pause(page, 1.0)


def escena_json(page) -> None:
    say("Ese JSON se puede volver a cargar desde el panel de carga, y pasa por el mismo validador que la entrada manual.")
    json_path = DOWNLOADS / "problema.json"
    if not json_path.exists():
        print("   (omitida: primero corre la escena 'export')")
        return
    tab(page, "Definir Modelo")
    open_load_expander(page)
    fmt_help = page.get_by_text("¿Qué formato acepta el archivo?").first
    if fmt_help.count():
        fmt_help.click()
        pause(page, 1.2)
    shot(page, "15a_formato_json")
    page.locator('input[type="file"]').first.set_input_files(str(json_path))
    settle(page, 1.8)
    shot(page, "15_json_cargado")
    pause(page, 1.0)


def escena_grande(page) -> None:
    say("Veamos qué tan grande puede ser el modelo: hasta veinte por veinte, resuelto en menos de dos segundos, con el formulario organizado en bloques de seis variables.")
    tab(page, "Definir Modelo")
    pick_example(page, re.compile(r"grande.*20", re.I))
    try_click(page, "Cargar ejemplo", 4_000, 2.0)
    scroll_to_text(page, "Coeficientes de cada variable en Z")
    shot(page, "16_formulario_20x20")
    pause(page, 1.2)

    if not try_click(page, r"Confirmar modelo", 6_000, 1.5):
        tab(page, "Resolver")

    say("Aquí el método gráfico se deshabilita porque hay más de dos variables, y la aplicación lo explica.")
    choose_radio(page, "Gráfico")
    shot(page, "16b_grafico_no_aplica")
    pause(page, 1.0)

    solve(page, "Gran M", "Paso a paso")
    exp = page.get_by_text(re.compile(r"Ver las \d+ ecuaciones")).first
    if exp.count():
        smooth_scroll_to_locator(exp, block="center")
        exp.click()
        pause(page, 1.0)
        shot(page, "17a_ecuaciones_20x20")
    scroll_to_text(page, "Iteraciones")
    shot(page, "17_tableau_20x20")
    pause(page, 1.2)

    say("Y en modo directa, con más de seis variables, la solución se presenta en una tabla clara y ordenada.")
    choose_radio(page, "Directa")
    scroll_to(page, ".st-key-result_card")
    shot(page, "18_directa_20x20")
    pause(page, 1.2)


def escena_reset(page) -> None:
    say("Por último, si queremos empezar de cero, reiniciar la sesión limpia el modelo, la solución y toda la configuración. Gracias por ver la demo.")
    page.get_by_role("button", name=re.compile("Reiniciar sesión")).first.click()
    pause(page, 1.0)
    shot(page, "21_reiniciar_popover")
    click_button(page, "Sí, reiniciar todo", 1.8)
    shot(page, "22_sesion_reiniciada")
    pause(page, 1.5)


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
        if not ARGS.no_cursor:
            ctx.add_init_script(CURSOR_JS)
        _st["t0"] = time.monotonic()
        page = ctx.new_page()
        _st["page"] = page
        page.set_default_timeout(30_000)
        page.goto(ARGS.url)
        settle(page, 2.0)
        dismiss_overlays(page)
        say("Hola. Este es el Solver de Programación Lineal. Resuelve con el método gráfico o con Gran M, usa aritmética exacta con fracciones, y todo ocurre en memoria.")
        shot(page, "00_inicio")
        pause(page, 1.2)

        failures = []
        for idx, key in enumerate(wanted):
            print(f"\n▶ Escena: {key}")
            t_start = 0.0 if idx == 0 else max(0.0, time.monotonic() - _st["t0"] - 0.3)
            try:
                SCENES[key](page)
                pause(page, 0.8)
                t_end = time.monotonic() - _st["t0"]
                SCENE_RANGES.append((key, t_start, t_end))
            except Exception as exc:  # noqa: BLE001
                print(f"   ❌ {key}: {exc}")
                failures.append(key)
                try:
                    page.screenshot(path=str(OUT / f"ERROR_{key}.png"))
                except Exception:
                    pass
                if ARGS.strict:
                    break

        pause(page, 1.5)
        video = page.video
        _st["dur"] = time.monotonic() - _st["t0"]
        ctx.close()
        write_timeline()
        if video and not ARGS.no_video:
            shutil.move(video.path(), OUT / "demo.webm")
            shutil.rmtree(OUT / "_video", ignore_errors=True)
            print(f"\n🎬 Video crudo: {OUT / 'demo.webm'} ({_st['dur']:.1f}s / {_st['dur'] / 60:.2f} min)")
            if shutil.which("ffmpeg"):
                master_mp4 = OUT / "demo.mp4"
                encode_video(OUT / "demo.webm", master_mp4, with_audio=False)
                if ARGS.split_scenes:
                    split_scenes(master_mp4)
                if ARGS.audio:
                    encode_video(OUT / "demo.webm", OUT / "demo_narrado.mp4", with_audio=True)
            else:
                print("⚠️  ffmpeg no está en el PATH: solo queda demo.webm")
        browser.close()

    print("\nListo." if not failures else f"\nTerminó con fallos en: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())