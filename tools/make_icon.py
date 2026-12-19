# -*- coding: utf-8 -*-
"""生成应用图标（开发辅助脚本）"""
import os
from PIL import Image, ImageDraw, ImageFilter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "assets")
os.makedirs(OUT, exist_ok=True)

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

# 圆角背景渐变
grad = Image.new("RGBA", (S, S))
for y in range(S):
    t = y / (S - 1)
    r = int(12 + 8 * t)
    g = int(26 + 20 * t)
    b = int(36 + 30 * t)
    for x in range(S):
        grad.putpixel((x, y), (r, g, b, 255))
mask = Image.new("L", (S, S), 0)
md = ImageDraw.Draw(mask)
md.rounded_rectangle((8, 8, S - 8, S - 8), radius=56, fill=255)
img.paste(grad, (0, 0), mask)

draw = ImageDraw.Draw(img)
# 边框
draw.rounded_rectangle((8, 8, S - 8, S - 8), radius=56,
                       outline=(45, 78, 94, 255), width=2)

# 外圈光晕
glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.arc((44, 44, S - 44, S - 44), 140, 400,
       fill=(79, 209, 197, 90), width=18)
glow = glow.filter(ImageFilter.GaussianBlur(8))
img = Image.alpha_composite(img, glow)

draw = ImageDraw.Draw(img)
# 仪表弧
draw.arc((44, 44, S - 44, S - 44), 140, 400,
         fill=(79, 209, 197, 255), width=11)
# 起点/终点小圆点
draw.ellipse((42, 164, 54, 176), fill=(79, 209, 197, 255))
draw.ellipse((202, 164, 214, 176), fill=(79, 209, 197, 255))

# 闪电
bolt = [(142, 58), (96, 138), (126, 138), (112, 200), (166, 110), (132, 110)]
draw.polygon(bolt, fill=(242, 250, 255, 255))
# 闪电内的一点青色高光
draw.polygon([(142, 58), (118, 102), (132, 102)], fill=(170, 245, 238, 210))

# 底部小标记
draw.rounded_rectangle((104, 216, 152, 222), radius=3,
                       fill=(91, 140, 255, 220))

img.save(os.path.join(OUT, "icon.png"))
img.save(os.path.join(OUT, "icon.ico"),
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                (64, 64), (128, 128), (256, 256)])
print("icon saved")
