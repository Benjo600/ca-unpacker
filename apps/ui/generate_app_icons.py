"""Regenerate app-icon.png and app-icon.ico from app-mark.svg using Pillow."""
from pathlib import Path
from xml.etree import ElementTree
from PIL import Image, ImageDraw

UI = Path(__file__).resolve().parent
MARK = UI / "app-mark.svg"
OVERSAMPLE = 16
PNG_SIZE = 256
SIZES = (16, 24, 32, 40, 48, 64, 128, 256)


def build():
    source = ElementTree.parse(MARK).getroot()
    assert source.attrib["viewBox"] == "0 0 32 32"
    assert all(rect.tag.endswith("}rect") for rect in source)
    image = Image.new("RGBA", (32 * OVERSAMPLE, 32 * OVERSAMPLE))
    draw = ImageDraw.Draw(image)
    for rect in source:
        x, y, w, h = [round(float(rect.get(k, "0")) * OVERSAMPLE)
                      for k in ("x", "y", "width", "height")]
        radius = round(float(rect.get("rx", "0")) * OVERSAMPLE)
        draw.rounded_rectangle((x, y, x + w - 1, y + h - 1),
                               radius=radius, fill=rect.attrib["fill"])
    png = image.resize((PNG_SIZE, PNG_SIZE), Image.Resampling.LANCZOS)
    png.save(UI / "app-icon.png", optimize=True)
    png.save(UI / "app-icon.ico", sizes=[(side, side) for side in SIZES])


if __name__ == "__main__":
    build()
