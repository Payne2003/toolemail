"""Generate crisp brand assets: PNG logo and multi-size Windows .ico icon."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def generate_brand_icon() -> None:
    icons_dir = ROOT / "assets" / "icons"
    images_dir = ROOT / "assets" / "images"
    icons_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)

    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded dark-indigo SaaS badge background
    draw.rounded_rectangle([24, 24, size - 24, size - 24], radius=108, fill=(15, 23, 42, 255))
    draw.rounded_rectangle(
        [36, 36, size - 36, size - 36],
        radius=96,
        fill=(30, 41, 59, 255),
        outline=(99, 102, 241, 255),
        width=12,
    )

    # Stylized Indigo + Emerald envelope + radar ring motif
    draw.rounded_rectangle(
        [108, 152, 404, 360],
        radius=28,
        fill=(99, 102, 241, 255),
        outline=(224, 231, 255, 255),
        width=10,
    )
    # Envelope flap chevron
    draw.line([(122, 174), (256, 276), (390, 174)], fill=(255, 255, 255, 255), width=18, joint="curve")
    # Emerald verified dot badge
    draw.ellipse([338, 296, 434, 392], fill=(16, 185, 129, 255), outline=(15, 23, 42, 255), width=10)
    draw.line([(366, 344), (382, 362), (410, 326)], fill=(255, 255, 255, 255), width=12, joint="curve")

    png_path = icons_dir / "app_icon.png"
    logo_path = images_dir / "hanamedia_logo.png"
    ico_path = icons_dir / "hanamedia.ico"

    img.save(png_path, format="PNG")
    img.resize((256, 256), Image.Resampling.LANCZOS).save(logo_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated: {png_path}, {logo_path}, {ico_path}")


if __name__ == "__main__":
    generate_brand_icon()
