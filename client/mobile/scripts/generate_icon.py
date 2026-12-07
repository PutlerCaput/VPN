"""Builds the Cyberdefency launcher icons from the Telegram bot avatar.

Usage: python generate_icon.py [path-to-avatar]
"""

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(r"C:\vpn-mobile\app\android\app\src\main\res")
DEFAULT_AVATAR = Path(
    r"C:\Users\kuklu\OneDrive\Документы\deepseek-harness\default-workspace\VPN\branding\telegram\avatar-640.jpg"
)
SIZES = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}
BACKGROUND = "#04121F"


def square(image: Image.Image) -> Image.Image:
    """Centre-crops the artwork to a square."""
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    return image.crop((left, top, left + side, top + side))


def main() -> None:
    avatar_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_AVATAR
    source = square(Image.open(avatar_path).convert("RGB"))

    for folder, size in SIZES.items():
        target = ROOT / folder
        target.mkdir(parents=True, exist_ok=True)
        source.resize((size, size), Image.Resampling.LANCZOS).save(
            target / "ic_launcher.png", optimize=True
        )
        # Adaptive foreground: artwork inside the 66% safe zone, transparent pad.
        canvas = int(size * 1.5)
        inner = int(canvas * 0.66)
        foreground = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
        artwork = source.resize((inner, inner), Image.Resampling.LANCZOS).convert(
            "RGBA"
        )
        offset = (canvas - inner) // 2
        foreground.paste(artwork, (offset, offset), artwork)
        foreground.save(target / "ic_launcher_foreground.png", optimize=True)

    values = ROOT / "values"
    values.mkdir(parents=True, exist_ok=True)
    (values / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<resources>\n"
        f'    <color name="ic_launcher_background">{BACKGROUND}</color>\n'
        "</resources>\n",
        encoding="utf-8",
    )
    anydpi = ROOT / "mipmap-anydpi-v26"
    anydpi.mkdir(parents=True, exist_ok=True)
    (anydpi / "ic_launcher.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@color/ic_launcher_background" />\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
        "</adaptive-icon>\n",
        encoding="utf-8",
    )
    print(f"icons generated from {avatar_path.name}")


if __name__ == "__main__":
    main()
