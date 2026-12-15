"""Hook captions burned into the top of each edited Short.

Style follows big couple channels: one short English line near the top, white
bold text with a black outline, on screen the whole video. The text sits inside
the Shorts safe zone (below the top bar, away from the right-hand buttons).

The couple's nicknames: he is Potato 🥔, she is Egg 🥚. Pool lines lean on them.
Emoji are drawn in colour (Noto Color Emoji) next to the outlined text.

Who picks the text (2026-12): the couple. Blind pool picks felt subtly off, so by
default the robot makes one caption-free version; captions the couple chose come
in through EDIT_CAPTIONS ("3318: line A | line B", see parse_requests) or after
"__" in the file name, one version per line. POOL / NG_POOL are suggestions to
offer them, and only used blind when config edit.auto_captions is true.

Pool rule: the robot can't see what happens in a clip, so every line must fit
any couple dance / trend clip. No lines that claim a specific event ("watch his
face", "he really said that", "when she says she's not hungry").
"""

from __future__ import annotations

import hashlib
import random
import re
from pathlib import Path

POOL = [
    # who did it better
    "Egg 🥚 vs Potato 🥔 / who did it better?",
    "Who danced better? 🥚 or 🥔",
    "Comment 🥚 or 🥔 for the better dancer",
    "Rate Potato's moves 1-10 🥔",
    "Rate Egg's moves 1-10 🥚",
    "Egg carried this one 🥚",
    "Potato carried this one 🥔",
    "Egg vs Potato: final round 🥚🥔",
    "Are Egg and Potato in sync? 🥚🥔",
    "Is Potato better than Egg at this? 🥔",
    "Egg nailed it. Potato? 🥔",
    "Egg did it first, Potato did it better? 🥔",
    "Which one are you? 🥚 or 🥔",
    # egg drags potato into trends
    "POV: Egg wants to dance, Potato doesn't 🥚🥔",
    "Egg: let's do this trend / Potato: ...fine 🥔",
    "Egg's idea. Potato's suffering 🥚🥔",
    "Egg made Potato learn this trend 🥚🥔",
    "Egg made Potato do it again 🥚🥔",
    "When Egg finds a new trend 🥚",
    "Egg can't stop doing trends 🥚",
    "Potato when Egg says \"just one video\" 🥔",
    "Egg said \"one more take\" 47 times 🥚",
    "Potato said yes to the trend this time 🥔",
    "Potato didn't want to do this... 🥔",
    "Potato secretly loves this trend 🥔",
    # potato trying
    "Potato practiced this all week 🥔",
    "Potato trying his best 🥔",
    "Potato has rhythm now?? 🥔",
    "Did Potato keep up? 🥔",
    "Potato finally nailed it 🥔",
    "Day 1 of teaching Potato to dance 🥔",
    "Teaching my Potato every trend 🥔",
    "Egg's dance partner: a potato 🥔",
    "Potato's dance teacher: an egg 🥚",
    "Hardest trend for a potato 🥔",
    "Wait for Potato's part 🥔",
    "Don't skip Potato's part 🥔",
    "Wait for Egg's part 🥚",
    "Watch Potato till the end 🥔",
    "Watch Egg till the end 🥚",
    # the couple
    "POV: an egg and a potato fell in love 🥚🥔",
    "POV: you're dating a potato 🥔",
    "An egg and a potato doing trends 🥚🥔",
    "Just an egg and her potato 🥚🥔",
    "Me 🥚 and my potato 🥔",
    "Egg 🥚 + Potato 🥔 = this",
    "Egg and Potato tried the viral trend 🥚🥔",
    "Egg and Potato vs this trend",
    "Couple trend: Egg and Potato edition 🥚🥔",
    "The Egg and Potato couple strikes again 🥚🥔",
    "Egg 🥚 and Potato 🥔 never miss a trend",
    "Best duo: Egg and Potato 🥚🥔",
    "Sunny side up 🥚 + hash brown 🥔",
    "Breakfast couple: Egg and Potato 🥚🥔",
    "How Egg and Potato spend weekends 🥚🥔",
    "We said we'd never do this trend... 🥚🥔",
    "Doing every viral trend with my potato 🥔",
    "Couples who dance together >>>",
    "Trend accepted 🥚🥔",
    # comment / share bait
    "Tag your potato 🥔",
    "Send this to your egg 🥚",
    "Send this to your potato 🥔",
    "Do this trend with your potato 🥔",
    "Egg or Potato? Comment who won 🥚🥔",
    "Follow for daily Egg & Potato 🥚🥔",
]

# Lines for NG / blooper versions (a dance that went wrong is kept, not cut).
NG_POOL = [
    "Wait for it... 🥔",
    "Wait for it... 🥚",
    "Potato had ONE job 🥔",
    "Egg had ONE job 🥚",
    "Egg cracked 🥚",
    "Egg cracked up 🥚",
    "Mashed potato moment 🥔",
    "Scrambled egg moment 🥚",
    "Potato... what was that? 🥔",
    "Potato forgot the moves 🥔",
    "Egg forgot the moves 🥚",
    "Egg vs Potato: blooper edition 🥚🥔",
    "Take 37 with my potato 🥔",
    "It was going so well until... 🥔",
    "We practiced this 100 times... 🥚🥔",
    "Blooper of the day 🥚🥔",
    "The version we almost deleted 🥚🥔",
    "Expectation vs reality 🥚🥔",
    "Keep watching... 🥔",
    "This was supposed to be the good take 🥚🥔",
    "Not Egg and Potato messing up again 🥚🥔",
]

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
EMOJI_NATIVE = 109  # the only size the colour bitmaps exist at; scaled after drawing

WIDTH, HEIGHT = 1080, 1920
TOP = 300          # just below the top bar (dead zone ends ~290px)
MAX_W = 860        # stays clear of the right-hand buttons
FONT_SIZE = 70
STROKE = 7

# One emoji, with any skin-tone / variation selector / ZWJ joins after it.
_EMOJI = re.compile(
    "[\U0001F000-\U0001FFFF☀-➿]"
    "(?:[\U0001F3FB-\U0001F3FF️]|‍[\U0001F000-\U0001FFFF☀-➿]️?)*"
)


def from_name(name: str) -> list[str]:
    """Caption lines written in the file name after "__", split on " | "."""
    stem = Path(name).stem
    if "__" not in stem:
        return []
    text = stem.split("__", 1)[1]
    return [t.strip() for t in text.split("|") if t.strip()]


def is_ng(name: str, ng_list: list[str] | None = None) -> bool:
    """NG if the file name has "NG" in it, or matches one of `ng_list`
    (full names or just numbers like "3314")."""
    stem = Path(name).stem.split("__", 1)[0]
    if re.search(r"(?<![A-Za-z])NG(?![A-Za-z])", stem, re.I):
        return True
    return any(x and x.lower() in stem.lower() for x in (ng_list or []))


def parse_requests(text: str) -> dict[str, list[str]]:
    """Captions the couple picked, as Claude passes them to the robot:
    "3318: line A | line B; 3320: line C" (or one clip per line).
    Returns {"3318": ["line A", "line B"], "3320": ["line C"]}."""
    out: dict[str, list[str]] = {}
    for entry in re.split(r"[;\n]+", text or ""):
        if ":" not in entry:
            continue
        key, lines = entry.split(":", 1)
        key = key.strip()
        caps = [t.strip() for t in lines.split("|") if t.strip()]
        if key and caps:
            out.setdefault(key, []).extend(caps)
    return out


def match_request(name: str, requests: dict[str, list[str]]) -> list[str]:
    """Picked captions for this file: a key matches the file name, and a number
    key ("3318") only matches as a whole number (not IMG_33180)."""
    stem = Path(name).stem.split("__", 1)[0].lower()
    for key, caps in requests.items():
        k = re.escape(key.lower())
        if re.search(rf"(?<![0-9]){k}(?![0-9])" if key.isdigit() else k, stem):
            return caps
    return []


def plan_versions(name: str, done: set[str], requests: dict[str, list[str]] | None = None,
                  auto: bool = False, variants: int = 5, ng: bool = False) -> list[tuple[str, str]]:
    """[(output file name, caption)] to make for one original; "" = no caption.

    * captions picked by the couple (request or "name__text" file name):
      one version per line, IMG_3318_c1.mp4, c2 ... never overwriting an older one
    * else auto=True: `variants` blind picks from the pool (old behaviour)
    * else one clean version, IMG_3318_clean.mp4

    Returns [] when there is nothing new to make (clean/auto versions already done)."""
    base = Path(name).stem.split("__", 1)[0].strip()
    chosen = match_request(name, requests or {}) or from_name(name)
    if chosen:
        out, n = [], 1
        for text in chosen:
            while f"{base}_c{n}.mp4" in done:
                n += 1
            out.append((f"{base}_c{n}.mp4", text))
            n += 1
        return out
    if auto:
        tag = "_NG" if ng and not is_ng(base) else ""
        names = [f"{base}{tag}_{i}.mp4" for i in range(1, max(1, variants) + 1)]
        if names[-1] in done:
            return []
        return list(zip(names, pick(name, len(names), NG_POOL if ng else POOL)))
    clean = f"{base}_clean.mp4"
    return [] if clean in done else [(clean, "")]


def pick(name: str, count: int, pool: list[str] = POOL) -> list[str]:
    """`count` captions for one original: from the file name, else from the pool.

    Pool picks are a shuffle seeded by the original's name, so the same file
    always gets the same lines and different originals get different sets."""
    own = from_name(name)
    if own:
        return [own[i % len(own)] for i in range(count)]
    base = Path(name).stem.split("__", 1)[0]
    seed = int(hashlib.sha1(base.encode()).hexdigest(), 16)
    order = random.Random(seed).sample(pool, len(pool))
    return [order[i % len(order)] for i in range(count)]


# ---- drawing -------------------------------------------------------------

def _font(size: int):
    from PIL import ImageFont

    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


_emoji_cache: dict[tuple[str, int], object] = {}


def _emoji_img(e: str, size: int):
    """Colour emoji as an RGBA image `size` px tall, or None if it can't be drawn."""
    key = (e, size)
    if key in _emoji_cache:
        return _emoji_cache[key]
    img = None
    if Path(EMOJI_FONT).exists():
        from PIL import Image, ImageDraw, ImageFont

        font = ImageFont.truetype(EMOJI_FONT, EMOJI_NATIVE)
        canvas = Image.new("RGBA", (EMOJI_NATIVE * 3, EMOJI_NATIVE * 2), (0, 0, 0, 0))
        ImageDraw.Draw(canvas).text((10, 10), e, font=font, embedded_color=True)
        box = canvas.getbbox()
        if box:
            g = canvas.crop(box)
            g = g.resize((max(1, round(g.width * size / g.height)), size), Image.LANCZOS)
            img = _outlined(g, max(2, size // 18))
    _emoji_cache[key] = img
    return img


def _outlined(g, pad: int):
    """Emoji with a black rim, like the text's outline, so a pale egg stays visible."""
    from PIL import Image, ImageFilter

    big = Image.new("RGBA", (g.width + 2 * pad, g.height + 2 * pad), (0, 0, 0, 0))
    big.paste(g, (pad, pad))
    rim = big.getchannel("A").point(lambda a: 255 if a > 40 else 0)
    rim = rim.filter(ImageFilter.MaxFilter(2 * pad + 1))
    out = Image.new("RGBA", big.size, (0, 0, 0, 0))
    out.paste((0, 0, 0, 255), (0, 0), rim)
    out.alpha_composite(big)
    return out


def _runs(text: str) -> list[tuple[str, bool]]:
    """Split into (piece, is_emoji) runs."""
    out, pos = [], 0
    for m in _EMOJI.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], False))
        out.append((m.group(), True))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], False))
    return out


def _can_draw_emoji() -> bool:
    return _emoji_img("🥚", 40) is not None


def _emoji_size(font_size: int) -> int:
    return round(font_size * 1.05)


def _width(draw, text: str, font, size: int) -> float:
    w = 0.0
    for piece, emo in _runs(text):
        if emo:
            img = _emoji_img(piece, _emoji_size(size))
            w += (img.width if img else 0) + size * 0.06
        else:
            w += draw.textlength(piece, font=font)
    return w


def _wrap(draw, text: str, font, size: int, max_w: int) -> list[str]:
    lines: list[str] = []
    for para in text.split(" / "):  # " / " forces a line break
        words, cur = para.split(), ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if _width(draw, trial, font, size) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def _balanced(draw, text: str, font, size: int, max_w: int) -> list[str]:
    """Same number of lines as a greedy wrap, but evenly filled (no lone last word)."""
    lines = _wrap(draw, text, font, size, max_w)
    lo, hi = max_w // 3, max_w
    while lo < hi:
        mid = (lo + hi) // 2
        if len(_wrap(draw, text, font, size, mid)) <= len(lines):
            hi = mid
        else:
            lo = mid + 1
    return _wrap(draw, text, font, size, lo)


def clean(text: str) -> str:
    """Text as it will be drawn: emoji dropped if the colour emoji font is missing."""
    if not _can_draw_emoji():
        text = _EMOJI.sub("", text)
    return re.sub(r"[ \t]+", " ", text.replace("️", "")).strip()


def make_png(text: str, path: Path) -> Path:
    """Full-frame transparent PNG with the caption at the top, ready to overlay."""
    from PIL import Image, ImageDraw

    text = clean(text)
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    size = FONT_SIZE
    font = _font(size)
    lines = _balanced(draw, text, font, size, MAX_W)
    while len(lines) > 3 and size > 48:  # long text: shrink a little rather than run long
        size -= 4
        font = _font(size)
        lines = _balanced(draw, text, font, size, MAX_W)
    esize = _emoji_size(size)
    asc, desc = font.getmetrics()
    y = TOP
    for line in lines:
        x = (WIDTH - _width(draw, line, font, size)) / 2
        for piece, emo in _runs(line):
            if emo:
                e = _emoji_img(piece, esize)
                if e is not None:
                    # centre the emoji on the text's cap height
                    ey = int(y + asc * 0.62 - e.height / 2) + STROKE // 2
                    img.alpha_composite(e, (int(x), max(0, ey)))
                    x += e.width + size * 0.06
            else:
                draw.text((x, y), piece, font=font, fill="white",
                          stroke_width=STROKE, stroke_fill="black")
                x += draw.textlength(piece, font=font)
        y += int(size * 1.25)
    img.save(path)
    return path
