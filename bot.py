"""Daily dev Reel: find repos, narrate, animate, post. Run with --post to publish."""
import argparse, base64, datetime as dt, functools, io, json, math, os, random, re, subprocess, time
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import host
import sound

W, H, FPS = 1080, 1920, 30
API = "https://graph.facebook.com/" + os.getenv("GRAPH_VERSION", "v25.0")
HANDLE = "@educators_.files"
OUT, HISTORY, LINKS = Path("out"), Path("history.json"), Path("LINKS.md")
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
BLOCK = re.compile(r"hack|crack|cheat|exploit|bypass|jailbreak|pentest|stealer|keygen|airdrop|"
                   r"crypto|wallet|casino|betting|porn|nsfw|nude|uncensor|free[- ]?download|activator", re.I)
TIPS = [
    ("git switch", "Use git switch to change branches. It is clearer than git checkout."),
    ("git stash", "Use git stash to set unfinished work aside, then git stash pop to get it back."),
    ("git bisect", "Use git bisect to find the commit that introduced a bug."),
    ("git worktree", "Use git worktree to open two branches in two folders at once."),
    ("Python f-strings", "In Python, write f, then braces around x equals, to print a name and its value."),
    ("enumerate", "In Python, use enumerate when you need both the index and the item."),
    ("pathlib", "Use Python's pathlib to build file paths that work on every system."),
    ("Optional chaining", "In JavaScript, a question mark and dot safely reads a value that may be missing."),
    ("console.table", "In JavaScript, console dot table shows a list of objects as a neat table."),
    ("CSS clamp", "Use the CSS clamp function for font sizes that scale between two limits."),
    ("HTTP status 429", "Status 429 means too many requests. Wait, then retry with a longer delay."),
    ("Environment variables", "Keep API keys in environment variables, never in your code."),
]


def clean(text, limit=100):
    text = re.sub(r"https?://\S+", "", text or "")
    text = re.sub(r"[^\x20-\x7E]", "", text)          # drops emoji and other scripts
    text = re.sub(r"\s+", " ", text).strip(" .-|:")
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" .,;:-") + "..."
    return text


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def find_repos(seen, count=3):
    since = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    r = requests.get("https://api.github.com/search/repositories", headers=headers, timeout=30,
                     params={"q": f"created:>{since} stars:>100", "sort": "stars", "per_page": 100})
    r.raise_for_status()
    picked = []
    for repo in r.json()["items"]:
        desc = clean(repo.get("description"))
        blob = " ".join([repo["full_name"], repo.get("description") or "", " ".join(repo.get("topics", []))])
        if repo["full_name"] in seen or len(desc) < 25 or not repo.get("license") or BLOCK.search(blob):
            continue
        picked.append({"full": repo["full_name"], "name": repo["name"], "desc": desc,
                       "stars": repo["stargazers_count"], "lang": repo.get("language") or ""})
        if len(picked) == count:
            break
    return picked


def build_scenes(repos, tip):
    many = f"{len(repos)} new GitHub repo" + ("s" if len(repos) != 1 else "")
    scenes = [{"title": many, "body": "You should see these",
               "say": f"Stop scrolling. {many} you should see."}]
    for i, r in enumerate(repos, 1):
        spoken = re.sub(r"[-_]", " ", r["name"])
        scenes.append({"title": r["name"], "body": r["desc"], "rank": i, "stars": r["stars"], "lang": r["lang"],
                       "say": f"Number {i}. {spoken}. In their words: {clean(r['desc'], 80).rstrip('.')}."})
    scenes.append({"title": tip[0], "body": tip[1], "label": "DEV TIP", "say": "Today's tip. " + tip[1]})
    scenes.append({"title": "Comment LINK", "body": "Follow " + HANDLE + " to get the links",
                   "say": "Want the links? Follow, then comment LINK, and check your messages."})
    return scenes


@functools.lru_cache(maxsize=None)
def font(size, bold=True):
    return ImageFont.truetype(str(FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def clamp(x):
    return max(0.0, min(1.0, x))


def ease(x):                       # fast start, soft landing
    return 1 - (1 - clamp(x)) ** 3


def back(x):                       # small overshoot
    x = clamp(x) - 1
    return 1 + 2.4 * x ** 3 + 1.4 * x ** 2


def layout(text, size, bold, width, max_lines):
    """Word positions for centred, wrapped text. Shrinks the font until it fits."""
    while True:
        f = font(size, bold)
        lines, line = [], []
        for word in text.split():
            if line and f.getlength(" ".join(line + [word])) > width:
                lines.append(line)
                line = []
            line.append(word)
        lines.append(line)
        fits = len(lines) <= max_lines and all(f.getlength(" ".join(l)) <= width for l in lines)
        if fits or size <= 30:
            break
        size -= 4
    words = []
    for row, l in enumerate(lines):
        x = (W - f.getlength(" ".join(l))) / 2
        for word in l:
            words.append((word, x, row * int(size * 1.38), f.getlength(word)))
            x += f.getlength(word + " ")
    return words, f, len(lines) * int(size * 1.38)


def pill(d, cx, cy, text, f, fill, ink):
    w = f.getlength(text) + 64
    d.rounded_rectangle((cx - w / 2, cy - 40, cx + w / 2, cy + 40), 40, fill=fill)
    d.text((cx, cy), text, font=f, fill=ink, anchor="mm")


def preview_image(full):
    """GitHub's share card for a repo. Returns None if it cannot be loaded."""
    try:
        r = requests.get(f"https://opengraph.githubassets.com/1/{full}", timeout=30)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB").resize((1200, 600))
    except Exception as e:
        print("No preview image for", full, e)
        return None


def rounded(img, radius=36):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius, fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def zoomed(img, progress):
    """Slow push-in on a picture."""
    z = 1 + 0.12 * progress
    cw, ch = img.width / z, img.height / z
    x, y = (img.width - cw) / 2, (img.height - ch) / 2
    return rounded(img.resize((980, 490), Image.BILINEAR, box=(x, y, x + cw, y + ch)))


def window(lines, t, height):
    """A code window that types its lines."""
    img = Image.new("RGBA", (980, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 979, height - 1), 36, fill=(22, 27, 34, 245), outline=(48, 54, 61), width=3)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse((34 + i * 46, 30, 62 + i * 46, 58), fill=c)
    f, left, y = font(36, False), int(t * 30), 100
    for n, line in enumerate(lines):
        shown = line[:max(left, 0)]
        colour = (63, 185, 80) if line.startswith("$") else (201, 209, 217)
        d.text((40, y), shown, font=f, fill=colour)
        if 0 <= left < len(line) or (n == len(lines) - 1 and left >= len(line) and int(t * 2) % 2 == 0):
            x = 40 + d.textlength(shown, font=f)
            d.rectangle((x + 4, y, x + 22, y + 40), fill=(88, 166, 255))
        left -= len(line)
        y += 58
    return img


ACCENTS = [(88, 166, 255), (188, 130, 255), (63, 210, 120), (255, 166, 77), (255, 110, 150), (80, 220, 220)]


@functools.lru_cache(maxsize=None)
def sky(i):
    """Night-to-dawn gradient with a moon, one mood per scene."""
    top, bottom = [((14, 16, 48), (70, 40, 120)), ((8, 30, 60), (20, 110, 130)), ((40, 14, 62), (150, 50, 110)),
                   ((10, 24, 52), (60, 80, 170)), ((46, 22, 40), (190, 90, 70)), ((16, 16, 52), (100, 50, 150))][i % 6]
    k = np.linspace(0, 1, H)[:, None, None]
    grad = (np.array(top) * (1 - k) + np.array(bottom) * k).astype(np.uint8)
    img = Image.fromarray(np.repeat(grad, W, axis=1), "RGB")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((760, 1060, 1010, 1310), fill=(255, 240, 200, 90))
    img.paste(glow.filter(ImageFilter.GaussianBlur(40)), (0, 0), glow.filter(ImageFilter.GaussianBlur(40)))
    ImageDraw.Draw(img).ellipse((820, 1120, 950, 1250), fill=(255, 244, 214))
    return img


@functools.lru_cache(maxsize=None)
def skyline(layer):
    """A row of buildings that can scroll forever."""
    rng = random.Random(layer)
    colour = [(36, 30, 78, 255), (22, 20, 54, 255)][layer]
    img = Image.new("RGBA", (W * 2, 620), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = 0
    while x < W:
        bw, bh = rng.randint(90, 190), rng.randint(180, 420) - layer * 60
        bw = min(bw, W - x)
        for off in (0, W):
            d.rounded_rectangle((x + off, 620 - bh, x + off + bw - 8, 640), 14, fill=colour)
        for wy in range(620 - bh + 24, 560, 46):
            for wx in range(x + 18, x + bw - 36, 42):
                if rng.random() < 0.28:
                    for off in (0, W):
                        d.rectangle((wx + off, wy, wx + off + 16, wy + 22), fill=(255, 214, 120, 170 - layer * 40))
        x += bw
    return img


def backdrop(i, T, accent):
    img = sky(i).copy()
    d = ImageDraw.Draw(img, "RGBA")
    rng = random.Random(11)
    for _ in range(70):                                  # twinkling stars
        x, y, ph = rng.randrange(W), rng.randrange(60, 1100), rng.random() * 6
        r = 2 + 2.5 * max(0, math.sin(T * 2.4 + ph))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 170))
    s = (T * 1.7) % 1                                     # shooting star
    if int(T * 1.7) % 4 == 0:
        x, y = 1150 - 900 * s, 260 + 420 * s
        d.line((x, y, x + 150, y - 70), fill=(255, 255, 255, int(220 * (1 - s))), width=5)
    for layer, speed, y in ((0, 18, 1100), (1, 42, 1190)):
        sl = skyline(layer)
        img.paste(sl, (-int(T * speed) % W - W, y), sl)
    d.rectangle((0, 1765, W, H), fill=(20, 18, 46, 255))
    d.line((0, 1765, W, 1765), fill=accent + (255,), width=10)
    for x in range(-int(T * 90) % 160 - 160, W, 160):
        d.line((x, 1840, x + 80, 1840), fill=accent + (130,), width=12)
    return img


def outlined(d, xy, text, f, fill, stroke=7, anchor=None):
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(16, 16, 36), anchor=anchor)


def star_shape(d, x, y, r, angle, fill):
    pts = []
    for n in range(10):
        a = angle + n * math.pi / 5
        rr = r if n % 2 == 0 else r * 0.45
        pts.append((x + rr * math.sin(a), y - rr * math.cos(a)))
    d.polygon(pts, fill=fill)


def rocket(layer, x, y, t, accent):
    r = Image.new("RGBA", (260, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(r)
    flame = 80 + 40 * abs(math.sin(t * 23))
    d.polygon([(95, 280), (165, 280), (130, 280 + flame)], fill=(255, 170, 50))
    d.polygon([(110, 280), (150, 280), (130, 280 + flame * 0.6)], fill=(255, 240, 150))
    for side in (-1, 1):
        d.polygon([(130 + side * 45, 190), (130 + side * 105, 295), (130 + side * 40, 270)], fill=accent)
    d.ellipse((72, 30, 188, 290), fill=(240, 244, 255), outline=(24, 28, 46), width=8)
    d.ellipse((100, 110, 160, 170), fill=(90, 190, 255), outline=(24, 28, 46), width=8)
    r = r.rotate(-35, Image.BICUBIC)
    layer.alpha_composite(r, (int(x), int(y)))


def props(layer, d, scene, i, last, t, accent):
    """Things that move around the host, different in each kind of scene."""
    if i == 0:
        k = clamp(t / 2.6)
        if k < 1:
            rocket(layer, -260 + 1400 * k, 1430 - 900 * k * k, t, accent)
    elif "rank" in scene and t > 1.0:                    # burst of stars
        age = t - 1.0
        rng = random.Random(i)
        for _ in range(26):
            a, v = rng.uniform(-1.5, 1.5), rng.uniform(380, 900)
            x = W / 2 + math.sin(a) * v * age
            y = 1420 - math.cos(a) * v * age + 650 * age * age
            if age < 1.7 and 0 < x < W:
                star_shape(d, x, y, 24, age * rng.uniform(-5, 5), (255, 214, 80, int(255 * clamp(1.7 - age))))
    elif scene.get("label"):                             # light bulb idea
        k = back((t - 0.6) / 0.5) if t > 0.6 else 0
        if k > 0:
            x, y, r = 870, 1270 + 14 * math.sin(t * 3), 70 * k
            for n in range(9):
                a = n * math.tau / 9 + t
                d.line((x + math.sin(a) * r * 1.3, y + math.cos(a) * r * 1.3,
                        x + math.sin(a) * r * 1.75, y + math.cos(a) * r * 1.75), fill=(255, 230, 120, 230), width=10)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 220, 80), outline=(16, 16, 36), width=8)
            d.rounded_rectangle((x - r * 0.45, y + r * 0.85, x + r * 0.45, y + r * 1.45), 12,
                                fill=(180, 190, 210), outline=(16, 16, 36), width=6)
    if i == last:                                        # floating hearts
        rng = random.Random(5)
        for n in range(16):
            x, sp = rng.randrange(80, 1000), rng.uniform(220, 420)
            y = 1800 - ((t * sp + n * 137) % 900)
            x += 30 * math.sin(t * 3 + n)
            r = rng.randrange(16, 32)
            fill = (255, 90, 140, 220)
            d.ellipse((x - r, y - r * 0.6, x, y + r * 0.4), fill=fill)
            d.ellipse((x, y - r * 0.6, x + r, y + r * 0.4), fill=fill)
            d.polygon([(x - r, y), (x + r, y), (x, y + r * 1.2)], fill=fill)


def chunks(say):
    """Short caption groups of a few words, split at sentence ends."""
    out, cur = [], []
    for word in say.split():
        cur.append(word)
        if len(cur) == 4 or len(" ".join(cur)) > 20 or word[-1] in ".!?:":
            out.append(cur)
            cur = []
    return out + ([cur] if cur else [])


def captions(d, say, t, speech, accent):
    groups = chunks(say)
    weight = lambda w: len(w) + 2 + (6 if w[-1] in ".!?:," else 0)
    total = sum(weight(w) for g in groups for w in g)
    pos, spans = 0, []
    for g in groups:
        span = []
        for w in g:
            span.append((w, speech * pos / total, speech * (pos + weight(w)) / total))
            pos += weight(w)
        spans.append(span)
    current = next((g for g in spans if t < g[-1][2]), spans[-1])
    words, f, _ = layout(" ".join(w for w, _, _ in current), 70, True, 940, 2)
    pop = 0.85 + 0.15 * back((t - current[0][1]) / 0.2)
    for (word, x, y, width), (_, a, b) in zip(words, current):
        active = a <= t < b
        yy = 935 + y - (10 if active else 0) + (1 - pop) * 120
        if active:
            d.rounded_rectangle((x - 14, yy - 8, x + width + 14, yy + f.size + 18), 20, fill=accent)
        outlined(d, (x, yy), word, f, (16, 16, 36) if active else (255, 255, 255), 0 if active else 8)


def draw_scene(scene, visual, i, last, t, mouth, accent):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    picture, code = visual
    dur, speech = scene["dur"], scene["speech"]

    card = zoomed(picture, t / dur) if picture else window(code, t, 490)
    s = 0.6 + 0.4 * back(t / 0.55)
    card = card.resize((int(card.width * s), int(card.height * s)), Image.BILINEAR)
    card = card.rotate(1.6 * math.sin(t * 1.5), Image.BICUBIC, expand=True)
    layer.alpha_composite(card, ((W - card.width) // 2, 480 + int(10 * math.sin(t * 2)) - card.height // 2))

    if "stars" in scene and t > 0.9:
        count = int(scene["stars"] * ease((t - 0.9) / 1.4))
        text = f"\u2605 {count:,}" + (f"   {scene['lang']}" if scene["lang"] else "")
        pill(d, W / 2, 728 + int(50 * (1 - back((t - 0.9) / 0.5))), text, font(42), (28, 34, 60, 255), (255, 214, 90))

    title = f"#{scene['rank']}  {scene['title']}" if "rank" in scene else scene["title"]
    words, f, _ = layout(title, 80, True, 960, 1)
    for n, (word, x, y, _) in enumerate(words):
        k = back((t - 0.1 - n * 0.09) / 0.4) if t > 0.1 + n * 0.09 else 0
        if k:
            outlined(d, (x, 805 + y + (1 - k) * 70), word, f, (255, 255, 255), 9)

    captions(d, scene["say"], t - 0.3, speech, accent)
    props(layer, d, scene, i, last, t, accent)

    # the host: chooses a gesture for the moment
    walking = i == 0 and t < 1.3
    if i == 0:
        steps = [(0, "rest"), (1.3, "wave"), (3.2, "point")]
    elif i == last:
        steps = [(0, "explain"), (1.2, "cheer"), (2.6, "wave")]
    elif "rank" in scene:
        steps = [(0, "point"), (1.0, "cheer"), (2.2, "explain"), (dur * 0.7, "point")]
    else:
        steps = [(0, "think"), (1.4, "point"), (3.0, "explain")]
    idx = max(n for n, (at, _) in enumerate(steps) if at <= t)
    at, gesture = steps[idx]
    previous = steps[idx - 1][1] if idx else "rest"
    jump = 0
    if gesture == "cheer" and t - at < 0.7:
        jump = math.sin(math.pi * (t - at) / 0.7) * 110
    size = 0.86                                          # leaves room for the captions above
    wide, tall = int(host.CW * size), int(host.CH * size)
    x = (W - wide) / 2
    if walking:
        x = -wide + (x + wide) * ease(t / 1.3)
    shadow = 130 - jump * 0.4
    d.ellipse((x + wide / 2 - shadow, 1750, x + wide / 2 + shadow, 1790), fill=(0, 0, 0, 110))
    bot_img = host.robot(t, gesture, previous, ease((t - at) / 0.3), mouth, accent,
                         walking=walking, look=0.6 * math.sin(t * 0.9), happy=gesture == "cheer")
    bot_img = bot_img.resize((wide, tall), Image.LANCZOS)
    layer.alpha_composite(bot_img, (max(int(x), 0), int(1778 - 760 * size - jump)), (max(int(-x), 0), 0))
    buddy = host.drone(t, accent)
    bx = 110 + 45 * math.sin(t * 1.3 + i)
    by = 1360 + 60 * math.sin(t * 2.1)
    layer.alpha_composite(buddy, (int(bx - 60), int(by)))
    return layer


def render(scenes, out, visuals):
    voices, starts, effects, total = [], [], [], 0.0
    for i, scene in enumerate(scenes):
        v = sound.speak(scene["say"])
        scene["speech"] = len(v) / sound.RATE
        scene["dur"] = math.ceil((scene["speech"] + 0.75) * FPS) / FPS
        voices.append(v)
        starts.append(total + 0.3)
        effects += [(total, "whoosh", 0.3), (total + 0.02, "boom", 0.5), (total + 0.05, "beep", 0.3), (total + 0.25, "typing", 0.45)]
        if i:
            effects.append((total - 0.7, "riser", 0.18))
        if "rank" in scene:
            effects.append((total + 1.0, "sparkle", 0.22))
        total += scene["dur"]
    voice = sound.mix(voices, starts, effects, total, OUT / "audio.wav", OUT / "clean.wav")
    hop = sound.RATE // FPS
    loud = np.array([np.sqrt(np.mean(voice[n:n + hop] ** 2)) for n in range(0, len(voice), hop)])
    loud = np.clip(loud / max(np.percentile(loud, 95), 1e-6), 0, 1)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(OUT / "audio.wav"),
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-shortest", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    count, frame_no, done = len(scenes), 0, 0.0
    for i, (scene, visual) in enumerate(zip(scenes, visuals)):
        accent, dur = ACCENTS[i % len(ACCENTS)], scene["dur"]
        for n in range(round(dur * FPS)):
            t = n / FPS
            frame = backdrop(i, done + t, accent)
            mouth = float(loud[min(frame_no, len(loud) - 1)])
            layer = draw_scene(scene, visual, i, count - 1, t, mouth, accent)
            frame.paste(layer, (0, 0), layer)
            z = 1 + 0.10 * (1 - ease(t / 0.45)) + 0.025 * (t / dur)      # punch in, then drift
            cw, ch = W / z, H / z
            frame = frame.resize((W, H), Image.BILINEAR, box=((W - cw) / 2, (H - ch) / 2, (W + cw) / 2, (H + ch) / 2))
            if i and t < 0.12:
                frame = Image.blend(frame, Image.new("RGB", (W, H), (255, 255, 255)), 0.55 * (1 - t / 0.12))
            d = ImageDraw.Draw(frame)
            seg = (W - 100 - 10 * (count - 1)) / count
            for s in range(count):
                x = 50 + s * (seg + 10)
                d.rounded_rectangle((x, 150, x + seg, 162), 6, fill=(90, 96, 130))
                part = 1 if s < i else (t / dur if s == i else 0)
                if part * seg > 12:
                    d.rounded_rectangle((x, 150, x + seg * part, 162), 6, fill=accent)
            d.text((W / 2, 215), HANDLE, font=font(34), fill=(215, 220, 240), anchor="mm")
            proc.stdin.write(frame.tobytes())
            frame_no += 1
        done += dur
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-i", str(OUT / "clean.wav"),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest",
                    str(out.with_name("reel_voice.mp4"))], check=True)


def build_visuals(repos, tip):
    visuals = [(None, ["$ gh search repos --sort stars", "searching new projects...", f"found {len(repos)} to show you"])]
    for r in repos:
        picture = preview_image(r["full"])
        owner, name = r["full"].split("/", 1)
        code = [f"$ gh repo view {owner}/", f"    {name[:36]}", f"stars: {r['stars']:,}"]
        visuals.append((picture, code))
    visuals.append((None, ["# tip of the day", f"$ {tip[0]}"[:40], "saved to your toolbox"]))
    visuals.append((None, ["> add a comment...", "> LINK", "links sent to your DMs!"]))
    return visuals


def check(response):
    body = response.json()
    if not response.ok or "error" in body:
        raise RuntimeError(f"Instagram error {response.status_code}: {body}")
    return body


def trending_track():
    """One of Instagram's trending music tracks, or None. Changes from day to day."""
    try:
        found = []
        for query in ("technology", "electronic", "synthwave"):      # tech-style music, not film songs
            found = check(requests.get(f"{API}/ig_audio", timeout=30,
                                       headers={"Authorization": f"Bearer {os.environ['IG_TOKEN']}"},
                                       params={"audio_type": "music", "search_query": query,
                                               "user_id": os.environ["IG_USER_ID"]}))["audio"]
            found = [a for a in found if not BLOCK.search(f"{a.get('title', '')} {a.get('display_artist', '')}")][:5]
            if found:
                break
        track = found[dt.date.today().toordinal() % len(found)]
        print(f"Trending track: {track.get('title')} - {track.get('display_artist')}")
        return track
    except Exception as e:
        print("No trending track available:", e)
        return None


def public_url(video):
    """A public address for the video, on a 'media' branch that only ever holds the latest one."""
    repo, auth = os.environ["GITHUB_REPOSITORY"], {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}
    git = f"https://api.github.com/repos/{repo}/git"

    def send(method, path, body):
        r = requests.request(method, f"{git}/{path}", headers=auth, json=body, timeout=300)
        r.raise_for_status()
        return r.json()

    blob = send("POST", "blobs", {"content": base64.b64encode(video.read_bytes()).decode(), "encoding": "base64"})
    tree = send("POST", "trees", {"tree": [{"path": "reel.mp4", "mode": "100644", "type": "blob", "sha": blob["sha"]}]})
    commit = send("POST", "commits", {"message": "Latest Reel", "tree": tree["sha"], "parents": []})["sha"]
    if requests.get(f"{git}/ref/heads/media", headers=auth, timeout=30).ok:
        send("PATCH", "refs/heads/media", {"sha": commit, "force": True})
    else:
        send("POST", "refs", {"ref": "refs/heads/media", "sha": commit})
    return f"https://raw.githubusercontent.com/{repo}/{commit}/reel.mp4"


def upload(video, caption, track=None):
    """Sends the video to Instagram and waits until it is ready. Nothing is public yet."""
    user, token = os.environ["IG_USER_ID"], os.environ["IG_TOKEN"]
    auth = {"Authorization": f"Bearer {token}"}
    data = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
            "thumb_offset": 1800}                                    # cover picture: the hook, fully shown
    if track:                                                        # music stays quiet under the voice
        data["audio_configuration"] = json.dumps({"audio_id": track["audio_id"], "audio_volume": 35,
                                                  "video_volume": 100})
        del data["upload_type"]                                      # music needs Instagram to fetch the file itself
        data["video_url"] = public_url(video)
    box = check(requests.post(f"{API}/{user}/media", headers=auth, timeout=60, data=data))
    if not track:
        size = video.stat().st_size
        with video.open("rb") as fh:
            check(requests.post(box["uri"], data=fh, timeout=600,
                                headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)}))
    for _ in range(60):
        status = check(requests.get(f"{API}/{box['id']}", headers=auth, timeout=30,
                                    params={"fields": "status_code,status"}))
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram rejected the video: {status}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram took too long to process the video")
    return box["id"]


def prepare(video, caption):
    """Uploads with trending music if Instagram allows it, otherwise with the built-in beat."""
    track = trending_track() if os.getenv("TRENDING") == "1" else None
    if track:
        try:
            box = upload(video.with_name("reel_voice.mp4"), caption, track)
            print("Trending music attached.")
            return box
        except Exception as e:
            print("Trending music was refused, using the built-in beat:", e)
    return upload(video, caption)


def publish(video, caption):
    user, auth = os.environ["IG_USER_ID"], {"Authorization": f"Bearer {os.environ['IG_TOKEN']}"}
    box = prepare(video, caption)
    return check(requests.post(f"{API}/{user}/media_publish", headers=auth, timeout=60,
                               data={"creation_id": box}))["id"]


def write_links(history):
    """One permanent page listing the projects from every posted Reel, newest first."""
    lines = [f"# Links from {HANDLE}", "", "Projects shown in the Reels. Check a project before you run it."]
    days = {}
    for entry in reversed(history):                              # newest first, one heading per day
        days.setdefault(entry["date"], []).extend(entry["repos"])
    for day, names in days.items():
        lines += ["", f"## {day}", ""] + [f"- [{name}](https://github.com/{name})" for name in names]
    LINKS.write_text("\n".join(lines) + "\n")


def hashtags(repos):
    """Instagram allows five. Three fixed ones, then the languages in today's video."""
    known = {"Python": "#python", "JavaScript": "#javascript", "TypeScript": "#typescript", "Rust": "#rust",
             "Go": "#golang", "Java": "#java", "C++": "#cpp", "Swift": "#swift", "Kotlin": "#kotlin"}
    tags = ["#github", "#coding", "#developers"]
    for tag in [known.get(r["lang"]) for r in repos] + ["#opensource", "#programming"]:
        if tag and tag not in tags and len(tags) < 5:
            tags.append(tag)
    return " ".join(tags)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--post", action="store_true", help="publish to Instagram")
    args.add_argument("--again", action="store_true", help="post even if one went out today")
    args = args.parse_args()
    OUT.mkdir(exist_ok=True)
    history = load_history()
    today = dt.date.today().isoformat()
    if args.post and not args.again and any(h.get("date") == today for h in history):
        print("Already posted today.")
        return
    repos = find_repos({name for h in history for name in h["repos"]})
    if not repos:
        print("No suitable new repos today. Nothing posted.")
        return
    tip = TIPS[dt.date.today().toordinal() % len(TIPS)]
    scenes = build_scenes(repos, tip)
    video = OUT / "reel.mp4"
    render(scenes, video, build_visuals(repos, tip))
    durations = [sc["dur"] for sc in scenes]
    names = "\n".join(f"{n}. {r['name']}" for n, r in enumerate(repos, 1))
    caption = (f"{len(repos)} new GitHub repos developers should see 👀\n\n{names}\n\n"
               "💬 Follow and comment LINK to get the links in your DMs.\n"
               "📌 Save this for later.\n\nCheck a project before you run it. Narrated by an AI voice.\n\n"
               + hashtags(repos))
    (OUT / "caption.txt").write_text(caption)
    print(f"Made {video} ({sum(durations):.1f}s)\n{caption}")
    if args.post:
        media_id = publish(video, caption)
        history.append({"date": today, "repos": [r["full"] for r in repos]})
        HISTORY.write_text(json.dumps(history[-200:], indent=1))
        write_links(history[-200:])
        print("Posted:", media_id)
    elif os.getenv("IG_TOKEN") and os.getenv("IG_USER_ID"):
        prepare(video, caption)                       # test run: upload and check, but never publish
        print("Test only. Nothing was published.")


if __name__ == "__main__":
    main()
