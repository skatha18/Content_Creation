"""Draw the soup label texture."""
import math
import sys
from PIL import Image, ImageDraw, ImageFont

W, H = 2048, 720
im = Image.new("RGB", (W, H), (200, 38, 34))
d = ImageDraw.Draw(im)
d.rectangle([0, 400, W, H], fill=(246, 238, 220))
d.rectangle([0, 388, W, 412], fill=(232, 176, 60))
f1 = ImageFont.truetype(r"C:\Windows\Fonts\georgiab.ttf", 190)
f2 = ImageFont.truetype(r"C:\Windows\Fonts\georgiab.ttf", 120)
for cx in (W // 4, 3 * W // 4):
    d.text((cx, 210), "SOUP", font=f1, fill=(255, 248, 235), anchor="mm")
    d.text((cx, 560), "Tomato", font=f2, fill=(190, 36, 32), anchor="mm")
for cx in (W // 2,):
    d.ellipse([cx - 110, 450, cx + 110, 660], fill=(214, 52, 36))
    pts = [(cx + (80 if i % 2 == 0 else 25) * math.cos(i * math.pi / 5), 470 + (50 if i % 2 == 0 else 16) * math.sin(i * math.pi / 5)) for i in range(10)]
    d.polygon(pts, fill=(50, 130, 50))
im.save(sys.argv[1])
