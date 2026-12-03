"""
Graba un recorrido corto (~20 s) del camino feliz de la app y genera un GIF ligero
(< 4 MB) listo para incrustar en el README de GitHub.

Uso:
    1) En otra terminal:   streamlit run src/presentation/app.py
    2) Aquí:               python tools/demo_gif_readme.py
"""
import argparse
import math
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import Locator
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8501")
ap.add_argument("--out", default="demo_out/demo_readme.gif")
ap.add_argument("--headless", action="store_true")
ARGS = ap.parse_args()

OUT_GIF = Path(ARGS.out)
OUT_GIF.parent.mkdir(parents=True, exist_ok=True)
TMP_DIR = OUT_GIF.parent / "_tmp_gif"


# ---------------------------------------------------------------- cursor y scroll suave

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

_mouse = {"x": 640.0, "y": 360.0}


def smooth_scroll_to_locator(loc, block: str = "center", duration_ms: int = 550) -> None:
    loc.wait_for(state="attached", timeout=15_000)
    did_scroll = loc.evaluate(
        """(el, opts) => {
            let scroller = el.parentElement;
            while (scroller && scroller !== document.body) {
                const st = getComputedStyle(scroller);
                if ((st.overflowY === 'auto' || st.overflowY === 'scroll') && scroller.scrollHeight > scroller.clientHeight + 5) break;
                scroller = scroller.parentElement;
            }
            if (!scroller || scroller === document.body) scroller = document.scrollingElement || document.documentElement;
            const sRect = scroller === document.documentElement ? { top: 0, height: window.innerHeight } : scroller.getBoundingClientRect();
            const eRect = el.getBoundingClientRect();
            if (eRect.top >= sRect.top + 70 && eRect.bottom <= sRect.top + sRect.height - 70) return false;

            let offset = eRect.top - sRect.top - (opts.block === 'center' ? (sRect.height / 2 - eRect.height / 2) : 60);
            const startY = scroller.scrollTop;
            const targetY = Math.max(0, Math.min(scroller.scrollHeight - scroller.clientHeight, startY + offset));
            const delta = targetY - startY;
            if (Math.abs(delta) < 4) return false;

            const t0 = performance.now();
            return new Promise(resolve => {
                function step(now) {
                    const p = Math.min(1, (now - t0) / opts.duration);
                    const ease = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
                    scroller.scrollTop = startY + delta * ease;
                    if (p < 1) requestAnimationFrame(step); else resolve(true);
                }
                requestAnimationFrame(step);
            });
        }""",
        {"block": block, "duration": duration_ms},
    )
    if did_scroll:
        loc.page.wait_for_timeout(120)


def glide_to(page, tx: float, ty: float) -> None:
    sx, sy = _mouse["x"], _mouse["y"]
    dist = math.hypot(tx - sx, ty - sy)
    if dist < 2:
        return
    spread = min(110.0, dist * 0.25)
    side = random.choice([-1, 1])
    nx, ny = -(ty - sy) / dist, (tx - sx) / dist
    cx1 = sx + (tx - sx) * 0.30 + nx * spread * side * 0.7
    cy1 = sy + (ty - sy) * 0.30 + ny * spread * side * 0.7
    cx2 = sx + (tx - sx) * 0.75 + nx * spread * side * 0.3
    cy2 = sy + (ty - sy) * 0.75 + ny * spread * side * 0.3

    steps = max(14, min(30, int(dist / 20)))
    step_delay = min(480, max(180, dist * 0.65)) / steps
    for i in range(1, steps + 1):
        u = i / steps
        t = u * u * (3.0 - 2.0 * u)
        mt = 1.0 - t
        bx = (mt**3) * sx + 3 * (mt**2) * t * cx1 + 3 * mt * (t**2) * cx2 + (t**3) * tx
        by = (mt**3) * sy + 3 * (mt**2) * t * cy1 + 3 * mt * (t**2) * cy2 + (t**3) * ty
        page.mouse.move(bx, by)
        page.wait_for_timeout(int(step_delay))
    page.wait_for_timeout(60)
    _mouse.update(x=tx, y=ty)


_orig_click = Locator.click


def _glide_click(self, *args, **kwargs):
    try:
        smooth_scroll_to_locator(self, block="center", duration_ms=450)
        box = self.bounding_box(timeout=4_000)
        if box:
            glide_to(self.page, box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    except Exception:  # noqa: BLE001
        pass
    return _orig_click(self, *args, **kwargs)


Locator.click = _glide_click


def settle(page, extra_ms: int = 500) -> None:
    page.wait_for_timeout(300)
    try:
        page.locator('[data-testid="stStatusWidget"]').wait_for(state="hidden", timeout=30_000)
    except PWTimeout:
        pass
    page.wait_for_timeout(extra_ms)


# ---------------------------------------------------------------- recorrido camino feliz

def run_happy_path(page) -> None:
    # 1. Abrir expander de ejemplos y cargar "Mezcla de productos"
    main = page.locator('[data-testid="stMain"], section.main').first
    if not main.locator('[data-testid="stSelectbox"]').first.is_visible():
        main.locator('[data-testid="stExpander"]').first.locator("summary").first.click()
        page.wait_for_timeout(350)

    main.locator('[data-testid="stSelectbox"]').first.click()
    page.wait_for_timeout(300)
    page.get_by_role("option", name=re.compile("Mezcla de productos")).first.click()
    settle(page, 600)

    # 2. Confirmar e ir directo a Resolver
    page.get_by_role("button", name=re.compile(r"Confirmar modelo")).first.click()
    settle(page, 700)

    # 3. Resolver con método Gráfico y animar la recta de isoutilidad
    page.get_by_role("button", name=re.compile(r"^Resolver$")).first.click()
    settle(page, 900)

    chart = page.locator('[data-testid="stPlotlyChart"]').first
    smooth_scroll_to_locator(chart, block="center", duration_ms=600)
    page.wait_for_timeout(400)

    anim_btn = chart.locator("g.updatemenu-button").filter(has_text="Animar").first
    if anim_btn.count():
        box = anim_btn.bounding_box(timeout=3_000)
        if box:
            glide_to(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        anim_btn.dispatch_event("click")
        page.wait_for_timeout(2400)

        opt_btn = chart.locator("g.updatemenu-button").filter(has_text="Óptimo").first
        if opt_btn.count():
            box = opt_btn.bounding_box(timeout=3_000)
            if box:
                glide_to(page, box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            opt_btn.dispatch_event("click")
            page.wait_for_timeout(600)

    # 4. Saltar a Sensibilidad desde el botón rápido de la barra lateral
    page.get_by_role("button", name=re.compile("Ver sensibilidad")).first.click()
    settle(page, 900)
    smooth_scroll_to_locator(page.get_by_text(re.compile("Síntesis de efectos")).first, block="center", duration_ms=700)
    page.wait_for_timeout(900)

    # 5. Mostrar pestaña Exportar (PDF y JSON)
    page.get_by_role("tab", name=re.compile("Exportar")).first.click()
    settle(page, 1100)


# ---------------------------------------------------------------- main

def main() -> int:
    if not shutil.which("ffmpeg"):
        print("❌ Necesitas tener ffmpeg en el PATH para convertir el video a GIF.")
        return 1

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=ARGS.headless)
        ctx_args = dict(viewport={"width": 1280, "height": 720})

        # Pasada previa sin video para descartar modales iniciales
        state_file = TMP_DIR / "state.json"
        warm = browser.new_context(**ctx_args)
        wp = warm.new_page()
        wp.goto(ARGS.url)
        settle(wp, 1200)
        if wp.locator('[role="dialog"], [data-testid="stModal"]').count():
            wp.keyboard.press("Escape")
            wp.wait_for_timeout(400)
        warm.storage_state(path=str(state_file))
        warm.close()

        # Pasada grabada
        ctx = browser.new_context(
            **ctx_args,
            storage_state=str(state_file),
            record_video_dir=str(TMP_DIR),
            record_video_size={"width": 1280, "height": 720},
        )
        ctx.add_init_script(CURSOR_JS)
        page = ctx.new_page()
        page.goto(ARGS.url)
        settle(page, 900)
        if page.locator('[role="dialog"], [data-testid="stModal"]').count():
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)

        print("▶ Grabando recorrido rápido (camino feliz)...")
        run_happy_path(page)

        video = page.video
        ctx.close()
        browser.close()

        webm_path = Path(video.path())
        print("🎞  Convirtiendo a GIF optimizado para GitHub...")
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(webm_path),
                "-vf", "fps=12,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3",
                str(OUT_GIF),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    shutil.rmtree(TMP_DIR, ignore_errors=True)
    size_mb = OUT_GIF.stat().st_size / (1024 * 1024)
    print(f"✅ Listo: {OUT_GIF} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())