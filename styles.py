"""Five looks for the Reel. A different one is used each day."""
import functools, math, random

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
WHITE, DARK = (255, 255, 255), (16, 16, 36)


@functools.lru_cache(maxsize=None)
def font(path, size):
    return ImageFont.truetype(path, size)


@functools.lru_cache(maxsize=None)
def gradient(top, bottom):
    col = Image.new("RGB", (1, H))
    col.putdata([tuple(int(a + (b - a) * y / H) for a, b in zip(top, bottom)) for y in range(H)])
    return col.resize((W, H))


def terminal(i, T, accent):
    img = Image.new("RGB", (W, H), (4, 14, 10))
    d = ImageDraw.Draw(img, "RGBA")
    rng, f = random.Random(4), font(MONO, 30)
    for col in range(30):                                # falling code
        x, speed, offset = col * 36 + 6, rng.uniform(140, 420), rng.uniform(0, 2200)
        head = (T * speed + offset) % 2300 - 200
        for n in range(12):
            ch = "01{}<>/;=+#$"[int(T * 6 + col * 7 + n * 3) % 12]
            d.text((x, head - n * 34), ch, font=f, fill=(60, 255, 140, max(0, 90 - n * 7)))
    d.rectangle((0, 1765, W, H), fill=(6, 26, 18))
    d.line((0, 1765, W, 1765), fill=accent, width=6)
    cursor = "_" if int(T * 2) % 2 else " "
    d.text((40, 1810), f"$ ./show_projects --today {cursor}", font=font(MONO, 36), fill=accent)
    return img


def paper(i, T, accent):
    img = Image.new("RGB", (W, H), (248, 243, 230))
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(int(T * 12) % 60 - 60, H, 60):        # squared paper that creeps along
        d.line((0, y, W, y), fill=(120, 160, 210, 60), width=2)
    for x in range(20, W, 60):
        d.line((x, 0, x, H), fill=(120, 160, 210, 60), width=2)
    d.line((90, 0, 90, H), fill=(230, 100, 100, 130), width=4)
    rng = random.Random(21 + i)
    for n in range(9):                                   # doodles in the margins
        x, y = rng.choice([rng.randrange(25, 90), rng.randrange(990, 1050)]), rng.randrange(300, 1700)
        r, a = rng.randrange(16, 34), T * rng.uniform(-1, 1)
        pts = [(x + r * math.cos(a + k * math.tau / 3), y + r * math.sin(a + k * math.tau / 3)) for k in range(4)]
        d.line(pts, fill=accent + (190,), width=6)
    d.rectangle((0, 1765, W, H), fill=(214, 196, 160))
    d.line((0, 1765, W, 1765), fill=(120, 96, 70), width=8)
    return img


def space(i, T, accent):
    img = gradient((2, 3, 18), (36, 12, 62)).copy()
    d = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(8)
    for _ in range(130):                                 # stars drifting past
        x, y, sp = rng.randrange(W), rng.randrange(H), rng.uniform(10, 90)
        r = sp / 30
        x = (x - T * sp) % W
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(90 + sp)))
    px, py = 900 - 6 * T % 200, 1230                     # ringed planet
    d.ellipse((px - 120, py - 120, px + 120, py + 120), fill=accent)
    d.ellipse((px - 80, py - 90, px + 30, py + 10), fill=(255, 255, 255, 45))
    d.arc((px - 210, py - 55, px + 210, py + 55), 340, 200, fill=(255, 225, 160, 220), width=14)
    d.ellipse((-500, 1700, W + 500, 2500), fill=(92, 88, 112))
    for cx, cy, r in ((160, 1810, 45), (520, 1860, 70), (900, 1790, 35)):
        d.ellipse((cx - r, cy - r / 3, cx + r, cy + r / 3), fill=(70, 66, 90))
    return img


def newsroom(i, T, accent):
    img = gradient((12, 26, 56), (30, 62, 110)).copy()
    d = ImageDraw.Draw(img, "RGBA")
    for row in range(4):                                 # wall of screens
        for col in range(5):
            x, y = 30 + col * 210, 1110 + row * 135
            glow = int(40 + 35 * math.sin(T * 2 + col * 1.7 + row))
            d.rounded_rectangle((x, y, x + 180, y + 110), 10, fill=(120, 190, 255, glow))
            for k in range(3):
                length = 40 + (col * 37 + row * 53 + k * 29 + int(T * 3) * 17) % 110
                d.line((x + 16, y + 28 + k * 27, x + 16 + length, y + 28 + k * 27), fill=(220, 240, 255, 90), width=8)
    d.rectangle((0, 1765, W, H), fill=(10, 16, 34))
    return img


TICKER = "COMMENT LINK FOR THE LINKS"


def desk(img, T, accent):
    """The newsreader's desk and ticker, drawn over the host."""
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(90, 1640), (990, 1640), (1060, 1790), (20, 1790)], fill=(34, 46, 82))
    d.rectangle((90, 1625, 990, 1650), fill=accent)
    d.text((W / 2, 1715), "DEV NEWS", font=font(SANS, 54), fill=WHITE, anchor="mm")
    d.rectangle((0, 1800, W, 1880), fill=accent)
    text = f"NEW EVERY DAY  \u2022  {TICKER}  \u2022  FOLLOW FOR MORE  \u2022  "
    f = font(SANS, 40)
    step = f.getlength(text)
    x = -(T * 170) % step - step
    while x < W:
        d.text((x, 1840), text, font=f, fill=DARK, anchor="lm")
        x += step


def style(name, accents, ink=WHITE, edge=DARK, host="center", transition="flash", back=None, front=None,
          floating=False, bpm=100, key=0):
    return dict(name=name, accents=accents, ink=ink, edge=edge, host=host, transition=transition,
                back=back, front=front, floating=floating, bpm=bpm, key=key)


STYLES = [
    style("city", [(88, 166, 255), (188, 130, 255), (63, 210, 120), (255, 166, 77), (255, 110, 150)], bpm=100),
    style("terminal", [(70, 255, 140), (80, 230, 220), (190, 255, 90)], host="right", transition="glitch",
          back=terminal, bpm=92, key=-3),
    style("paper", [(255, 122, 89), (52, 152, 219), (46, 180, 120), (155, 89, 220)], ink=(30, 34, 60), edge=WHITE,
          host="left", transition="slide", back=paper, bpm=88, key=4),
    style("space", [(255, 140, 90), (120, 200, 255), (210, 130, 255), (255, 210, 90)], host="right",
          transition="zoom", back=space, floating=True, bpm=84, key=-5),
    style("newsroom", [(255, 196, 60), (255, 90, 90), (90, 210, 255)], transition="wipe",
          back=newsroom, front=desk, bpm=108, key=2),
]
