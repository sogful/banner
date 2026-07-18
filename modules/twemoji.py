import os
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont

# renders emoji as images: twemoji svgs (rasterized via cairosvg, cached to
# disk) by default, falling back to a system color-emoji font for anything not
# in the twemoji set or if rasterizing is unavailable.

enabled = True
_twemoji_dir = "H:/Users/Admin/Downloads/twemoji"
_cache_dir = None
_system_font = "C:/Windows/Fonts/seguiemj.ttf"
_BASE = 136 # resolution emoji are rasterized/cached at, then resized per use

_mem = {} # (key, size) -> PIL image or None

def configure(twemoji_dir=None, cache_dir=None, system_font=None, on=True):
    global enabled, _twemoji_dir, _cache_dir, _system_font
    enabled = on
    if twemoji_dir:
        _twemoji_dir = twemoji_dir
    if system_font:
        _system_font = system_font
    _cache_dir = cache_dir
    if _cache_dir:
        try:
            os.makedirs(_cache_dir, exist_ok=True)
        except OSError:
            pass

def segments(text):
    # ordered list of ("text", str) and ("emoji", str) runs
    if not text or text.isascii():
        return [("text", text)]
    try:
        import emoji
        found = emoji.emoji_list(text)
    except Exception:
        return [("text", text)]
    if not found:
        return [("text", text)]
    out, i = [], 0
    for m in found:
        s, e = m["match_start"], m["match_end"]
        if s > i:
            out.append(("text", text[i:s]))
        out.append(("emoji", text[s:e]))
        i = e
    if i < len(text):
        out.append(("text", text[i:]))
    return out

def _key(s):
    return "-".join(f"{ord(c):x}" for c in s)

def _from_twemoji(emoji_str, key):
    for name in (key, key.replace("-fe0f", "")): # exact, then variation-selector stripped
        svg = os.path.join(_twemoji_dir, name + ".svg")
        if os.path.exists(svg):
            try:
                import cairosvg
                png = cairosvg.svg2png(url=svg, output_width=_BASE, output_height=_BASE)
                img = Image.open(BytesIO(png)).convert("RGBA")
                if _cache_dir:
                    try:
                        img.save(os.path.join(_cache_dir, key + ".png"))
                    except OSError:
                        pass
                return img
            except Exception:
                return None
    return None

def _from_system(emoji_str):
    try:
        f = ImageFont.truetype(_system_font, _BASE)
        img = Image.new("RGBA", (_BASE*2, _BASE*2), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((_BASE//2, _BASE//2), emoji_str, font=f, embedded_color=True)
        bb = img.getbbox()
        if not bb:
            return None
        img = img.crop(bb)
        w, h = img.size
        side = max(w, h)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.paste(img, ((side-w)//2, (side-h)//2), img)
        return sq
    except Exception:
        return None

def emoji_image(emoji_str, size):
    # returns an RGBA image of the emoji at size x size, or None
    key = _key(emoji_str)
    ck = (key, size)
    if ck in _mem:
        return _mem[ck]
    base = None
    if _cache_dir:
        p = os.path.join(_cache_dir, key + ".png")
        if os.path.exists(p):
            try:
                base = Image.open(p).convert("RGBA")
            except OSError:
                base = None
    if base is None:
        base = _from_twemoji(emoji_str, key)
    if base is None:
        base = _from_system(emoji_str)
    img = base.resize((size, size), Image.LANCZOS) if base is not None else None
    _mem[ck] = img
    return img
