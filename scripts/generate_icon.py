"""Generate crisp multi-resolution app icons (ICO + PNG) for PDF Merger Pro."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def draw_app_icon(size: int = 512) -> Image.Image:
    """Render a sleek cobalt rounded-square icon with stacked PDF pages."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Soft vertical gradient rounded tile
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    pad = int(s * 0.06)
    radius = int(s * 0.22)
    md.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill=255)

    grad = Image.new("RGBA", (s, s))
    gd = ImageDraw.Draw(grad)
    top = (37, 99, 235)
    bottom = (15, 76, 189)
    for y in range(s):
        t = y / max(s - 1, 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        gd.line([(0, y), (s, y)], fill=(r, g, b, 255))

    img.paste(grad, (0, 0), mask)

    # Back document sheet (translucent light blue)
    d.rounded_rectangle(
        [s * 0.20, s * 0.17, s * 0.65, s * 0.72],
        radius=s * 0.055,
        fill=(147, 197, 253, 225),
    )

    # Subtle shadow behind front sheet
    d.rounded_rectangle(
        [s * 0.34, s * 0.30, s * 0.79, s * 0.84],
        radius=s * 0.055,
        fill=(15, 23, 42, 70),
    )

    # Front document sheet (crisp white)
    d.rounded_rectangle(
        [s * 0.32, s * 0.27, s * 0.77, s * 0.81],
        radius=s * 0.055,
        fill=(255, 255, 255, 255),
    )

    # Document text lines
    lw = max(2, int(s * 0.036))
    for y_frac, x_end in ((0.44, 0.67), (0.55, 0.67), (0.66, 0.57)):
        y = s * y_frac
        d.line([(s * 0.42, y), (s * x_end, y)], fill=(29, 78, 216, 255), width=lw)

    # Coral-red "+" merge badge in bottom-right corner
    bx, by, br = s * 0.74, s * 0.74, s * 0.145
    d.ellipse([bx - br, by - br, bx + br, by + br], fill=(239, 68, 68, 255), outline=(255, 255, 255, 255), width=max(2, int(s * 0.024)))
    pw = max(2, int(s * 0.036))
    pl = s * 0.068
    d.line([(bx - pl, by), (bx + pl, by)], fill=(255, 255, 255, 255), width=pw)
    d.line([(bx, by - pl), (bx, by + pl)], fill=(255, 255, 255, 255), width=pw)

    return img


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    master = draw_app_icon(512)
    png_path = assets / "app_icon.png"
    master.resize((256, 256), Image.Resampling.LANCZOS).save(png_path, format="PNG")

    ico_path = assets / "app_icon.ico"
    master.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated {png_path} and {ico_path}")


if __name__ == "__main__":
    main()
