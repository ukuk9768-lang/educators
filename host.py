"""Original cartoon host (a little robot) and its drone friend, drawn and animated in code."""
import math
from PIL import Image, ImageDraw

SS = 1.5                          # draw bigger, then shrink, for smooth edges
CW, CH = 800, 780                 # size of the host's drawing area
INK = (24, 28, 46)
BODY, SHADE, SCREEN = (238, 242, 252), (193, 202, 228), (20, 26, 48)


class Pen:
    def __init__(self, w, h):
        self.img = Image.new("RGBA", (int(w * SS), int(h * SS)), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def _b(self, box):
        return [v * SS for v in box]

    def rr(self, box, r, fill, outline=INK, width=8):
        x0, y0, x1, y1 = (round(v) for v in self._b(box))
        # Pillow fails when the corners meet in a very small shape, so keep the radius just under half
        radius = max(0, min(int(r * SS), (min(x1 - x0, y1 - y0) - 2) // 2))
        self.d.rounded_rectangle((x0, y0, x1, y1), radius, fill=fill, outline=outline, width=int(width * SS))

    def oval(self, box, fill, outline=INK, width=8):
        self.d.ellipse(self._b(box), fill=fill, outline=outline, width=int(width * SS) if outline else 0)

    def limb(self, points, width, fill):
        for colour, w in ((INK, width + 14), (fill, width)):
            pts = [(x * SS, y * SS) for x, y in points]
            self.d.line(pts, fill=colour, width=int(w * SS), joint="curve")
            for x, y in pts:
                r = w * SS / 2
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=colour)

    def arc(self, box, a, b, fill, width):
        self.d.arc(self._b(box), a, b, fill=fill, width=int(width * SS))

    def done(self):
        return self.img.resize((int(self.img.width / SS), int(self.img.height / SS)), Image.LANCZOS)


def mix(a, b, k):
    return a + (b - a) * k


def arm_points(shoulder, upper, lower, side):
    """Angles in degrees: 0 points down, 90 straight out, 180 up."""
    sx, sy = shoulder
    a, b = math.radians(upper), math.radians(lower)
    elbow = (sx + side * 100 * math.sin(a), sy + 100 * math.cos(a))
    hand = (elbow[0] + side * 95 * math.sin(b), elbow[1] + 95 * math.cos(b))
    return [shoulder, elbow, hand]


def pose(name, t):
    """(left arm, right arm) as (upper, lower) angles."""
    idle_l = (22 + 5 * math.sin(t * 2.2), 14 + 8 * math.sin(t * 2.2 + 1))
    idle_r = (22 + 5 * math.sin(t * 2.2 + 2), 14 + 8 * math.sin(t * 2.2 + 3))
    if name == "wave":
        return idle_l, (112, 165 + 30 * math.sin(t * 11))
    if name == "point":
        return idle_l, (132 + 4 * math.sin(t * 5), 158 + 5 * math.sin(t * 5))
    if name == "cheer":
        s = math.sin(t * 12) * 14
        return (135 + s, 172 + s), (135 - s, 172 - s)
    if name == "explain":
        s = math.sin(t * 4)
        return (38 + 22 * s, 88 + 30 * s), (38 - 22 * s, 88 - 30 * s)
    if name == "think":
        return idle_l, (48, -138)
    return idle_l, idle_r


def robot(t, gesture, previous, blend, mouth, accent, walking=False, look=0.0, happy=False):
    p = Pen(CW, CH)
    cx = CW / 2
    bob = 7 * math.sin(t * 3.1) - 10 * mouth
    step = math.sin(t * 11) if walking else 0
    # legs and shoes
    for side in (-1, 1):
        lift = max(0, step * side) * 34
        hip = (cx + side * 52, 600 + bob)
        foot = (cx + side * 62 + (step * 22 if walking else 0), 720 - lift)
        p.limb([hip, foot], 40, SHADE)
        p.rr((foot[0] - 56, foot[1] - 8, foot[0] + 56, foot[1] + 40), 24, accent)
    # body
    p.rr((cx - 125, 420 + bob, cx + 125, 625 + bob), 70, BODY)
    p.rr((cx - 76, 468 + bob, cx + 76, 572 + bob), 30, SCREEN, width=6)
    for i in range(5):                                   # chest meter follows the voice
        h = 12 + 62 * mouth * (0.45 + 0.55 * abs(math.sin(t * 13 + i * 1.3)))
        x = cx - 52 + i * 26
        p.rr((x - 8, 520 + bob - h / 2, x + 8, 520 + bob + h / 2), 8, accent, outline=None, width=0)
    # head, tilting a little
    head = Pen(520, 470)
    hx = 260
    wob = 9 * math.sin(t * 7) * (1 if walking else 0.3)
    head.limb([(hx, 90), (hx + wob * 1.8, 40)], 12, SHADE)
    glow = 30 + 8 * mouth
    head.oval((hx + wob * 1.8 - glow, 40 - glow, hx + wob * 1.8 + glow, 40 + glow), accent)
    for side in (-1, 1):                                  # ears / headphones
        head.rr((hx + side * 205 - 34, 185, hx + side * 205 + 34, 315), 30, accent)
    head.rr((hx - 200, 85, hx + 200, 405), 130, BODY)
    head.rr((hx - 158, 130, hx + 158, 360), 88, SCREEN, width=6)
    blink = 0.12 if (t % 3.1) < 0.13 else 1.0
    for side in (-1, 1):
        ex, ey = hx + side * 72 + look * 16, 218
        if happy:
            head.arc((ex - 40, ey - 24, ex + 40, ey + 46), 200, 340, accent, 16)
        else:
            head.oval((ex - 34, ey - 44 * blink, ex + 34, ey + 44 * blink), accent, None, 0)
            if blink == 1:
                head.oval((ex - 18 + look * 8, ey - 30, ex + 8 + look * 8, ey - 4), (255, 255, 255), None, 0)
        head.oval((hx + side * 122 - 24, 272, hx + side * 122 + 24, 296), (255, 120, 160), None, 0)
    open_ = min(1.0, mouth * 1.25)
    if open_ > 0.08:
        w, h = 46 + 14 * math.sin(t * 17), 12 + 52 * open_
        head.rr((hx + look * 10 - w, 300 - h * 0.3, hx + look * 10 + w, 300 + h * 0.7), min(w, h / 2),
                (255, 255, 255), outline=accent, width=6)
    else:
        head.arc((hx - 48 + look * 10, 256, hx + 48 + look * 10, 320), 30, 150, (255, 255, 255), 12)
    head_img = head.done().rotate(3.5 * math.sin(t * 1.7) + look * 3, Image.BICUBIC, center=(260, 405))
    body = p.done()
    body.alpha_composite(head_img, (int(cx - 260), int(440 + bob - 405)))
    # arms go in front
    arms = Pen(CW, CH)
    new, old = pose(gesture, t), pose(previous, t)
    for side, (u1, l1), (u0, l0) in zip((-1, 1), new, old):
        pts = arm_points((cx + side * 132, 462 + bob), mix(u0, u1, blend), mix(l0, l1, blend), side)
        arms.limb(pts, 38, BODY)
        hx_, hy_ = pts[-1]
        arms.oval((hx_ - 34, hy_ - 34, hx_ + 34, hy_ + 34), accent)
    body.alpha_composite(arms.done())
    return body


def drone(t, accent):
    """A small flying friend."""
    p = Pen(220, 180)
    spin = abs(math.sin(t * 31))
    for x in (45, 175):
        p.limb([(x, 62), (110, 92)], 8, SHADE)
        p.oval((x - 12 - 30 * spin, 40, x + 12 + 30 * spin, 60), (255, 255, 255, 190), INK, 4)
    p.oval((55, 62, 165, 164), accent)
    blink = 0.15 if (t % 2.3) < 0.12 else 1.0
    p.oval((82, 86, 138, 88 + 54 * blink), (255, 255, 255), INK, 5)
    if blink == 1:
        dx = 7 * math.sin(t * 1.4)
        p.oval((99 + dx, 103, 121 + dx, 125), INK, None, 0)
    return p.done()
