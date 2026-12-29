"""Draws Ancor's icon (1024x1024 PNG). Run: python3 draw_icon.py out.png"""
import math, sys
import cairocffi as cairo

S = 1024
surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
c = cairo.Context(surf)

def rgb(h, a=1.0):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)

def rrect(x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()

# soft shadow + background
for i in range(14):
    rrect(100, 112 + i, 824, 824, 185); c.set_source_rgba(0, 0, 0, 0.018); c.fill()
rrect(100, 100, 824, 824, 185)
g = cairo.LinearGradient(0, 100, 0, 924)
g.add_color_stop_rgb(0, *rgb("#1F6B6B")[:3]); g.add_color_stop_rgb(1, *rgb("#0F3D3E")[:3])
c.set_source(g); c.fill()

# water line
c.save(); rrect(100, 100, 824, 824, 185); c.clip()
c.set_source_rgba(*rgb("#2EC4B6", 0.22))
c.move_to(100, 800)
for x in range(100, 925, 8):
    c.line_to(x, 800 + 14 * math.sin((x - 100) / 55))
c.line_to(924, 924); c.line_to(100, 924); c.close_path(); c.fill()
c.restore()

ink = rgb("#F2FAF9")
c.set_line_cap(cairo.LINE_CAP_ROUND)
c.set_line_join(cairo.LINE_JOIN_ROUND)

# ring (coral)
c.set_source_rgba(*rgb("#FF6B5B")); c.set_line_width(36)
c.arc(512, 268, 54, 0, 2 * math.pi); c.stroke()
c.set_source_rgba(*ink)
# shank
c.set_line_width(56); c.move_to(512, 340); c.line_to(512, 742); c.stroke()
# stock
c.set_line_width(48); c.move_to(392, 420); c.line_to(632, 420); c.stroke()
# arms
cx, cy, r = 512, 512, 238
a0, a1 = math.radians(22), math.radians(158)
c.set_line_width(56); c.arc(cx, cy, r, a0, a1); c.stroke()
# flukes (arrow tips)
for ang, side in ((a0, 1), (a1, -1)):
    x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
    c.move_to(x + side * 58, y + 8)
    c.line_to(x - side * 4, y - 92)
    c.line_to(x - side * 64, y + 6)
    c.close_path(); c.fill_preserve(); c.set_line_width(14); c.stroke()

surf.write_to_png(sys.argv[1] if len(sys.argv) > 1 else "icon.png")
