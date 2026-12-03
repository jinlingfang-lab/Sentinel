"""Draft four logo concepts for sentinel, at icon size and 32px thumbnail."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "docs"
BRAND = "#2F6FEB"
INK = "#1D1D1F"


def font(size: int, bold: bool = False):
    try:
        return ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc", size)
    except OSError:
        return ImageFont.load_default()


def rounded(size: int, colour: str, radius: int) -> Image.Image:
    image = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=radius * 4, fill=colour)
    return image.resize((size, size), Image.LANCZOS)


def concept_1(size: int = 160) -> Image.Image:
    """Radar ring with a gap and a centre dot: always watching."""
    image = rounded(size, BRAND, 36)
    draw = ImageDraw.Draw(image)
    s = size / 160
    draw.arc((34 * s, 34 * s, 126 * s, 126 * s), start=55, end=305, fill="white", width=int(14 * s))
    draw.ellipse((70 * s, 70 * s, 90 * s, 90 * s), fill="white")
    return image


def concept_2(size: int = 160) -> Image.Image:
    """Shield outline with a diagonal traffic arrow."""
    image = rounded(size, "#17324F", 36)
    draw = ImageDraw.Draw(image)
    s = size / 160
    draw.polygon([(80 * s, 24 * s), (130 * s, 44 * s), (124 * s, 104 * s),
                  (80 * s, 136 * s), (36 * s, 104 * s), (30 * s, 44 * s)],
                 outline="white", width=int(9 * s))
    draw.line((52 * s, 96 * s, 100 * s, 56 * s), fill="white", width=int(10 * s))
    draw.polygon([(104 * s, 50 * s), (86 * s, 54 * s), (100 * s, 70 * s)], fill="white")
    return image


def concept_3(size: int = 160) -> Image.Image:
    """Two flow arcs through a ring: in and out."""
    image = rounded(size, BRAND, 36)
    draw = ImageDraw.Draw(image)
    s = size / 160
    draw.ellipse((40 * s, 40 * s, 120 * s, 120 * s), outline="white", width=int(10 * s))
    draw.arc((28 * s, 56 * s, 132 * s, 104 * s), start=200, end=340, fill="white", width=int(9 * s))
    draw.arc((28 * s, 56 * s, 132 * s, 104 * s), start=20, end=160, fill="#BBD0FF", width=int(9 * s))
    return image


def concept_4(size: int = 160) -> Image.Image:
    """Letter S built from two arcs, survives small sizes."""
    image = rounded(size, BRAND, 36)
    draw = ImageDraw.Draw(image)
    s = size / 160
    draw.arc((44 * s, 28 * s, 116 * s, 84 * s), start=20, end=300, fill="white", width=int(16 * s))
    draw.arc((44 * s, 76 * s, 116 * s, 132 * s), start=200, end=120, fill="white", width=int(16 * s))
    return image


def sheet() -> Image.Image:
    concepts = [concept_1, concept_2, concept_3, concept_4]
    W, H = 880, 400
    image = Image.new("RGB", (W, H), "#F5F5F7")
    draw = ImageDraw.Draw(image)
    draw.text((40, 26), "sentinel · icon drafts", font=font(18, True), fill=INK)
    draw.text((40, 52), "large 160px for detail, 32px for taskbar legibility", font=font(11), fill="#86868B")

    for index, maker in enumerate(concepts):
        x = 40 + index * 210
        big = maker(160)
        image.paste(big, (x, 96), big)
        small = maker(32)
        image.paste(small, (x + 12, 288), small)
        tiny = maker(16)
        image.paste(tiny, (x + 60, 296), tiny)
        draw.text((x, 330), f"0{index + 1}", font=font(13, True), fill=INK)
    draw.text((40, 360), "01 雷达环 · 02 盾与流向 · 03 双流环 · 04 S 字弧",
              font=font(11), fill="#86868B")
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sheet().save(OUT / "logo-sheet.png")
    for index, maker in enumerate((concept_1, concept_2, concept_3, concept_4), start=1):
        maker(256).save(OUT / f"logo-0{index}.png")
    print(OUT / "logo-sheet.png")


if __name__ == "__main__":
    main()
