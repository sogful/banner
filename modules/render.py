import re
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from modules import twemoji
from pathlib import Path

BANNER_SIZE = (900, 300) # exact size twitter needs for transparency!
WORK_SIZE = (1500, 500) # whatever the size of the existing banner image is for downscaling

WHITE = (255,255,255,255)
SMALL_FILL = (255,255,255,200)
LINK_COLOR = (100,218,255,255) # #64daff

FONT_PATHS = [
    "H:/Users/Admin/Downloads/ruji.ttf",
    "ruji.ttf",
    "/home/soggycat/banner/ruji.ttf",
]
SYSTEM_FONTS = [
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/calibri.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
]

link_re = re.compile(r"<a\b[^>]*>(.*?)</a>", re.DOTALL | re.IGNORECASE)
tag_re = re.compile(r"<[^>]+>")

def hex_rgba(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2],16), int(h[2:4],16), int(h[4:6],16), a)

def load_font(size):
    for p in FONT_PATHS + SYSTEM_FONTS:
        try:
            return ImageFont.truetype(p, size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default()

FALLBACK_FONTS = [
    "C:/Windows/Fonts/segoeui.ttf",   # latin-ext / cyrillic / greek
    "C:/Windows/Fonts/YuGothR.ttc",   # japanese
    "C:/Windows/Fonts/malgun.ttf",    # korean
    "C:/Windows/Fonts/msyh.ttc",      # simplified chinese
    "C:/Windows/Fonts/Nirmala.ttf",   # indic
    "C:/Windows/Fonts/seguisym.ttf",  # misc symbols
]

_cmaps = {}      # font path -> set of covered codepoints
_font_cache = {} # (path, size) -> ImageFont
_primary = []    # cached primary font path

def _cmap(path):
    if path not in _cmaps:
        cps = set()
        try:
            from fontTools.ttLib import TTFont
            f = TTFont(path, fontNumber=0, lazy=True)
            for t in f["cmap"].tables:
                cps.update(t.cmap.keys())
            f.close()
        except Exception:
            pass
        _cmaps[path] = cps
    return _cmaps[path]

def _font_at(path, size):
    k = (path, size)
    if k not in _font_cache:
        try:
            _font_cache[k] = ImageFont.truetype(path, size)
        except (OSError, IOError):
            _font_cache[k] = None
    return _font_cache[k]

def primary_path():
    if not _primary:
        _primary.append(None)
        for p in FONT_PATHS + SYSTEM_FONTS:
            try:
                ImageFont.truetype(p, 10)
                _primary[0] = p
                break
            except (OSError, IOError):
                continue
    return _primary[0]

def font_runs(text, primary_font):
    # split text into (substring, font) runs, swapping in a fallback font for
    # any character the main font cannot render
    ppath = primary_path()
    size = primary_font.size
    runs, cur, curf = [], "", None
    for ch in text:
        cp = ord(ch)
        if ch in (" ", "\n") or ppath is None or cp in _cmap(ppath):
            f = primary_font
        else:
            f = primary_font
            for path in FALLBACK_FONTS:
                if cp in _cmap(path):
                    alt = _font_at(path, size)
                    if alt is not None:
                        f = alt
                    break
        if curf is None:
            cur, curf = ch, f
        elif f is curf:
            cur += ch
        else:
            runs.append((cur, curf)); cur, curf = ch, f
    if cur:
        runs.append((cur, curf))
    return runs

#*//////////////////////////////////////////////////////////////////////*#

def _measure_plain(draw, text, fnt):
    try:
        b = draw.textbbox((0, 0), text, font=fnt)
        return b[2]-b[0], b[3]-b[1]
    except ValueError:
        return draw.textsize(text, font=fnt)

def measure(draw, text, fnt):
    if text.isascii():
        return _measure_plain(draw, text, fnt)
    w, h, es = 0, 0, fnt.size
    segs = twemoji.segments(text) if twemoji.enabled else [("text", text)]
    for kind, val in segs:
        if kind == "emoji":
            w += es; h = max(h, es)
        elif val:
            for rt, rf in font_runs(val, fnt): # per-script font fallback
                tw, th = _measure_plain(draw, rt, rf)
                w += tw; h = max(h, th)
    return w, h

def draw_rich(im, d, x, y, text, fnt, fill):
    if text.isascii():
        d.text((x, y), text, font=fnt, fill=fill)
        return
    es = fnt.size
    ey = y + max(0, (line_height(d, fnt) - es)//2)
    cx = x
    segs = twemoji.segments(text) if twemoji.enabled else [("text", text)]
    for kind, val in segs:
        if kind == "emoji":
            img = twemoji.emoji_image(val, es)
            if img is not None:
                im.paste(img, (cx, ey), img)
            else:
                d.text((cx, y), val, font=fnt, fill=fill)
            cx += es
        elif val:
            for rt, rf in font_runs(val, fnt):
                d.text((cx, y), rt, font=rf, fill=fill)
                cx += _measure_plain(d, rt, rf)[0]

def line_height(draw, fnt):
    try:
        return sum(fnt.getmetrics())
    except AttributeError:
        return measure(draw, "Ay", fnt)[1]

def ascent(draw, fnt):
    try:
        return fnt.getmetrics()[0]
    except AttributeError:
        return measure(draw, "Ay", fnt)[1]

def to_words(text):
    runs, pos = [], 0
    for m in link_re.finditer(text):
        if m.start() > pos:
            runs.append((tag_re.sub("", text[pos:m.start()]), False))
        runs.append((tag_re.sub("", m.group(1)), True))
        pos = m.end()
    if pos < len(text):
        runs.append((tag_re.sub("", text[pos:]), False))

    words = []
    for run_text, is_link in runs:
        for i, seg in enumerate(run_text.split("\n")):
            if i > 0:
                words.append(("\n", None))
            for w in seg.split(" "):
                if w != "":
                    words.append((w, is_link))
    return words

def wrap_words(draw, text, fnt, max_width):
    space_w = measure(draw, " ", fnt)[0]
    lines, cur, cur_w = [], [], 0
    for w, is_link in to_words(text):
        if w == "\n":
            lines.append(cur); cur, cur_w = [], 0
            continue
        ww = measure(draw, w, fnt)[0]
        add = ww + (space_w if cur else 0)
        if max_width is not None and cur and cur_w + add > max_width:
            lines.append(cur); cur, cur_w = [], 0
            add = ww
        cur.append((w, is_link, ww))
        cur_w += add
    lines.append(cur)
    return lines, space_w

def line_w(line, space_w):
    return sum(w for _, _, w in line) + space_w * max(len(line)-1, 0)

def truncate(draw, text, fnt, max_w):
    if measure(draw, text, fnt)[0] <= max_w:
        return text
    while text and measure(draw, text + "...", fnt)[0] > max_w:
        text = text[:-1]
    return text + "..."

def round_avatar(img, size):
    img = img.convert("RGBA").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size-1, size-1], fill=255)
    img.putalpha(mask)
    return img

#*//////////////////////////////////////////////////////////////////////*#

GAP = 5
LINE_GAP = 2

def text_block(draw, main, small, font, small_font, max_width, align):
    main_lines, main_sw = wrap_words(draw, main, font, max_width)
    small_lines, small_sw = wrap_words(draw, small, small_font, max_width) if small else ([], 0)
    mlh, slh = line_height(draw, font), line_height(draw, small_font)
    masc, sasc = ascent(draw, font), ascent(draw, small_font)

    main_ws = [line_w(l, main_sw) for l in main_lines]
    small_ws = [line_w(l, small_sw) for l in small_lines]
    box_w = max(main_ws + small_ws) if (main_ws or small_ws) else 0

    main_h = len(main_lines)*mlh + max(len(main_lines)-1, 0)*LINE_GAP
    small_h = (len(small_lines)*slh + max(len(small_lines)-1, 0)*LINE_GAP) if small_lines else 0
    box_h = main_h + (GAP + small_h if small_lines else 0)

    def render(im, d, x, y):
        def rows(lines, ws, fnt, fill, asc, sw, start_y):
            yy = start_y
            for line, lw in zip(lines, ws):
                lx = x if align == "left" else x + box_w - lw if align == "right" else x + (box_w - lw)//2
                cx = lx
                for i, (w, is_link, ww) in enumerate(line):
                    if i > 0:
                        cx += sw
                    draw_rich(im, d, cx, yy, w, fnt, LINK_COLOR if is_link else fill)
                    if is_link:
                        d.line([(cx, yy+asc+1), (cx+ww, yy+asc+1)], fill=LINK_COLOR, width=2)
                    cx += ww
                yy += line_height(d, fnt) + LINE_GAP
        rows(main_lines, main_ws, font, WHITE, masc, main_sw, y)
        if small_lines:
            rows(small_lines, small_ws, small_font, SMALL_FILL, sasc, small_sw, y + main_h + GAP)

    return {"w": box_w, "h": box_h, "render": render}

def label_block(draw, text, color, font):
    w, _ = measure(draw, text, font)
    h = line_height(draw, font)
    def render(im, d, x, y):
        draw_rich(im, d, x, y, text, font, color)
    return {"w": w, "h": h, "render": render}

def followers_block(draw, header, followers, font, small_font, avatar_size, align):
    gap = 8
    row_gap = 3
    lh = line_height(draw, font)
    slh = line_height(draw, small_font)
    text_h = max(lh, slh)
    row_h = max(avatar_size, text_h)

    name_cap = 210
    header_w = measure(draw, header, font)[0] if header else 0
    header_h = lh if header else 0
    rows = []
    for name, handle, img in followers:
        name = truncate(draw, name, font, name_cap)
        handle = truncate(draw, handle, small_font, 180)
        tw = measure(draw, name, font)[0] + gap + measure(draw, handle, small_font)[0]
        rows.append((name, handle, img, avatar_size + gap + tw))
    box_w = max([header_w] + [rw for *_, rw in rows]) if (header or rows) else 0
    box_h = header_h + (row_gap if header and rows else 0) \
        + len(rows)*row_h + row_gap*max(len(rows)-1, 0)

    def line_x(w):
        return 0 if align == "left" else box_w - w if align == "right" else (box_w - w)//2

    def render(im, d, x, y):
        yy = y
        if header:
            draw_rich(im, d, x + line_x(header_w), yy, header, font, WHITE)
            yy += header_h + row_gap
        for name, handle, img, rw in rows:
            rx = x + line_x(rw)
            ay = yy + (row_h - avatar_size)//2
            if img is not None:
                rounded = round_avatar(img, avatar_size)
                im.paste(rounded, (rx, ay), rounded)
            else:
                d.ellipse([rx, ay, rx+avatar_size, ay+avatar_size], fill=(120,120,120,255))
            tx = rx + avatar_size + gap
            ty = yy + (row_h - text_h)//2
            draw_rich(im, d, tx, ty, name, font, WHITE)
            handleleft = tx + measure(d, name, font)[0] + gap
            handletop = ty + ascent(d, font) - ascent(d, small_font)
            draw_rich(im, d, handleleft, handletop, handle, small_font, SMALL_FILL)
            yy += row_h + row_gap

    return {"w": box_w, "h": box_h, "render": render}

#//////////////////////////////////////////////////////////////////////#

def projects(draw, names, iconpath, font, smallfont, maxwidth=420):
    headings = ["currently", "working on"]
    icon = Image.open(iconpath).convert("RGBA")
    icon = icon.resize((55, 55), Image.Resampling.NEAREST)
    titlewidth = max(measure(draw, heading, font)[0] for heading in headings) + icon.width + 8
    rows = [truncate(draw, "@" + (name if "/" in name else "sogful/" + name).lstrip("@"), smallfont, maxwidth) for name in names]
    width = max([titlewidth] + [measure(draw, row, smallfont)[0] for row in rows])
    titleheight = max(icon.height, line_height(draw, font) * 2)
    height = titleheight + 6 + len(rows) * (line_height(draw, smallfont) + 3)

    def paint(image, pen, x, y):
        titley = y + (titleheight - line_height(pen, font) * 2) // 2
        for heading in headings:
            draw_rich(image, pen, x + icon.width + 8, titley, heading, font, WHITE)
            titley += line_height(pen, font)
        top = y + titleheight + 6
        for row in rows:
            draw_rich(image, pen, x, top, row, smallfont, SMALL_FILL)
            top += line_height(pen, smallfont) + 3

    return {"w": width, "h": height, "render": paint,
            "pixelicon": (icon, 0, (titleheight - icon.height) // 2)}

def avatar_block(draw, username, avatar_img, font, avatar_size):
    gap = 10
    tw, _ = measure(draw, username, font)
    lh = line_height(draw, font)
    w = avatar_size + gap + tw
    h = max(avatar_size, lh)
    rounded = round_avatar(avatar_img, avatar_size) if avatar_img is not None else None
    def render(im, d, x, y):
        ay = y + (h - avatar_size)//2
        if rounded is not None:
            im.paste(rounded, (x, ay), rounded)
        else:
            d.ellipse([x, ay, x+avatar_size, ay+avatar_size], fill=(120,120,120,255))
        draw_rich(im, d, x + avatar_size + gap, y + (h - lh)//2, username, font, WHITE)
    return {"w": w, "h": h, "render": render}

#*//////////////////////////////////////////////////////////////////////*#

def place(pos, w, h, W, H, padding):
    if "top" in pos:
        y = padding
    elif "bottom" in pos:
        y = H - padding - h
    else:
        y = (H - h)//2
    if "left" in pos:
        x = padding
    elif "right" in pos:
        x = W - padding - w
    else:
        x = (W - w)//2
    return x, y

def align_for(pos):
    if "left" in pos:
        return "left"
    if "right" in pos:
        return "right"
    return "center"

def render_banner(elements, input_path, output_path, fontsize=25, padding=60, avatar_size=64, small_fontsize=None,
                  doodle=None, overlay=None):
    im = Image.open(input_path).convert("RGBA")
    if im.size != WORK_SIZE:
        im = im.resize(WORK_SIZE, Image.LANCZOS)
    base = im.copy()
    draw = ImageDraw.Draw(im)
    font = load_font(fontsize)
    small_font = load_font(max(1, small_fontsize or fontsize//2))
    W, H = im.size
    bg_padding, corner_radius = 10, 15

    placed = []
    for e in elements:
        pos = e["pos"]
        align = align_for(pos)
        kind = e["kind"]
        if kind == "text":
            block = text_block(draw, e["main"], e.get("small"), font, small_font, e.get("max_width"), align)
        elif kind == "avatar":
            block = avatar_block(draw, e["username"], e.get("avatar"), font, avatar_size)
        elif kind == "followers":
            block = followers_block(draw, e.get("header", ""), e["followers"], font, small_font, min(avatar_size, 26), align)
        elif kind == "projects":
            block = projects(draw, e["names"], e["icon"], font, small_font)
        elif kind == "label":
            block = label_block(draw, e["text"], e["color"], font)
        elif kind == "presence":
            block = label_block(draw, e["text"], WHITE, font)
        else:
            continue
        x, y = place(pos, block["w"], block["h"], W, H, padding)
        if kind == "presence":
            y += 10
        rect = [x-bg_padding, y-bg_padding, x+block["w"]+bg_padding, y+block["h"]+bg_padding]
        placed.append((rect, block, x, y))

    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(layer)
    for rect, _, _, _ in placed:
        od.rounded_rectangle(rect, radius=corner_radius, fill=(0, 0, 0, 80))
    im = layer

    draw = ImageDraw.Draw(im)
    for rect, block, x, y in placed:
        block["render"](im, draw, x, y)

    if im.size != BANNER_SIZE:
        im = im.resize(BANNER_SIZE, Image.LANCZOS)
    for _, block, x, y in placed:
        if "pixelicon" in block:
            icon, left, top = block["pixelicon"]
            size = (round(icon.width * im.width / W), round(icon.height * im.height / H))
            icon = icon.resize(size, Image.Resampling.NEAREST)
            im.paste(icon, (round((x + left) * im.width / W), round((y + top) * im.height / H)), icon)
    if overlay:
        Path(overlay).parent.mkdir(parents=True, exist_ok=True)
        im.save(overlay, format="PNG")
    if base.size != BANNER_SIZE:
        base = base.resize(BANNER_SIZE, Image.Resampling.LANCZOS)
    if doodle and Path(doodle).exists():
        with Image.open(doodle) as source:
            strokes = source.convert("RGBA")
        if strokes.size != BANNER_SIZE:
            strokes = strokes.resize(BANNER_SIZE, Image.Resampling.LANCZOS)
        base = Image.alpha_composite(base, strokes)
    im = Image.alpha_composite(base, im)
    im.save(output_path, format="PNG", optimize=False)
    return im

def render_offline(input_path, output_path, text, icon_path, fontsize=50, brightness=0.5, icon_height=160):
    im = Image.open(input_path).convert("RGBA")
    if im.size != WORK_SIZE:
        im = im.resize(WORK_SIZE, Image.LANCZOS)
    r, g, b, a = im.split()
    rgb = ImageEnhance.Brightness(Image.merge("RGB", (r, g, b))).enhance(brightness)
    im = Image.merge("RGBA", (*rgb.split(), a))
    W, H = im.size

    draw = ImageDraw.Draw(im)
    font = load_font(fontsize)
    try:
        icon = Image.open(icon_path).convert("RGBA")
        icon = icon.resize((round(icon.width * icon_height / icon.height), icon_height), Image.LANCZOS)
    except (OSError, IOError):
        icon = None

    gap = 16
    tw, th = measure(draw, text, font)
    icon_h = icon.height if icon else 0
    total = icon_h + (gap if icon else 0) + th
    y0 = (H - total)//2
    if icon:
        im.paste(icon, ((W - icon.width)//2, y0), icon)
    draw_rich(im, draw, (W - tw)//2, y0 + icon_h + (gap if icon else 0), text, font, WHITE)

    if im.size != BANNER_SIZE:
        im = im.resize(BANNER_SIZE, Image.LANCZOS)
    im.save(output_path, format="PNG", optimize=False)
    return im
