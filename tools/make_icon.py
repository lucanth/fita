r"""Draw the Fita icon (a plain cassette tape, no background tile) and write Fita.ico, app/logo.png, app/web/logo.png
and a preview sheet. Usage: runtime\python.exe -I -X utf8 tools\make_icon.py [preview.png]"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "lib"))
from PIL import Image, ImageDraw

INK, MINT, MINT_LIGHT, MINT_DARK, WINDOW = "#0A1D1A", "#76E5BA", "#B9F7DF", "#4FC79A", "#103A32"
S = 4096  # supersampled canvas; coordinates below are on a 1024 grid


def draw(size_px=1024):
    k = S / 1024
    image = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    box = lambda x0, y0, x1, y1: [x0 * k, y0 * k, x1 * k, y1 * k]
    # body: ink outline + mint fill
    d.rounded_rectangle(box(28, 170, 996, 854), radius=118 * k, fill=INK)
    d.rounded_rectangle(box(64, 206, 960, 818), radius=84 * k, fill=MINT)
    # window
    d.rounded_rectangle(box(150, 280, 874, 600), radius=120 * k, fill=INK)
    d.rounded_rectangle(box(176, 306, 848, 574), radius=96 * k, fill=WINDOW)
    # tape strip between the reels
    d.rectangle(box(330, 410, 694, 470), fill=MINT_DARK)
    # reels
    for cx in (340, 684):
        d.ellipse(box(cx - 138, 440 - 138, cx + 138, 440 + 138), fill=INK)
        d.ellipse(box(cx - 112, 440 - 112, cx + 112, 440 + 112), fill=MINT_LIGHT)
        d.ellipse(box(cx - 60, 440 - 60, cx + 60, 440 + 60), fill=INK)
        d.ellipse(box(cx - 38, 440 - 38, cx + 38, 440 + 38), fill=WINDOW)
    # bottom plate
    plate = [(250, 818), (318, 650), (706, 650), (774, 818)]
    d.polygon([(x * k, y * k) for x, y in [(236, 826), (306, 636), (718, 636), (788, 826)]], fill=INK)
    d.polygon([(x * k, y * k) for x, y in plate], fill=MINT_DARK)
    for x in (372, 472, 572):
        d.rounded_rectangle(box(x, 706, x + 80, 760), radius=27 * k, fill=INK)
    # screws
    for x, y in ((120, 262), (904, 262), (120, 762), (904, 762)):
        d.ellipse(box(x - 30, y - 30, x + 30, y + 30), fill=INK)
        d.ellipse(box(x - 14, y - 14, x + 14, y + 14), fill=MINT_DARK)
    return image.resize((size_px, size_px), Image.Resampling.LANCZOS)


big = draw(1024)
sizes = [16, 24, 32, 48, 64, 128, 256]
big.save(ROOT / "Fita.ico", sizes=[(s, s) for s in sizes])
big.save(ROOT / "app" / "logo_1024.png")
small = big.resize((64, 64), Image.Resampling.LANCZOS)
small.save(ROOT / "app" / "logo.png")
small.save(ROOT / "app" / "web" / "logo.png")
if len(sys.argv) > 1:
    sheet = Image.new("RGB", (640, 300), "#f2f2f2")
    dark = Image.new("RGB", (640, 150), "#10181b")
    sheet.paste(dark, (0, 150))
    x = 20
    for s in (16, 32, 48, 256):
        icon = big.resize((s, s), Image.Resampling.LANCZOS)
        for y0 in (0, 150):
            sheet.paste(icon, (x, y0 + (150 - s) // 2), icon)
        x += s + 30 if s < 256 else 0
    sheet.save(sys.argv[1])
print("ok")
