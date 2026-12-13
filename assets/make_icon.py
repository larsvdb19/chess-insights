"""Regenerate the app icon: python assets/make_icon.py assets  (needs Pillow)."""
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = sys.argv[1]
S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
# vertical gradient tile
grad = Image.new("RGBA", (S, S))
top, bot = (51, 140, 237), (22, 70, 160)
gd = ImageDraw.Draw(grad)
for y in range(S):
    t = y / S
    col = tuple(int(a + (b - a) * t) for a, b in zip(top, bot, strict=True))
    gd.line([(0, y), (S, y)], fill=col + (255,))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=210, fill=255)
img.paste(grad, (0, 0), mask)
d = ImageDraw.Draw(img)
# subtle checker pattern bottom-left
sq = 92
ov = Image.new("RGBA", (S, S), (0, 0, 0, 0))
od = ImageDraw.Draw(ov)
for i in range(4):
    for j in range(4):
        if (i + j) % 2 == 0:
            x0, y0 = 120 + i * sq, S - 120 - (j + 1) * sq
            od.rectangle([x0, y0, x0 + sq, y0 + sq], fill=(255, 255, 255, 34))
img.alpha_composite(ov)
# rising trend line (orange accent)
pts = [(150, 760), (330, 640), (470, 690), (650, 470), (860, 290)]
shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(shadow).line(pts, fill=(0, 0, 0, 90), width=46, joint="curve")
img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(10)))
d.line(pts, fill=(244, 114, 48, 255), width=40, joint="curve")
for p in pts[:-1]:
    d.ellipse([p[0] - 30, p[1] - 30, p[0] + 30, p[1] + 30], fill=(244, 114, 48, 255))
# arrow head
x, y = pts[-1]
d.polygon([(x + 40, y - 40), (x - 60, y - 20), (x + 20, y + 60)], fill=(244, 114, 48, 255))
# knight glyph
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 620)
glyph = "♞"
bbox = d.textbbox((0, 0), glyph, font=font)
gx = S * 0.56 - (bbox[0] + bbox[2]) / 2
gy = S * 0.50 - (bbox[1] + bbox[3]) / 2
sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(sh).text((gx + 14, gy + 18), glyph, font=font, fill=(0, 0, 0, 110))
img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
d.text((gx, gy), glyph, font=font, fill=(255, 255, 255, 255))
img.save(f"{out}/icon.png")
img.save(f"{out}/icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((128, 128), Image.LANCZOS).save(f"{out}/../src/chess_insights/web/icon.png", optimize=True)
