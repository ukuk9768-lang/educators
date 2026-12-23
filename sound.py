"""Voice (Kokoro), music and sound effects, mixed into one stereo track."""
import math, os, subprocess, wave
from pathlib import Path

import numpy as np

RATE = 48000
VOICE = os.getenv("VOICE", "am_puck")
MODELS = Path(os.getenv("MODELS", "models"))
_engine = None


def speak(text):
    """Returns the narration as 48 kHz mono floats."""
    global _engine
    if _engine is None:
        from kokoro_onnx import Kokoro
        _engine = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
    audio, rate = _engine.create(text, voice=VOICE, speed=1.0, lang="en-us")
    n = int(len(audio) * RATE / rate)
    out = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
    return out / max(np.abs(out).max(), 1e-6) * 0.89


def tone(freq, secs):
    return 2 * np.pi * freq * np.arange(int(secs * RATE)) / RATE


def hz(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def add(track, at, sound, pan=0.0, gain=1.0):
    i = int(at * RATE)
    if i >= len(track):
        return
    sound = sound[:len(track) - i] * gain
    track[i:i + len(sound), 0] += sound * min(1, 1 - pan)
    track[i:i + len(sound), 1] += sound * min(1, 1 + pan)


def music(seconds):
    """An upbeat loop written here note by note, so there are no music rights to worry about."""
    bpm, rng = 112, np.random.default_rng(3)
    beat = 60 / bpm
    chords = [(57, 60, 64, 67), (53, 57, 60, 64), (48, 52, 55, 59), (55, 59, 62, 64)]
    tr = np.zeros((int((seconds + 2) * RATE), 2), np.float32)
    t = tone(1, 0.35) / (2 * np.pi)
    kick = np.sin(2 * np.pi * (48 * t + 3.2 * (1 - np.exp(-t * 28)))) * np.exp(-t * 11)
    t2 = tone(1, 0.18) / (2 * np.pi)
    clap = np.diff(rng.uniform(-1, 1, len(t2) + 1)) * np.exp(-t2 * 30) * 0.6
    hat = np.diff(rng.uniform(-1, 1, int(0.05 * RATE) + 2), n=2) * np.exp(-np.arange(int(0.05 * RATE)) / 500) * 0.3
    bar = beat * 4
    for b in range(int(seconds / bar) + 1):
        start, chord = b * bar, chords[b % 4]
        n = int(bar * RATE)
        env = np.minimum(1, np.minimum(np.arange(n) / (0.12 * RATE), (n - np.arange(n)) / (0.2 * RATE)))
        for side, detune in ((-0.6, 0.997), (0.6, 1.003)):
            pad = sum(np.sin(tone(hz(m) * detune, bar)[:n]) + 0.25 * np.sin(2 * tone(hz(m) * detune, bar)[:n])
                      for m in chord) / 5
            pump = 0.3 + 0.7 * np.minimum(1, (np.arange(n) / RATE % beat) / (beat * 0.6))
            add(tr, start, pad * env * pump, side, 0.22)
        for i in range(4):
            add(tr, start + i * beat, kick, 0, 0.55)
            if i % 2:
                add(tr, start + i * beat, clap, 0.1, 0.35)
            add(tr, start + (i + 0.5) * beat, hat, -0.3, 0.55)
            for q in (0.25, 0.75):
                add(tr, start + (i + q) * beat, hat, 0.4, 0.25)
            t3 = tone(hz(chord[0] - 12), beat * 0.45)
            add(tr, start + (i + 0.5) * beat, (np.sin(t3) + 0.3 * np.sin(2 * t3)) * np.exp(-t3 / t3[-1] * 2.5), 0, 0.32)
        for i, step in enumerate([0, 2, 1, 3, 2, 1, 3, 2]):
            t4 = tone(hz(chord[step] + 12), 0.3)
            note = (np.sin(t4) + 0.4 * np.sin(3 * t4) / 3) * np.exp(-np.arange(len(t4)) / RATE * 11)
            at, pan = start + i * beat / 2, 0.5 if i % 2 else -0.5
            add(tr, at, note, pan, 0.16)
            add(tr, at + beat * 0.75, note, -pan, 0.06)      # echo
    return tr[:int(seconds * RATE)]


def whoosh():
    n = int(0.4 * RATE)
    noise = np.random.default_rng(7).uniform(-1, 1, n)
    k = np.linspace(0, 1, n)
    smooth = np.convolve(noise, np.ones(24) / 24, "same")
    return (smooth * (1 - k) * 2 + noise * k * 0.25) * np.sin(math.pi * k) ** 2


def pop():
    t = tone(1, 0.12) / (2 * np.pi)
    return np.sin(2 * np.pi * (500 * t + 2600 * t * t)) * np.exp(-t * 30)


def sparkle():
    out = np.zeros(int(0.8 * RATE))
    for i, m in enumerate([84, 88, 91, 96]):
        t = tone(hz(m), 0.45)
        s = np.sin(t) * np.exp(-np.arange(len(t)) / RATE * 9)
        j = int(i * 0.07 * RATE)
        out[j:j + len(s)] += s * 0.5
    return out


def boom():
    t = tone(1, 0.6) / (2 * np.pi)
    return np.sin(2 * np.pi * (38 * t + 2.5 * (1 - np.exp(-t * 18)))) * np.exp(-t * 6)


def riser():
    n = int(0.7 * RATE)
    noise = np.diff(np.random.default_rng(9).uniform(-1, 1, n + 1))
    k = np.linspace(0, 1, n)
    return (noise * 0.6 + 0.3 * np.sin(2 * np.pi * np.cumsum(300 + 1500 * k * k) / RATE)) * k ** 2


def typing():
    """Keyboard clicks while the code window types."""
    rng = np.random.default_rng(12)
    out = np.zeros(int(1.3 * RATE))
    click = np.diff(rng.uniform(-1, 1, 481)) * np.exp(-np.arange(480) / 70)
    at = 0.0
    while at < 1.25:
        i = int(at * RATE)
        out[i:i + 480] += click * rng.uniform(0.5, 1.0)
        at += rng.uniform(0.055, 0.12)
    return out


def beep():
    """A short two-note digital chirp."""
    notes = [np.sign(np.sin(tone(f, 0.07))) * 0.35 * np.hanning(int(0.07 * RATE)) for f in (988, 1480)]
    return np.concatenate(notes)


def backing(seconds):
    """music.mp3 from the repository if there is one (use only music you may use), else the built-in beat."""
    if not Path("music.mp3").exists():
        return music(seconds)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-i", "music.mp3", "-t", str(seconds),
                          "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def mix(voices, starts, effects, total, out, clean_out):
    """voices/starts: narration and when each begins. effects: (time, name, gain)."""
    n = int(total * RATE)
    voice = np.zeros(n, np.float32)
    for v, s in zip(voices, starts):
        i = int(s * RATE)
        voice[i:i + len(v)] += v[:n - i]
    # lower the music while the voice is speaking
    hop = 480
    level = np.array([np.abs(voice[i:i + hop]).max() for i in range(0, n, hop)])
    talking = np.convolve((level > 0.04).astype(float), np.ones(30) / 30, "same")
    duck = np.repeat(0.80 - 0.44 * np.clip(talking * 1.6, 0, 1), hop)[:n]
    track = backing(total)[:n] * duck[:, None]
    track += voice[:, None]
    bare = np.repeat(voice[:, None], 2, axis=1)                 # voice and effects only
    bank = {"whoosh": whoosh(), "pop": pop(), "sparkle": sparkle(), "boom": boom(), "riser": riser(), "typing": typing(), "beep": beep()}
    for at, name, gain in effects:
        add(track, at, bank[name], 0, gain)
        add(bare, at, bank[name], 0, gain)
    fade = int(0.8 * RATE)
    for data, path in ((track, out), (bare, clean_out)):
        data[-fade:] *= np.linspace(1, 0, fade)[:, None]
        with wave.open(str(path), "wb") as w:                  # tanh: soft limit, no harsh clipping
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(RATE)
            w.writeframes((np.tanh(data) * 32767).astype(np.int16).tobytes())
    return voice
