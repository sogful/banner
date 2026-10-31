import base64
from functools import lru_cache
import io
import os
from pathlib import Path
from fontTools.ttLib import TTFont as fontfile
from PIL import Image
from modules import following, render

#//////////////////////////////////////////////////////////////////////#

@lru_cache(maxsize=4)
def fontdata(path):
    font = fontfile(path, lazy=True)
    cmap = font.getBestCmap()
    units = font["head"].unitsPerEm
    widths = {str(code): round(font["hmtx"].metrics[glyph][0] / units, 4) for code, glyph in cmap.items()}
    family = font["name"].getDebugName(1)
    font.close()
    return {"family": family, "widths": widths}


def model(cfg, elements, root, auth, ctzero):
    primary = render.primary_path()
    fonts = [path for path in (primary, "C:/Windows/Fonts/segoeui.ttf") if path and Path(path).exists()]
    source = following.FOLLOWER_SOURCES.get(cfg.get("followers", "source", fallback="all"),
                                             following.FOLLOWER_SOURCES["all"])
    transaction = following._ct.get("obj")
    seed = {"key": transaction.key, "animation": transaction.animation_key,
            "keyword": transaction.random_keyword, "number": transaction.random_number} if transaction else None
    data = {"fonts": [fontdata(path) for path in fonts], "followers": [], "projects": [],
            "header": cfg.get("followers", "header", fallback="latest followers"),
            "followersenabled": cfg.getboolean("followers", "enabled", fallback=True),
            "statusenabled": cfg.getboolean("status", "enabled", fallback=True),
            "statususer": cfg.get("status", "user", fallback="meow"),
            "doodle": cfg.getboolean("doodle", "enabled", fallback=True),
            "source": {"auth": auth, "ctzero": ctzero, "bearer": following.WEB_BEARER,
                       "user": os.getenv("TWITTER_ACCESS_TOKEN", "").split("-")[0],
                       "qid": source["qid"], "operation": source["op"], "variables": source["vars"],
                       "features": following.FEATURES, "seed": seed,
                       "count": cfg.getint("followers", "count", fallback=8)},
            "status": "", "small": ""}
    for element in elements:
        if element["kind"] == "followers":
            for name, handle, image in element["followers"]:
                output = io.BytesIO()
                if image:
                    image.resize((48, 48), Image.Resampling.LANCZOS).save(output, format="PNG")
                data["followers"].append({"name": name, "handle": handle,
                    "image": "data:image/png;base64," + base64.b64encode(output.getvalue()).decode() if image else ""})
        elif element["kind"] == "text" and element["pos"] == cfg.get("status", "position", fallback="top-right"):
            data["status"] = element["main"]
            data["small"] = element.get("small", "")
        elif element["kind"] == "projects":
            data["projects"] = [{"name": name, "expires": element.get("expires", {}).get(name, 0)}
                                for name in element["names"]]
    return data, fonts
