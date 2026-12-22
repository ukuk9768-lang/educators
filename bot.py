"""Daily dev Reel: find repos, narrate, animate, post. Run with --post to publish."""
import argparse, array, datetime as dt, functools, io, json, math, os, random, re, subprocess, sys, time, wave
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
VOICE = os.getenv("VOICE", "en_US-ljspeech-medium")
API = "https://graph.facebook.com/" + os.getenv("GRAPH_VERSION", "v25.0")
HANDLE = "@educators_.files"
OUT, HISTORY = Path("out"), Path("history.json")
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
    scenes = [{"title": "Today on GitHub", "body": f"{len(repos)} new repos developers are starring right now",
               "say": f"Here are {len(repos)} new GitHub repos getting attention."}]
    for i, r in enumerate(repos, 1):
        spoken = re.sub(r"[-_]", " ", r["name"])
        scenes.append({"title": r["name"], "body": r["desc"], "rank": i, "stars": r["stars"], "lang": r["lang"],
                       "say": f"Number {i}. {spoken}. The project describes itself as: {r['desc'].rstrip('.')}."})
    scenes.append({"title": tip[0], "body": tip[1], "label": "DEV TIP", "say": "Today's tip. " + tip[1]})
    scenes.append({"title": "Follow for more", "body": "New developer finds every day " + HANDLE,
                   "say": "Follow for daily developer finds."})
    return scenes


def speak(text, path):
    subprocess.run([sys.executable, "-m", "piper", "-m", VOICE, "-f", str(path), "--", text], check=True)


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


def make_music(path, seconds, rate=48000):
    """A soft chord loop made by the program itself, so there are no music rights to worry about."""
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66), (164.81, 207.65, 246.94)]
    loop = array.array("h")
    for chord in chords:
        for n in range(rate * 2):
            t = n / rate
            pad = sum(math.sin(2 * math.pi * f * t) for f in chord) / 3 * min(t * 4, 1, (2 - t) * 4)
            beat = t % 0.5
            pluck = math.sin(2 * math.pi * chord[int(t * 4) % 3] * 2 * t) * math.exp(-((t % 0.25) * 18))
            kick = math.sin(2 * math.pi * 55 * beat) * math.exp(-beat * 22)
            loop.append(int(9000 * (0.55 * pad + 0.3 * pluck + 0.6 * kick)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        data = loop.tobytes()
        w.writeframes(data * (int(seconds / 8) + 1))


ACCENTS = [(88, 166, 255), (188, 130, 255), (63, 210, 120), (255, 166, 77), (255, 110, 150), (80, 220, 220)]


def background(t, accent):
    bg = Image.new("RGB", (135, 240), (10, 13, 20))
    d = ImageDraw.Draw(bg, "RGBA")
    for i, colour in enumerate([accent + (85,), (120, 90, 255, 55), accent + (45,)]):
        x = 68 + 55 * math.sin(t * 0.35 + i * 2.1)
        y = 120 + 90 * math.cos(t * 0.27 + i * 1.7)
        r = 40 + 8 * math.sin(t * 0.8 + i)
        d.ellipse((x - r, y - r, x + r, y + r), fill=colour)
    big = bg.filter(ImageFilter.GaussianBlur(9)).resize((W, H), Image.BICUBIC)
    g = ImageDraw.Draw(big, "RGBA")
    shift = int(t * 30) % 120
    for x in range(0, W + 1, 120):
        g.line((x, 0, x, H), fill=(255, 255, 255, 9), width=2)
    for y in range(shift, H, 120):
        g.line((0, y, W, y), fill=(255, 255, 255, 9), width=2)
    return big


def draw_scene(scene, visual, t, dur, accent):
    """All foreground layers of one scene at time t."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    picture, code = visual

    # visual card: pops in, then floats
    card = zoomed(picture, t / dur) if picture else window(code, t, 490)
    scale = 0.7 + 0.3 * back(t / 0.55)
    card = card.resize((int(card.width * scale), int(card.height * scale)), Image.BILINEAR)
    cy = 545 + int(9 * math.sin(t * 1.8))
    layer.alpha_composite(card, ((W - card.width) // 2, cy - card.height // 2))

    label = f"REPO #{scene['rank']}" if "rank" in scene else scene.get("label")
    if label:
        pill(d, W / 2, 860 - int(30 * (1 - ease(t / 0.4))), label, font(38), accent + (255,), (10, 13, 20))

    # title: words rise one after another
    words, f, height = layout(scene["title"], 82, True, 900, 2)
    for n, (word, x, y, _) in enumerate(words):
        k = ease((t - 0.1 - n * 0.09) / 0.45)
        if k > 0:
            d.text((x, 925 + y + (1 - k) * 60), word, font=f, fill=(255, 255, 255, int(255 * k)))

    # caption: appears word by word, the word being read is highlighted
    top = 925 + height + 40
    words, f, body_height = layout(scene["body"], 52, False, 880, 5)
    weights = [len(w[0]) + 2 for w in words]
    pos, speaking = 0.0, max(dur - 1.0, 0.5)
    for (word, x, y, width), weight in zip(words, weights):
        start = 0.35 + speaking * pos / sum(weights)
        end = 0.35 + speaking * (pos + weight) / sum(weights)
        pos += weight
        k = ease((t - start + 0.15) / 0.25)
        if k <= 0:
            continue
        active = start <= t < end
        if active:
            d.rounded_rectangle((x - 10, top + y - 6, x + width + 10, top + y + f.size + 14), 14, fill=accent + (255,))
        ink = (10, 13, 20, 255) if active else (230, 237, 243, int(255 * k))
        d.text((x, top + y + (1 - k) * 18), word, font=f, fill=ink)

    if "stars" in scene and t > 0.6:
        count = int(scene["stars"] * ease((t - 0.6) / 1.4))
        text = f"\u2605 {count:,}" + (f"   {scene['lang']}" if scene["lang"] else "")
        y = top + body_height + 75 + int(60 * (1 - back((t - 0.6) / 0.5)))
        pill(d, W / 2, y, text, font(42), (28, 34, 46, 240), (255, 214, 90))
    return layer


def render(scenes, durations, audio, out, visuals):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(audio)]
    music = Path("music.mp3")
    if not music.exists():
        music = OUT / "music.wav"
        make_music(music, sum(durations))
    cmd += ["-stream_loop", "-1", "-i", str(music), "-filter_complex",
            "[2:a]volume=0.14[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
            "-movflags", "+faststart", "-shortest", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done, count = 0.0, len(scenes)
    for i, (scene, dur, visual) in enumerate(zip(scenes, durations, visuals)):
        accent = ACCENTS[i % len(ACCENTS)]
        for n in range(round(dur * FPS)):
            t = n / FPS
            frame = background(done + t, accent)
            layer = draw_scene(scene, visual, t, dur, accent)
            leaving = clamp((t - (dur - 0.22)) / 0.22) if i < count - 1 else 0
            entering = ease(t / 0.3) if i else 1
            offset = int(-W * leaving ** 2 + W * 0.35 * (1 - entering))
            if i and entering < 1:
                layer.putalpha(layer.getchannel("A").point(lambda v: int(v * entering)))
            frame.paste(layer, (offset, 0), layer)
            d = ImageDraw.Draw(frame)
            seg = (W - 100 - 10 * (count - 1)) / count
            for s in range(count):
                x = 50 + s * (seg + 10)
                d.rounded_rectangle((x, 150, x + seg, 162), 6, fill=(60, 68, 82))
                part = 1 if s < i else (t / dur if s == i else 0)
                if part * seg > 12:
                    d.rounded_rectangle((x, 150, x + seg * part, 162), 6, fill=accent)
            d.text((W / 2, 215), HANDLE, font=font(34), fill=(150, 160, 175), anchor="mm")
            proc.stdin.write(frame.tobytes())
        done += dur
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")


def build_visuals(repos, tip):
    visuals = [(None, ["$ gh search repos --sort stars", "searching new projects...", f"found {len(repos)} to show you"])]
    for r in repos:
        picture = preview_image(r["full"])
        owner, name = r["full"].split("/", 1)
        code = [f"$ gh repo view {owner}/", f"    {name[:36]}", f"stars: {r['stars']:,}"]
        visuals.append((picture, code))
    visuals.append((None, ["# tip of the day", f"$ {tip[0]}"[:40], "saved to your toolbox"]))
    visuals.append((None, ["$ follow " + HANDLE, "new video every day", "see you tomorrow!"]))
    return visuals


def add_whoosh(data, rate):
    """Soft swish at the start of a scene, mixed under the voice (16-bit mono)."""
    samples, noise, low = array.array("h", data), random.Random(7), 0.0
    length = min(int(rate * 0.28), len(samples))
    for n in range(length):
        k = n / length
        low += (0.05 + 0.5 * k) * (noise.uniform(-1, 1) - low)
        v = samples[n] + int(low * math.sin(math.pi * k) ** 2 * 7000)
        samples[n] = max(-32768, min(32767, v))
    return samples.tobytes()


def make_audio(scenes):
    """One narration file, each scene padded to a whole number of frames."""
    durations, chunks, params = [], [], None
    for i, scene in enumerate(scenes):
        path = OUT / f"v{i}.wav"
        speak(scene["say"], path)
        with wave.open(str(path)) as w:
            params = w.getparams()
            data = w.readframes(w.getnframes())
        rate, frame_bytes = params.framerate, params.nchannels * params.sampwidth
        secs = math.ceil((len(data) / frame_bytes / rate + 0.45) * FPS) / FPS
        data += b"\0" * (round(secs * rate) * frame_bytes - len(data))
        if i:
            data = add_whoosh(data, rate)
        durations.append(secs)
        chunks.append(data)
    audio = OUT / "voice.wav"
    with wave.open(str(audio), "wb") as w:
        w.setparams(params)
        w.writeframes(b"".join(chunks))
    return audio, durations


def check(response):
    body = response.json()
    if not response.ok or "error" in body:
        raise RuntimeError(f"Instagram error {response.status_code}: {body}")
    return body


def publish(video, caption):
    user, token = os.environ["IG_USER_ID"], os.environ["IG_TOKEN"]
    auth = {"Authorization": f"Bearer {token}"}
    box = check(requests.post(f"{API}/{user}/media", headers=auth, timeout=60,
                              data={"media_type": "REELS", "upload_type": "resumable", "caption": caption}))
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
    return check(requests.post(f"{API}/{user}/media_publish", headers=auth, timeout=60,
                               data={"creation_id": box["id"]}))["id"]


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--post", action="store_true", help="publish to Instagram")
    args = args.parse_args()
    OUT.mkdir(exist_ok=True)
    history = load_history()
    today = dt.date.today().isoformat()
    if args.post and any(h.get("date") == today for h in history):
        print("Already posted today.")
        return
    repos = find_repos({name for h in history for name in h["repos"]})
    if not repos:
        print("No suitable new repos today. Nothing posted.")
        return
    tip = TIPS[dt.date.today().toordinal() % len(TIPS)]
    scenes = build_scenes(repos, tip)
    audio, durations = make_audio(scenes)
    video = OUT / "reel.mp4"
    render(scenes, durations, audio, video, build_visuals(repos, tip))
    links = "\n".join(f"github.com/{r['full']}" for r in repos)
    caption = (f"New repos for developers ({today})\n\n{links}\n\nCheck a project before you run it. "
               "Narrated by an AI voice.\n\n#developers #github #opensource #coding #programming")
    (OUT / "caption.txt").write_text(caption)
    print(f"Made {video} ({sum(durations):.1f}s)\n{caption}")
    if args.post:
        media_id = publish(video, caption)
        history.append({"date": today, "repos": [r["full"] for r in repos]})
        HISTORY.write_text(json.dumps(history[-200:], indent=1))
        print("Posted:", media_id)


if __name__ == "__main__":
    main()
