#!/usr/bin/env python3
"""Render the real Havoc UI offscreen into README screenshots and brand assets.

Outputs:
    assets/screenshots/soundboard.png
    assets/screenshots/soundboard-live.png
    assets/screenshots/microfoon-in-gebruik.png
    assets/screenshots/editor.png
    assets/screenshots/dashboard.png
    assets/screenshots/packs.png
    assets/screenshots/settings.png
    assets/banner.png
    assets/social-preview.png
    assets/demo.gif

The screenshots are grabbed from the actual PySide6 widgets with Qt's offscreen
platform plugin, using the generated original sound packs and simulated demo
data (no audio hardware or network needed).  Needs PySide6, numpy and Pillow.
On Linux the offscreen plugin still needs the usual Qt system libraries
(libglib, libEGL, libxkbcommon, fonts).  Run from the repository root:

    python scripts/make_showcase.py
"""

from __future__ import annotations

import ctypes.util
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Optional: point sounddevice at a custom PortAudio library (Linux dev boxes).
_orig_find_library = ctypes.util.find_library

def _find_library(name: str):
    lib = os.environ.get("HAVOC_PORTAUDIO_LIB")
    if name == "portaudio" and lib:
        return lib
    return _orig_find_library(name)

ctypes.util.find_library = _find_library

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

from scripts.generate_default_sounds import generate_all  # noqa: E402
from scripts.make_icon import render as render_icon  # noqa: E402

ASSETS = ROOT / "assets"
SHOTS = ASSETS / "screenshots"

PACK_IDS = ["arcade-classics", "boss-battle", "cartoon-chaos", "internet-brainrot"]
FONT_CANDIDATES = {
    "bold": [
        "C:/Windows/Fonts/bahnschrift.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        os.environ.get("HAVOC_FONT_BOLD", ""),
        "/usr/share/fonts/truetype/nunito/Nunito.ttf",
        "/tmp/sysroot/usr/share/fonts/truetype/nunito/Nunito.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
    "regular": [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        os.environ.get("HAVOC_FONT_REGULAR", ""),
        "/usr/share/fonts/truetype/nunito/Nunito.ttf",
        "/tmp/sysroot/usr/share/fonts/truetype/nunito/Nunito.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ],
}


def _find_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for cand in FONT_CANDIDATES[kind]:
        if cand and Path(cand).is_file():
            try:
                return ImageFont.truetype(cand, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10
    except TypeError:
        return ImageFont.load_default()


# ------------------------------------------------------------------ Qt capture
class DemoHotkeyBackend:
    """Pretend every hotkey registers, like on a real Windows desktop."""

    def start(self, bindings, on_result) -> None:
        for bid in bindings:
            on_result(bid, True, 0)

    def stop(self) -> None:
        pass


def _settle(app, seconds: float = 0.15) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def _save_grab(widget, path: Path, rect=None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pixmap = widget.grab(rect) if rect is not None else widget.grab()
    pixmap.save(str(path), "PNG")
    print(f"wrote {path.relative_to(ROOT)} ({pixmap.width()}x{pixmap.height()})")


def capture_screenshots() -> None:
    from PySide6.QtWidgets import QApplication

    from havoc.config import Settings
    from havoc.context import HavocContext
    from havoc.gui import main_window as mw
    from havoc.gui.main_window import MainWindow
    from havoc.gui.theme import apply_theme

    packs_src = ROOT / "data" / "packs"
    if not (packs_src / "arcade-classics" / "pack.json").is_file():
        print("Generating default sound packs ...")
        generate_all(packs_src)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Havoc")
    apply_theme(app)

    with tempfile.TemporaryDirectory(prefix="havoc_showcase_") as tmp:
        data_dir = Path(tmp) / "data"
        shutil.copytree(packs_src, data_dir / "packs")
        settings = Settings(
            active_pack="arcade-classics",
            vosk_enabled=False,
            monitor_enabled=True,
            monitor_volume=0.8,
            start_minimized=False,
        )
        ctx = HavocContext(data_dir, settings, hotkey_backend=DemoHotkeyBackend())
        win = MainWindow(ctx)
        win.resize(1364, 843)
        win.show()
        _settle(app, 0.3)

        # ---------------------------------------------- main screen (mic idle)
        _save_grab(win, SHOTS / "soundboard.png")

        io = ctx.start_virtual_audio(monitor_enabled=True, monitor_volume=0.85)
        ctx.vosk_state = "listening"

        def feed_tone(blocks: int = 8, amp: float = 0.24) -> None:
            base = 0
            for i in range(blocks):
                t = (np.arange(240) + (base + i) * 240) / 48000.0
                io.feed((amp * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32))

        # ------------------------------------- mic live with waveform + tile
        ctx.switch_pack("internet-brainrot")
        win.go_to(mw.PAGE_SOUNDBOARD)
        feed_tone(10, amp=0.3)
        win._tick()
        _settle(app, 0.1)
        feed_tone(4, amp=0.32)
        ctx.trigger_sound(ctx.active_pack.sounds[0].id, "click")
        win._tick()
        feed_tone(4, amp=0.3)
        win._tick()
        _settle(app, 0.12)
        feed_tone(3, amp=0.28)
        win._tick()
        _settle(app, 0.08)
        _save_grab(win, SHOTS / "soundboard-live.png")
        hero = win.soundboard_page.mic_hero
        top_left = hero.mapTo(win, hero.rect().topLeft())
        margin = 26
        crop = hero.rect().translated(top_left).adjusted(-margin, -margin, margin, margin)
        crop = crop.intersected(win.rect())
        _save_grab(win, SHOTS / "microfoon-in-gebruik.png", crop)
        ctx.switch_pack("arcade-classics")
        win.go_to(mw.PAGE_SOUNDBOARD)
        _settle(app, 0.1)

        # Demo GIF frames: one per pack, with a playing card highlighted.
        frames: list[Image.Image] = []
        for pid in PACK_IDS:
            ctx.switch_pack(pid)
            win.go_to(mw.PAGE_SOUNDBOARD)
            pack = ctx.active_pack
            if pack and pack.sounds:
                ctx.trigger_sound(pack.sounds[0].id, "click")
            win._tick()
            feed_tone(2)
            win._tick()
            _settle(app, 0.25)
            path = SHOTS / f"_gif_{pid}.png"
            _save_grab(win, path)
            frames.append(Image.open(path).convert("RGB").copy())
            path.unlink()
        _make_gif(frames, ASSETS / "demo.gif")

        ctx.switch_pack("arcade-classics")

        # -------------------------------------------------------------- editor
        win.go_to(mw.PAGE_SOUNDS)
        win.sounds_page.select_sound("air-horn")
        _settle(app, 0.2)
        _save_grab(win, SHOTS / "editor.png")

        # ----------------------------------------------------------- dashboard
        win.go_to(mw.PAGE_DASHBOARD)
        ctx.transcript.add_final("someone said air horn")
        ctx.transcript.add_final("game over")
        ctx.transcript.set_partial("that was")
        ctx.history.clear()
        ctx.history.add("deep-boom", "Deep Boom", "hotkey", matched_text="Ctrl+Alt+1", gain_db=1.8)
        ctx.history.add("coin-pickup", "Coin Pickup", "click", gain_db=0.9)
        ctx.history.add("air-horn", "Air Horn", "keyword", matched_text="air horn", gain_db=2.6)
        ctx.history.add("game-over", "Game Over", "keyword", matched_text="game over", gain_db=1.4)
        ctx.set_panic(False)
        feed_tone(8, amp=0.3)
        win._tick()
        _settle(app, 0.25)
        _save_grab(win, SHOTS / "dashboard.png")

        # --------------------------------------------------------------- packs
        win.go_to(mw.PAGE_PACKS)
        win.packs_page.refresh()
        _settle(app, 0.2)
        _save_grab(win, SHOTS / "packs.png")

        # ------------------------------------------------------------ settings
        win.go_to(mw.PAGE_SETTINGS)
        win.settings_page.save_label.setText("✓ Settings saved · Havoc stores everything locally.")
        _settle(app, 0.2)
        _save_grab(win, SHOTS / "settings.png")

        win._timer.stop()
        win._force_quit = True
        win.close()
        ctx.shutdown()
        _settle(app, 0.1)


# ------------------------------------------------------------------ PIL assets
def _gradient_background(w: int, h: int) -> Image.Image:
    y = np.linspace(0.0, 1.0, h)[:, None]
    x = np.linspace(0.0, 1.0, w)[None, :]
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[..., 0] = 7 + 14 * y + 4 * x
    base[..., 1] = 11 + 16 * y + 8 * x
    base[..., 2] = 18 + 28 * y + 16 * x
    # Cyan glow, top-left; hot pink glow, bottom-right.
    d1 = np.sqrt((x - 0.12) ** 2 + (y - 0.05) ** 2)
    d2 = np.sqrt((x - 0.95) ** 2 + (y - 1.05) ** 2)
    glow1 = np.exp(-(d1 / 0.42) ** 2)
    glow2 = np.exp(-(d2 / 0.45) ** 2)
    base[..., 0] += 6 * glow1 + 70 * glow2
    base[..., 1] += 58 * glow1 + 14 * glow2
    base[..., 2] += 70 * glow1 + 52 * glow2
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")
    # Subtle dot grid.
    draw = ImageDraw.Draw(img, "RGBA")
    for gx in range(24, w, 32):
        for gy in range(24, h, 32):
            draw.ellipse([gx - 1, gy - 1, gx + 1, gy + 1], fill=(140, 190, 235, 22))
    return img


def _rounded_paste(canvas: Image.Image, img: Image.Image, xy: tuple[int, int], radius: int = 18,
                   border=(34, 211, 238, 140), shadow: bool = True) -> None:
    img = img.convert("RGBA")
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    if shadow:
        sh = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([40, 46, w + 39, h + 45], radius=radius, fill=(0, 0, 0, 190))
        sh = sh.filter(ImageFilter.GaussianBlur(22))
        canvas.paste(sh, (xy[0] - 40, xy[1] - 36), sh)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.paste(img, (0, 0), mask)
    ImageDraw.Draw(layer).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=border, width=2)
    canvas.paste(layer, xy, layer)


def _draw_spaced(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font, fill, spacing: int = 0) -> int:
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += int(draw.textlength(ch, font=font)) + spacing
    return x


def _fit(img: Image.Image, width: int) -> Image.Image:
    scale = width / img.width
    return img.resize((width, int(img.height * scale)), Image.LANCZOS)


def _make_gif(frames: list[Image.Image], path: Path) -> None:
    if not frames:
        return
    width = 960
    resized = [_fit(f, width).convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
    path.parent.mkdir(parents=True, exist_ok=True)
    resized[0].save(path, save_all=True, append_images=resized[1:], duration=1500, loop=0, optimize=True)
    print(f"wrote {path.relative_to(ROOT)} ({len(resized)} frames)")


def _make_banner_and_social() -> None:
    shot_path = SHOTS / "soundboard.png"
    shot = Image.open(shot_path).convert("RGB") if shot_path.is_file() else None
    icon = render_icon(256)

    # ------------------------------------------------------------- banner
    W, H = 1280, 420
    banner = _gradient_background(W, H)
    draw = ImageDraw.Draw(banner, "RGBA")
    icon_small = icon.resize((132, 132), Image.LANCZOS)
    banner.paste(icon_small, (54, 54), icon_small)
    title_font = _find_font("bold", 94)
    sub_font = _find_font("bold", 25)
    chip_font = _find_font("bold", 18)
    _draw_spaced(draw, (210, 50), "HAVOC", title_font, (242, 247, 255), spacing=10)
    draw.text((214, 168), "Live meme soundboard for your microphone", font=sub_font, fill=(34, 211, 238))
    draw.text((214, 206), "Talk, say a trigger or press a hotkey -",
              font=_find_font("regular", 18), fill=(165, 185, 214))
    draw.text((214, 230), "Havoc mixes the sound into CABLE Input.",
              font=_find_font("regular", 18), fill=(165, 185, 214))
    chips = ["Free edition", "32 original sounds", "Offline speech triggers"]
    x, y = 214, 272
    for chip in chips:
        tw = int(draw.textlength(chip, font=chip_font)) + 26
        draw.rounded_rectangle([x, y, x + tw, y + 38], radius=19, fill=(18, 28, 44, 235), outline=(44, 65, 98, 255), width=1)
        draw.text((x + 13, y + 9), chip, font=chip_font, fill=(232, 240, 251))
        x += tw + 10
    draw.text((214, 354), "Windows 10/11  ·  Python + PySide6 + Vosk  ·  github.com/Sylq1/havoc",
              font=_find_font("regular", 15), fill=(139, 157, 187))
    if shot is not None:
        preview = _fit(shot, 486)
        preview = preview.crop((0, 0, preview.width, min(preview.height, 310)))
        _rounded_paste(banner, preview, (W - preview.width - 36, 34), radius=16)
    ASSETS.mkdir(parents=True, exist_ok=True)
    banner.save(ASSETS / "banner.png")
    print(f"wrote {(ASSETS / 'banner.png').relative_to(ROOT)} ({W}x{H})")

    # ------------------------------------------------------- social preview
    W, H = 1280, 640
    social = _gradient_background(W, H)
    draw = ImageDraw.Draw(social, "RGBA")
    big_icon = icon.resize((150, 150), Image.LANCZOS)
    social.paste(big_icon, (76, 58), big_icon)
    _draw_spaced(draw, (248, 60), "HAVOC", _find_font("bold", 92), (242, 247, 255), spacing=8)
    draw.text((254, 172), "Live meme soundboard for your microphone - free edition", font=_find_font("bold", 28), fill=(34, 211, 238))
    draw.text((78, 246), "Say a trigger word or press a hotkey. Havoc adds the sound to your voice on a virtual",
              font=_find_font("regular", 23), fill=(190, 206, 230))
    draw.text((78, 278), "microphone (VB-Cable). 32 original sounds in 4 packs, offline speech, no cloud.",
              font=_find_font("regular", 23), fill=(190, 206, 230))
    if shot is not None:
        preview = _fit(shot, 760)
        preview = preview.crop((0, 0, preview.width, min(preview.height, 290)))
        _rounded_paste(social, preview, (260, 336), radius=14)
    social.save(ASSETS / "social-preview.png")
    print(f"wrote {(ASSETS / 'social-preview.png').relative_to(ROOT)} ({W}x{H})")


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    # App icon files (also used by the Windows build).
    from scripts.make_icon import main as make_icon

    make_icon()
    capture_screenshots()
    _make_banner_and_social()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
