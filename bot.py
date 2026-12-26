"""Daily dev Reel: find repos, narrate, animate, post. Run with --post to publish."""
import argparse, base64, datetime as dt, functools, io, json, math, os, random, re, subprocess, time
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import host
import sound
import styles

W, H, FPS = 1080, 1920, 30
API = "https://graph.facebook.com/" + os.getenv("GRAPH_VERSION", "v25.0")
HANDLE = "@educators_.files"
OUT, HISTORY, LINKS = Path("out"), Path("history.json"), Path("LINKS.md")
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
BLOCK = re.compile(r"hack|crack|cheat|exploit|bypass|jailbreak|pentest|stealer|keygen|airdrop|"
                   r"crypto|wallet|casino|betting|porn|nsfw|nude|uncensor|abliterat|heretic|roleplay|f[-_*u]?ck|shit|free[- ]?download|activator", re.I)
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
    ("git restore", "Use git restore with a file name to throw away changes in just that file."),
    ("git reflog", "Lost a commit? git reflog shows where your branch has been, so you can get it back."),
    ("git add -p", "Use git add dash p to commit only the parts of a file you choose."),
    ("Reverse search", "In a terminal, press control R to search the commands you ran before."),
    ("cd -", "In a terminal, c d followed by a dash jumps back to your previous folder."),
    ("Python zip", "In Python, use zip to loop over two lists side by side."),
    ("Python Counter", "Python's Counter, from collections, counts the items in a list in one line."),
    ("python -m venv", "Make a virtual environment for each Python project, so packages do not clash."),
    ("breakpoint()", "In Python, call breakpoint to pause your program and look around."),
    ("Destructuring", "In JavaScript, destructuring pulls several values out of an object in one line."),
    ("Nullish coalescing", "In JavaScript, two question marks give a default only for null or undefined."),
    ("Promise.all", "Use Promise all to run independent requests at the same time, not one by one."),
    ("CSS grid center", "To center anything in CSS, set display grid and place items center."),
    ("aspect-ratio", "The CSS aspect ratio property keeps a box in shape at any width."),
    ("SQL EXPLAIN", "Put EXPLAIN before a slow SQL query to see how the database runs it."),
    ("Database index", "Add an index to a column you search often, and reads can get much faster."),
    ("Parameterized queries", "Use parameterized queries so user input can never change your SQL."),
    ("HTTP caching", "Set cache headers so browsers do not download the same file twice."),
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


def github_search(query):
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    r = requests.get("https://api.github.com/search/repositories", headers=headers, timeout=30,
                     params={"q": query, "sort": "stars", "per_page": 100})
    r.raise_for_status()
    return r.json()["items"]


def pick(found, seen, count):
    picked = []
    for repo in found:
        desc = clean(repo.get("description"))
        blob = " ".join([repo["full_name"], repo.get("description") or "", " ".join(repo.get("topics", []))])
        if (repo["full_name"] in seen or len(desc) < 25 or not repo.get("license") or BLOCK.search(blob)
                or any(p["full"] == repo["full_name"] for p in picked)):
            continue
        picked.append({"full": repo["full_name"], "name": repo["name"], "desc": desc,
                       "count": repo["stargazers_count"], "extra": repo.get("language") or "", "icon": "\u2605",
                       "url": "https://github.com/" + repo["full_name"],
                       "picture": "https://opengraph.githubassets.com/1/" + repo["full_name"]})
        if len(picked) == count:
            break
    return picked


def days_ago(n):
    return (dt.date.today() - dt.timedelta(days=n)).isoformat()


def find_repos(seen, count=3):
    return pick(github_search(f"created:>{days_ago(10)} stars:>100"), seen, count)


def find_tools(seen, count=3):
    """Young command-line and developer tools."""
    found = []
    for topic in ("cli", "developer-tools", "devtools"):
        found += github_search(f"topic:{topic} created:>{days_ago(45)} stars:>40")
    return pick(sorted(found, key=lambda r: -r["stargazers_count"]), seen, count)


TASKS = {"text-generation": "writes text and code", "image-text-to-text": "reads pictures and answers questions",
         "text-to-image": "makes pictures from text", "text-to-video": "makes video from text",
         "image-to-video": "turns a picture into video", "text-to-speech": "turns text into speech",
         "automatic-speech-recognition": "turns speech into text", "image-to-image": "edits pictures",
         "text-to-audio": "makes sound from text", "translation": "translates between languages",
         "feature-extraction": "helps you build search", "any-to-any": "works with text, pictures and sound"}
OPEN_LICENSES = {"apache-2.0", "mit"}


def find_models(seen, count=3):
    """Trending new models on Hugging Face under licences that allow free use."""
    r = requests.get("https://huggingface.co/api/models", timeout=30,
                     params={"sort": "trendingScore", "limit": 200, "full": "true"})
    r.raise_for_status()
    picked, authors = [], set()
    for m in r.json():
        full, tags = m.get("id", ""), m.get("tags") or []
        licence = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), "")
        task = TASKS.get(m.get("pipeline_tag"))
        author = full.split("/")[0]
        if ("/" not in full or full in seen or author in authors or not task or licence not in OPEN_LICENSES
                or m.get("gated") or (m.get("createdAt") or "")[:10] < days_ago(60)
                or BLOCK.search(full + " " + " ".join(tags))
                or re.search(r"gguf|awq|gptq|mlx|lora|quant|-[48]bit|fp8", full, re.I)):
            continue
        authors.add(author)
        picked.append({"full": full, "name": full.split("/", 1)[1],
                       "desc": f"This model {task}. Free to download, {licence} licence.",
                       "count": m.get("likes", 0), "extra": licence, "icon": "\u2665",
                       "url": "https://huggingface.co/" + full,
                       "picture": f"https://cdn-thumbnails.huggingface.co/social-thumbnails/models/{full}.png"})
        if len(picked) == count:
            break
    return picked


def find_tricks(seen, count=3):
    """Coding tricks from the list above, the ones not shown yet first."""
    fresh = [t for t in TIPS if "tip:" + t[0] not in seen] or TIPS
    return [{"full": "tip:" + t[0], "name": t[0], "desc": t[1], "url": None} for t in fresh[:count]]


TOPICS = {
    "repos": {"find": find_repos, "noun": "new GitHub repos", "short": "new repos", "news": "Developer news"},
    "models": {"find": find_models, "noun": "free AI models", "short": "free AI models", "news": "AI news"},
    "tools": {"find": find_tools, "noun": "new developer tools", "short": "new tools", "news": "Tool news"},
    "tricks": {"find": find_tricks, "noun": "coding tricks", "short": "coding tricks", "news": "Coding desk"},
}


OUTRO = {"kind": "outro", "title": "Comment LINK", "body": "Follow " + HANDLE + " to get the links",
         "say": "Want the links? Follow, then comment LINK, and check your messages."}
FORMATS = ["countdown", "news", "quiz", "tip-first"]


def build_scenes(items, tip, form, topic):
    """Each format opens, orders and talks about the day's topic in its own way."""
    words, tricks = TOPICS[topic], topic == "tricks"
    n = len(items)
    many = f"{n} {words['noun']}"
    order = list(reversed(items)) if form == "countdown" else list(items)
    scenes = []
    for i, r in enumerate(order):
        spoken = re.sub(r"[-_]", " ", r["name"])
        about = r["desc"].rstrip(".") if tricks or topic == "models" else clean(r["desc"], 80).rstrip(".")
        named = f"{spoken}. {about}."
        if form == "countdown":
            badge, say = f"#{n - i}", f"Number {n - i}. {named}"
        elif form == "news":
            lead = "First story." if i == 0 else "And finally." if i == n - 1 else "Next up."
            badge, say = f"NEWS {i + 1}", f"{lead} {named}"
        elif form == "quiz":
            letter = "ABC"[i]
            badge, say = letter, f"Option {letter}. {named}"
        else:
            lead = "First up," if i == 0 else "Last one," if i == n - 1 else "Then,"
            badge, say = f"{i + 1}/{n}", f"{lead} {named}"
        scene = {"kind": "repo", "repo": r, "title": r["name"], "body": r["desc"], "rank": i + 1,
                 "badge": badge, "say": say}
        if "count" in r:
            scene.update(stars=r["count"], lang=r["extra"], icon=r["icon"])
        scenes.append(scene)

    outro = dict(OUTRO)
    if tricks:
        outro = {"kind": "outro", "title": "Follow for more", "body": "",
                 "say": "Which one was new to you? Tell me in the comments, and follow for more."}
    if form == "countdown":
        hook = {"kind": "hook", "title": f"Top {words['short']}", "say": f"Stop scrolling. {many}, counting down."}
    elif form == "news":
        hook = {"kind": "hook", "title": words["news"], "say": f"{words['news']}. {many} today."}
    elif form == "quiz":
        ask = "did you already know" if tricks else "would you try first"
        hook = {"kind": "hook", "title": "Do you know these?" if tricks else "Which would you try?",
                "say": f"Quick question. Which of these {many} {ask}?"}
        if not tricks:
            outro.update(title="Your pick?", say="So, which one is it? Comment your pick, or LINK, to get the links.")
    else:
        hook = {"kind": "hook", "title": f"{n} {words['short']}", "say": f"Save this one. {many}, straight to the point."}
    extra = [] if tricks else [{"kind": "tip", "title": tip[0], "body": tip[1], "label": "DEV TIP",
                                "say": "Today's tip. " + tip[1]}]
    return [hook] + scenes + extra + [outro]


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


def preview_image(url):
    """The project's share card. Returns None if it cannot be loaded."""
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGB").resize((1200, 600))
    except Exception as e:
        print("No preview image at", url, e)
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


@functools.lru_cache(maxsize=None)
def sky(i):
    """Night-to-dawn gradient with a moon, one mood per scene."""
    top, bottom = [((14, 16, 48), (70, 40, 120)), ((8, 30, 60), (20, 110, 130)), ((40, 14, 62), (150, 50, 110)),
                   ((10, 24, 52), (60, 80, 170)), ((46, 22, 40), (190, 90, 70)), ((16, 16, 52), (100, 50, 150))][i % 6]
    img = styles.gradient(top, bottom).copy()
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((760, 1060, 1010, 1310), fill=(255, 240, 200, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(40))
    img.paste(glow, (0, 0), glow)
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


def outlined(d, xy, text, f, fill, stroke=7, anchor=None, edge=(16, 16, 36)):
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=edge, anchor=anchor)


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


def captions(d, say, t, speech, style, accent):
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
        outlined(d, (x, yy), word, f, (16, 16, 36) if active else style["ink"], 0 if active else 8, edge=style["edge"])


def draw_scene(scene, visual, i, last, t, mouth, style, accent):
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
        text = f"{scene['icon']} {count:,}" + (f"   {scene['lang']}" if scene["lang"] else "")
        pill(d, W / 2, 728 + int(50 * (1 - back((t - 0.9) / 0.5))), text, font(42), (28, 34, 60, 255), (255, 214, 90))

    title = f"{scene['badge']}  {scene['title']}" if "badge" in scene else scene["title"]
    words, f, _ = layout(title, 80, True, 960, 1)
    for n, (word, x, y, _) in enumerate(words):
        k = back((t - 0.1 - n * 0.09) / 0.4) if t > 0.1 + n * 0.09 else 0
        if k:
            outlined(d, (x, 805 + y + (1 - k) * 70), word, f, style["ink"], 9, edge=style["edge"])

    captions(d, scene["say"], t - 0.3, speech, style, accent)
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
    side = style["host"]
    x = {"left": 30, "center": (W - wide) / 2, "right": W - wide - 30}[side]
    hover = 45 + 30 * math.sin(t * 2) if style["floating"] else 0
    if walking:
        x = -wide + (x + wide) * ease(t / 1.3)
    shadow = 130 - jump * 0.4
    if not style["floating"]:
        d.ellipse((x + wide / 2 - shadow, 1750, x + wide / 2 + shadow, 1790), fill=(0, 0, 0, 110))
    bot_img = host.robot(t, gesture, previous, ease((t - at) / 0.3), mouth, accent,
                         walking=walking, look=0.6 * math.sin(t * 0.9), happy=gesture == "cheer")
    bot_img = bot_img.resize((wide, tall), Image.LANCZOS)
    layer.alpha_composite(bot_img, (max(int(x), 0), int(1778 - 760 * size - jump - hover)), (max(int(-x), 0), 0))
    buddy = host.drone(t, accent)
    bx = (110 if side != "left" else 960) + 45 * math.sin(t * 1.3 + i)
    by = 1360 + 60 * math.sin(t * 2.1)
    layer.alpha_composite(buddy, (int(bx - 60), int(by)))
    return layer


def move(frame, previous, kind, i, t, dur, accent):
    """How one scene gives way to the next, different in each style."""
    z = 1 + 0.025 * (t / dur) + (0.10 if kind == "flash" else 0.35 if kind == "zoom" else 0) * (1 - ease(t / 0.45))
    cw, ch = W / z, H / z
    frame = frame.resize((W, H), Image.BILINEAR, box=((W - cw) / 2, (H - ch) / 2, (W + cw) / 2, (H + ch) / 2))
    if not i or previous is None:
        return frame
    if kind == "flash" and t < 0.12:
        frame = Image.blend(frame, Image.new("RGB", (W, H), (255, 255, 255)), 0.55 * (1 - t / 0.12))
    elif kind == "glitch" and t < 0.3:
        rng = random.Random(int(t * FPS) + i)
        for _ in range(14):
            y, h = rng.randrange(0, H - 90), rng.randrange(20, 90)
            frame.paste(frame.crop((0, y, W, y + h)), (int(rng.randint(-160, 160) * (1 - t / 0.3)), y))
    elif kind == "slide" and t < 0.4:
        out = previous.copy()
        out.paste(frame, (0, int(H * (1 - ease(t / 0.4)))))
        return out
    elif kind == "wipe" and t < 0.4:
        x = int(W * ease(t / 0.4))
        out = previous.copy()
        out.paste(frame.crop((0, 0, x, H)), (0, 0))
        ImageDraw.Draw(out).rectangle((x - 30, 0, x, H), fill=accent)
        return out
    return frame


def render(scenes, out, visuals, style):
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
    voice = sound.mix(voices, starts, effects, total, OUT / "audio.wav", style["bpm"], style["key"])
    hop = sound.RATE // FPS
    loud = np.array([np.sqrt(np.mean(voice[n:n + hop] ** 2)) for n in range(0, len(voice), hop)])
    loud = np.clip(loud / max(np.percentile(loud, 95), 1e-6), 0, 1)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(OUT / "audio.wav"),
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-shortest", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    count, frame_no, done, last_frame = len(scenes), 0, 0.0, None
    for i, (scene, visual) in enumerate(zip(scenes, visuals)):
        accent, dur = style["accents"][i % len(style["accents"])], scene["dur"]
        previous = last_frame
        for n in range(round(dur * FPS)):
            t = n / FPS
            frame = (style["back"] or backdrop)(i, done + t, accent)
            mouth = float(loud[min(frame_no, len(loud) - 1)])
            layer = draw_scene(scene, visual, i, count - 1, t, mouth, style, accent)
            frame.paste(layer, (0, 0), layer)
            if style["front"]:
                style["front"](frame, done + t, accent)
            frame = move(frame, previous, style["transition"], i, t, dur, accent)
            last_frame = frame.copy()
            d = ImageDraw.Draw(frame)
            seg = (W - 100 - 10 * (count - 1)) / count
            for s in range(count):
                x = 50 + s * (seg + 10)
                d.rounded_rectangle((x, 150, x + seg, 162), 6, fill=(130, 136, 165))
                part = 1 if s < i else (t / dur if s == i else 0)
                if part * seg > 12:
                    d.rounded_rectangle((x, 150, x + seg * part, 162), 6, fill=accent)
            d.text((W / 2, 197), HANDLE, font=font(34), fill=style["ink"], anchor="mm")
            proc.stdin.write(frame.tobytes())
            frame_no += 1
        done += dur
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")


def build_visuals(scenes):
    visuals = []
    for scene in scenes:
        if scene["kind"] == "hook":
            visuals.append((None, ["$ whats-new --today", "searching...", "found some to show you"]))
        elif scene["kind"] == "repo" and scene["repo"]["url"]:
            r = scene["repo"]
            owner, name = r["full"].split("/", 1)
            code = [f"$ open {owner}/", f"    {name[:36]}", f"{r['icon']} {r['count']:,}"]
            visuals.append((preview_image(r["picture"]), code))
        elif scene["kind"] in ("repo", "tip"):
            visuals.append((None, ["# coding trick", f"$ {scene['title']}"[:40], "saved to your toolbox"]))
        elif scene["title"] == "Links below":
            visuals.append((None, ["$ cat description", "links are all there", "see you tomorrow"]))
        elif scene["title"] == "Follow for more":
            visuals.append((None, ["> follow", "new video every day", "see you tomorrow"]))
        else:
            visuals.append((None, ["> add a comment...", "> LINK", "links sent to your DMs!"]))
    return visuals


def check(response):
    body = response.json()
    if not response.ok or "error" in body:
        raise RuntimeError(f"Instagram error {response.status_code}: {body}")
    return body


def youtube_scenes(scenes, topic):
    """The same video with an ending that fits YouTube, where there are no automatic messages."""
    if topic == "tricks":
        outro = {"kind": "outro", "title": "Follow for more", "body": "",
                 "say": "Which one was new to you? Tell me in the comments, and subscribe for more."}
    else:
        outro = {"kind": "outro", "title": "Links below", "body": "Subscribe for a new video every day",
                 "say": "The links are in the description. Subscribe, so you do not miss tomorrow's video."}
    return [dict(sc) for sc in scenes[:-1]] + [outro]


def youtube_text(shown, topic):
    """Title and description. YouTube allows 100 characters in a title and no angle brackets."""
    noun = TOPICS[topic]["noun"]
    title = f"{len(shown)} {noun}: " + ", ".join(r["name"] for r in shown)
    if len(title) > 100:
        title = title[:100].rsplit(",", 1)[0]
    lines = [f"{n}. {r['name']}\n{r['url'] or r['desc']}" for n, r in enumerate(shown, 1)]
    text = f"{len(shown)} {noun}\n\n" + "\n\n".join(lines)
    if topic != "tricks":
        text += "\n\nCheck a project before you run it."
    return tuple(re.sub(r"[<>]", "", s) for s in (title, text))


def hand_to_youtube(video, title, description, branch):
    """Leaves the video and its text on a branch, where the Zapier workflow picks them up."""
    repo, auth = os.environ["GITHUB_REPOSITORY"], {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}
    git = f"https://api.github.com/repos/{repo}/git"

    def send(method, path, body):
        r = requests.request(method, f"{git}/{path}", headers=auth, json=body, timeout=300)
        r.raise_for_status()
        return r.json()

    def blob(data):
        body = {"content": base64.b64encode(data).decode(), "encoding": "base64"}
        return {"mode": "100644", "type": "blob", "sha": send("POST", "blobs", body)["sha"]}

    film = {"path": "youtube.mp4", **blob(video.read_bytes())}
    tree = send("POST", "trees", {"tree": [film]})["sha"]
    first = send("POST", "commits", {"message": "Video for YouTube", "tree": tree, "parents": []})["sha"]
    meta = {"date": dt.date.today().isoformat(), "title": title, "description": description,
            "video": f"https://raw.githubusercontent.com/{repo}/{first}/youtube.mp4"}
    tree = send("POST", "trees", {"tree": [film, {"path": "youtube.json", **blob(json.dumps(meta).encode())}]})["sha"]
    head = send("POST", "commits", {"message": "Text for YouTube", "tree": tree, "parents": [first]})["sha"]
    if requests.get(f"{git}/ref/heads/{branch}", headers=auth, timeout=30).ok:
        send("PATCH", f"refs/heads/{branch}", {"sha": head, "force": True})
    else:
        send("POST", "refs", {"ref": f"refs/heads/{branch}", "sha": head})


def make_youtube(scenes, shown, topic, style, branch):
    """A problem here must not disturb Instagram, so it is reported and nothing else."""
    if not os.getenv("GITHUB_REPOSITORY"):
        return
    try:
        styles.TICKER = "LINKS IN THE DESCRIPTION"
        cut = youtube_scenes(scenes, topic)
        video = OUT / "youtube.mp4"
        render(cut, video, build_visuals(cut), style)
        hand_to_youtube(video, *youtube_text(shown, topic), branch)
        print("YouTube video is ready on branch", branch)
    except Exception as e:
        print("Could not prepare the YouTube video:", e)


def upload(video, caption):
    """Sends the video to Instagram and waits until it is ready. Nothing is public yet."""
    user, token = os.environ["IG_USER_ID"], os.environ["IG_TOKEN"]
    auth = {"Authorization": f"Bearer {token}"}
    data = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
            "thumb_offset": 1800,                                    # cover picture: the hook, fully shown
            "is_ai_generated": "true"}                               # Instagram's own label for the AI voice
    box = check(requests.post(f"{API}/{user}/media", headers=auth, timeout=60, data=data))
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


def upload_with_retry(video, caption, tries=3):
    """Instagram sometimes fails to process a good file. Nothing is public yet, so trying again is safe."""
    for n in range(1, tries + 1):
        try:
            return upload(video, caption)
        except (RuntimeError, requests.RequestException) as e:
            if n == tries:
                diagnose()
                raise
            print(f"Upload attempt {n} failed, trying again:", e)
            time.sleep(60)


def publish(video, caption):
    user, auth = os.environ["IG_USER_ID"], {"Authorization": f"Bearer {os.environ['IG_TOKEN']}"}
    box = upload_with_retry(video, caption)
    return check(requests.post(f"{API}/{user}/media_publish", headers=auth, timeout=60,
                               data={"creation_id": box}))["id"]


def write_links(history):
    """One permanent page listing the projects from every posted Reel, newest first."""
    lines = [f"# Links from {HANDLE}", "", "Projects and models shown in the Reels. Check them before you run them."]
    days = {}
    for entry in reversed(history):                              # newest first, one heading per day
        urls = entry.get("urls")
        if urls is None:                                          # entries from before topics
            urls = ["https://github.com/" + name for name in entry["repos"]]
        if urls:
            days.setdefault(entry["date"], []).extend(urls)
    for day, urls in days.items():
        lines += ["", f"## {day}", ""] + [f"- [{url.split('.com/')[-1].split('.co/')[-1]}]({url})" for url in urls]
    LINKS.write_text("\n".join(lines) + "\n")


def diagnose():
    """Explains why Instagram refuses the account. Prints only yes/no answers and permission names."""
    token, user = os.getenv("IG_TOKEN"), os.getenv("IG_USER_ID")
    if not token or not user:
        return
    auth = {"Authorization": f"Bearer {token}"}

    def get(path, **params):
        return requests.get(f"{API}/{path}", headers=auth, params=params, timeout=30).json()

    def why(body):
        e = body.get("error")
        return "yes" if not e else f"no (code {e.get('code')}, subcode {e.get('error_subcode')})"

    try:
        print("Check: account readable:", why(get(user, fields="username")))
        info = get("debug_token", input_token=token).get("data", {})
        print("Check: key valid:", info.get("is_valid"), "| permissions:", ", ".join(info.get("scopes", [])))
        for g in info.get("granular_scopes", []):
            ids = g.get("target_ids")
            print("Check:", g.get("scope"), "covers", "everything" if ids is None else
                  f"{len(ids)} item(s), includes this account: {user in ids}")
        pages = get("me/accounts", fields="instagram_business_account")
        data = pages.get("data", [])
        print("Check: pages visible:", len(data), why(pages), "| this account linked to one:",
              any((p.get("instagram_business_account") or {}).get("id") == user for p in data))
        for n, p in enumerate(data, 1):
            linked = get(p["id"], fields="instagram_business_account{username},connected_instagram_account{username}")
            for field in ("instagram_business_account", "connected_instagram_account"):
                ig = linked.get(field)
                print(f"Check: page {n} {field}:", "none" if not ig else
                      f"present, is {HANDLE}: {'@' + str(ig.get('username')) == HANDLE}, same ID: {ig.get('id') == user}")
    except Exception as e:
        print("Check failed:", type(e).__name__)


def token_life():
    """Says in the log how long the Instagram key still works. Never prints the key."""
    token = os.getenv("IG_TOKEN")
    if not token:
        return
    try:
        data = requests.get(f"{API}/debug_token", timeout=30, params={"input_token": token},
                            headers={"Authorization": f"Bearer {token}"}).json()["data"]
        for label, field in (("key", "expires_at"), ("data access", "data_access_expires_at")):
            stamp = data.get(field)
            print(f"Instagram {label} expires:", dt.date.fromtimestamp(stamp) if stamp else
                  "never" if stamp == 0 else "not reported")
    except Exception as e:
        print("Could not check the Instagram key:", type(e).__name__)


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
    day = dt.date.today().toordinal() + int(os.getenv("DAY_SHIFT", "0"))     # picks today's topic and look
    topic = os.getenv("TOPIC") or list(TOPICS)[day % len(TOPICS)]
    seen = {name for h in history for name in h["repos"]}
    try:
        items = TOPICS[topic]["find"](seen)
    except Exception as e:
        print(f"Could not get {topic}:", e)
        items = []
    if len(items) < 2:                                            # a thin day: show repos instead
        topic, items = "repos", find_repos(seen)
    if not items:
        print("No suitable new projects today. Nothing posted.")
        return
    tip = TIPS[day % len(TIPS)]
    style = styles.STYLES[day % len(styles.STYLES)]
    form = FORMATS[(day + day // 4) % len(FORMATS)]
    print(f"Topic: {topic}, style: {style['name']}, format: {form}, voice: {sound.VOICE}")
    token_life()
    scenes = build_scenes(items, tip, form, topic)
    video = OUT / "reel.mp4"
    render(scenes, video, build_visuals(scenes), style)
    durations = [sc["dur"] for sc in scenes]
    shown = [sc["repo"] for sc in scenes if sc["kind"] == "repo"]
    names = "\n".join(f"{n}. {r['name']}" for n, r in enumerate(shown, 1))
    noun = TOPICS[topic]["noun"]
    opening = {"countdown": f"Counting down {len(shown)} {noun} \U0001F447",
               "news": f"{TOPICS[topic]['news']}: {len(shown)} {noun} \U0001F5DE\uFE0F",
               "quiz": "Which one did you know? \U0001F914" if topic == "tricks" else "Which one would you try first? \U0001F914",
               "tip-first": f"{len(shown)} {noun} worth saving \U0001F4A1"}[form]
    ask = ("\U0001F4AC Tell me which one was new to you." if topic == "tricks"
           else "\U0001F4AC Follow and comment LINK to get the links in your DMs.")
    check_first = "" if topic == "tricks" else "\n\nCheck a project before you run it."
    caption = f"{opening}\n\n{names}\n\n{ask}\n\U0001F4CC Save this for later.{check_first}"
    (OUT / "caption.txt").write_text(caption)
    print(f"Made {video} ({sum(durations):.1f}s)\n{caption}")
    if args.post:
        try:
            media_id = publish(video, caption)
        except Exception:
            make_youtube(scenes, shown, topic, style, "youtube")     # YouTube still gets today's video
            raise
        history.append({"date": today, "topic": topic, "repos": [r["full"] for r in shown],
                        "urls": [r["url"] for r in shown if r["url"]]})
        HISTORY.write_text(json.dumps(history[-200:], indent=1))
        write_links(history[-200:])
        print("Posted:", media_id)
        make_youtube(scenes, shown, topic, style, "youtube")
    elif os.getenv("IG_TOKEN") and os.getenv("IG_USER_ID"):
        try:
            upload_with_retry(video, caption)         # test run: upload and check, but never publish
            print("Test only. Nothing was published.")
        finally:
            make_youtube(scenes, shown, topic, style, "youtube-test")


if __name__ == "__main__":
    main()
