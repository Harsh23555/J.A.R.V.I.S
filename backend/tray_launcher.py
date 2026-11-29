"""
tray_launcher.py — Windows System Tray Launcher for JARVIS v3.0.
Provides quick access to open the HUD, start Ollama, check health, or exit.
"""
from __future__ import annotations

import subprocess
import webbrowser

try:
    import pystray  # type: ignore
    from PIL import Image, ImageDraw  # type: ignore
except ImportError:
    pystray = None


def _create_icon() -> "Image.Image":
    img = Image.new("RGBA", (64, 64), (4, 6, 17, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((6, 6, 58, 58), outline=(6, 182, 212, 255), width=4)
    draw.ellipse((18, 18, 46, 46), fill=(124, 58, 237, 255))
    return img


def main() -> None:
    if pystray is None:
        print("pystray/Pillow not installed. Open http://localhost:3000 in your browser.")
        webbrowser.open("http://localhost:3000")
        return

    def open_hud(_icon, _item) -> None:
        webbrowser.open("http://localhost:3000")

    def start_ollama(_icon, _item) -> None:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def quit_app(icon, _item) -> None:
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open JARVIS HUD", open_hud, default=True),
        pystray.MenuItem("Start Ollama Local AI", start_ollama),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Exit Tray", quit_app),
    )
    icon = pystray.Icon("JARVIS", _create_icon(), "JARVIS v3.0 Offline Assistant", menu)
    icon.run()


if __name__ == "__main__":
    main()
