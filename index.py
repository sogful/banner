from PIL import Image
import tweepy
from datetime import datetime, timezone, timedelta
import logging
import sys
import os
import threading
import subprocess
import configparser
import random
import hashlib
from dotenv import load_dotenv
from pystray import Icon, Menu, MenuItem
from modules.weather import get_weather_summary
from modules.status import get_status_summary
import webbrowser
from modules import following as following_mod
from modules import render
from modules import cookies as cookies_mod
from modules import twemoji
from modules import webui
from modules.presence import Presence
from modules.activity import activity
from modules.cloud import cloud, png
from modules import feed
from pathlib import Path

#*//////////////////////////////////////////////////////////////////////*#

def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

load_dotenv(os.path.join(base_dir(), ".env"))

def load_config():
    cfg = configparser.ConfigParser()
    cfg.read(os.path.join(base_dir(), "config.ini"), encoding="utf8")
    return cfg

def media_path(name):
    return os.path.join(base_dir(), "media", name)

def load_overlay(path):
    if not os.path.exists(path):
        return None
    try:
        im = Image.open(path).convert("RGBA")
        if im.size != render.BANNER_SIZE:
            im = im.resize(render.BANNER_SIZE, Image.LANCZOS)
        return im
    except Exception:
        return None

def twitter_creds():
    return {
        "consumer_key": os.getenv("TWITTER_CONSUMER_KEY", ""),
        "consumer_secret": os.getenv("TWITTER_CONSUMER_SECRET", ""),
        "access_token": os.getenv("TWITTER_ACCESS_TOKEN", ""),
        "access_token_secret": os.getenv("TWITTER_ACCESS_TOKEN_SECRET", ""),
    }

PRESENCE = None
_last_hash = None
cloudclient = None
repoactivity = None
updatelock = threading.Lock()

#*//////////////////////////////////////////////////////////////////////*#

def get_cookies(cfg):
    auth = os.getenv("X_AUTH_TOKEN", "")
    ct0 = os.getenv("X_CT0", "")
    if cfg.getboolean("cookies", "auto_refresh", fallback=True):
        profile = cfg.get("cookies", "helium_profile", fallback=cookies_mod.DEFAULT_PROFILE)
        fresh = cookies_mod.read_x_cookies(profile)
        if fresh and fresh != (auth, ct0):
            auth, ct0 = fresh
            cookies_mod.persist_env(os.path.join(base_dir(), ".env"), auth, ct0)
            logging.info("refreshed x cookies from browser")
    return auth, ct0

def resolve_followers(cfg, count, source):
    auth, ct0 = get_cookies(cfg)
    user_id = os.getenv("TWITTER_ACCESS_TOKEN", "").split("-")[0]
    if auth and ct0:
        try:
            users = following_mod.latest_followers(user_id, auth, ct0, count, source)
            if users:
                return [(name, f"@{u}", following_mod.download_avatar(url)) for u, name, url in users]
        except Exception as e:
            logging.error(f"followers scrape failed, using fallback: {e}")
    user = cfg.get("followers", "user", fallback="")
    if user:
        return [(user, f"@{user}", following_mod.download_avatar(following_mod.unavatar_url(user)))]
    return []

def build_elements(cfg):
    elements = []

    if cfg.getboolean("weather", "enabled", fallback=True):
        lat = cfg.getfloat("location", "lat", fallback=50.513)
        lon = cfg.getfloat("location", "lon", fallback=30.513)
        weather_text = get_weather_summary(lat, lon)
        tz = timezone(timedelta(hours=cfg.getint("banner", "timezone_offset", fallback=2)))
        label = cfg.get("banner", "timezone_label", fallback="GMT+2")
        stamp = f"last updated {datetime.now(tz).strftime('%H:%M')} {label}"
        elements.append({"kind": "text", "pos": cfg.get("weather", "position", fallback="top-left"),
                         "main": weather_text, "small": stamp, "max_width": None})
        logging.info(f"weather: {weather_text}")

    if cfg.getboolean("status", "enabled", fallback=True):
        main, small = get_status_summary(cfg.get("status", "user", fallback="meow"))
        elements.append({"kind": "text", "pos": cfg.get("status", "position", fallback="top-right"),
                         "main": main, "small": small,
                         "max_width": cfg.getint("status", "max_width", fallback=500)})
        logging.info(f"status: {main}")

    if cfg.getboolean("followers", "enabled", fallback=True):
        count = cfg.getint("followers", "count", fallback=8)
        source = cfg.get("followers", "source", fallback="all")
        followers = resolve_followers(cfg, count, source)
        elements.append({"kind": "followers", "pos": cfg.get("followers", "position", fallback="top-left"),
                         "header": cfg.get("followers", "header", fallback="latest followers:"),
                         "followers": followers})
        logging.info(f"followers: {[h for _, h, _ in followers]}")

    if cfg.getboolean("activity", "enabled", fallback=True):
        global repoactivity
        if repoactivity is None:
            repoactivity = activity(base_dir())
        names = repoactivity.recent(cfg)
        if names:
            with repoactivity.lock:
                expiries = {name: repoactivity.data["edited"].get(name, 0) * 1000
                            + cfg.getint("activity", "hours", fallback=48) * 3600000 for name in names}
            elements.append({"kind": "projects", "pos": "bottom-right", "names": names,
                             "icon": media_path("seth.png"), "expires": expiries})

    return elements

def is_offline(cfg):
    if PRESENCE is None:
        return False
    if PRESENCE.manual is not None:
        return not PRESENCE.manual
    return cfg.getboolean("presence", "enabled", fallback=False) and not PRESENCE.online

def update_twitter_banner(banner_image_path, tw):
    auth = tweepy.OAuth1UserHandler(
        tw.get("consumer_key"), tw.get("consumer_secret"),
        tw.get("access_token"), tw.get("access_token_secret"),
    )
    api = tweepy.API(auth, host="api.x.com", upload_host="upload.x.com", timeout=25)
    api.update_profile_banner(filename=banner_image_path)

#//////////////////////////////////////////////////////////////////////#

def runupd():
    with updatelock:
        return update()


def update():
    try:
        cfg = load_config()
        twemoji.configure(
            twemoji_dir=cfg.get("emoji", "twemoji_dir", fallback=None),
            cache_dir=os.path.join(base_dir(), "media", "emojicache"),
            system_font=cfg.get("emoji", "system_font", fallback=None),
            on=cfg.getboolean("emoji", "enabled", fallback=True),
        )
        input_image = media_path(cfg.get("media", "base_image", fallback="base.png"))
        output_image = os.path.join(base_dir(), "currentbanner.png")
        fontsize = cfg.getint("banner", "fontsize", fallback=25)

        if cloudclient and cloudclient.enabled:
            cloudclient.pull(base_dir())
        doodlerevision = cloudclient.doodlerevision if cloudclient else 0
        elements = build_elements(cfg)
        variants = {}
        selected = "offline" if is_offline(cfg) else "pc"
        upload_image = os.path.join(base_dir(), "uploadbanner.png")
        for state, label in (("pc", "online (pc)"), ("mobile", "online (mobile)"), ("offline", "offline")):
            contents = elements + [{"kind": "presence", "pos": "bottom-middle", "text": label}]
            img = render.render_banner(
                contents, input_image, output_image,
                fontsize=fontsize,
                padding=cfg.getint("banner", "padding", fallback=60),
                avatar_size=cfg.getint("banner", "avatar_size", fallback=26),
                small_fontsize=cfg.getint("banner", "small_fontsize", fallback=fontsize//2),
                doodle=media_path("doodle.png") if cfg.getboolean("doodle", "enabled", fallback=True) else None,
                overlay=os.path.join(base_dir(), ".claude", "overlays.png") if state == selected else None,
            )
            variants[state] = png(img)
        Path(output_image).write_bytes(variants[selected])
        Path(upload_image).write_bytes(variants[selected])

        if cloudclient and cloudclient.enabled:
            auth, ctzero = get_cookies(cfg)
            model, fonts = feed.model(cfg, elements, base_dir(), auth, ctzero)
            result = cloudclient.sync(base_dir(), variants, not is_offline(cfg),
                                      PRESENCE.manual if PRESENCE else None, model=model, fonts=fonts, revision=doodlerevision)
            Path(output_image).write_bytes(variants[result["status"]])
            Path(upload_image).write_bytes(variants[result["status"]])
            return True

        global _last_hash
        digest = hashlib.sha1(variants[selected]).hexdigest()
        if digest == _last_hash:
            logging.info("banner unchanged, skipping update")
        else:
            logging.info("updating banner..")
            update_twitter_banner(upload_image, twitter_creds())
            _last_hash = digest
        return True
    except Exception as e:
        logging.error(f"{e}", exc_info=True)
        return False

#*//////////////////////////////////////////////////////////////////////*#

def make_tray(script_dir, stop_event, update_event, presence):
    def on_update_now(icon, item):
        logging.info("tray: update now")
        update_event.set()

    def on_exit(icon, item):
        logging.info("tray: exit")
        stop_event.set()
        update_event.set()
        if presence:
            presence.stop()
        if cloudclient and cloudclient.enabled:
            try:
                cloudclient.heartbeat(False)
            except Exception:
                logging.exception("could not send exit presence")
        icon.stop()

    def on_recompile(icon, item):
        logging.info("tray: recompile and reopen")
        recompile = os.path.join(script_dir, "recompile.ps1")
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", recompile],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
            close_fds=True,
        )
        on_exit(icon, item)

    def on_doodle(icon, item):
        port = load_config().getint("webui", "port", fallback=8731)
        webbrowser.open(f"http://127.0.0.1:{port}")

    def set_status(value):
        def handler(icon, item):
            presence.set_manual(value)
            logging.info(f"tray: status -> {'auto' if value is None else 'online' if value else 'offline'}")
            update_event.set()
        return handler

    status_menu = Menu(
        MenuItem("auto (pc / mobile)", set_status(None), radio=True,
                 checked=lambda i: presence.manual is None),
        MenuItem("online", set_status(True), radio=True,
                 checked=lambda i: presence.manual is True),
        MenuItem("offline", set_status(False), radio=True,
                 checked=lambda i: presence.manual is False),
    )

    try:
        tray_image = Image.open(media_path(load_config().get("media", "icon", fallback="icon.png")))
    except (OSError, IOError):
        tray_image = Image.new("RGBA", (64, 64), (0, 0, 0, 255))

    menu = Menu(
        MenuItem("status", status_menu),
        MenuItem("doodle editor", on_doodle),
        MenuItem("recompile and reopen", on_recompile),
        MenuItem("update now", on_update_now),
        MenuItem("exit", on_exit),
    )
    return Icon("twitterbanner", tray_image, "twitter banner updater", menu)

def main():
    script_dir = base_dir()
    log_file = os.path.join(script_dir, "banner.log")
    handlers = [logging.FileHandler(log_file)]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=handlers
    )

    global cloudclient
    cloudclient = cloud()
    cfg = load_config()
    if cfg.getboolean("webui", "enabled", fallback=True):
        webui.start(media_path(cfg.get("media", "base_image", fallback="base.png")), media_path("doodle.png"),
                    port=cfg.getint("webui", "port", fallback=8731),
                    overlay_path=os.path.join(base_dir(), ".claude", "overlays.png"), client=cloudclient)

    stop_event = threading.Event()
    update_event = threading.Event()

    def on_presence(online, blocking):
        logging.info(f"presence -> {'online' if online else 'offline'}")
        if cloudclient.enabled:
            def notify():
                try:
                    cloudclient.heartbeat(online, PRESENCE.manual if PRESENCE else None)
                except Exception:
                    logging.exception("cloud presence failed")
            threading.Thread(target=notify, daemon=True).start()
        elif not blocking:
            update_event.set()

    global PRESENCE
    PRESENCE = Presence(on_presence).start()

    def heartbeat():
        while not stop_event.is_set():
            if cloudclient.enabled:
                try:
                    cloudclient.heartbeat(PRESENCE.online, PRESENCE.manual)
                except Exception:
                    logging.exception("cloud heartbeat failed")
            stop_event.wait(30)

    threading.Thread(target=heartbeat, daemon=True).start()

    def worker():
        runupd()
        while not stop_event.is_set():
            cfg = load_config()
            interval = cfg.getint("schedule", "interval", fallback=120)
            jitter = cfg.getint("schedule", "jitter", fallback=45)
            wait = max(30, interval + random.uniform(-jitter, jitter))
            logging.info(f"done, next update in {int(wait)}s..")
            update_event.wait(timeout=wait)
            if stop_event.is_set():
                break
            update_event.clear()
            runupd()

    threading.Thread(target=worker, daemon=True).start()
    make_tray(script_dir, stop_event, update_event, PRESENCE).run()

if __name__ == "__main__":
    main()
