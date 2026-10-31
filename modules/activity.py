import configparser
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import requests

#//////////////////////////////////////////////////////////////////////#

class activity:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / ".claude" / "activity.json"
        self.lock = threading.Lock()
        self.busy = False
        self.nextcheck = 0
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {"public": [], "fetched": 0, "edited": {}}

    def recent(self, cfg):
        now = time.time()
        with self.lock:
            if now >= self.nextcheck and not self.busy:
                self.busy = True
                self.nextcheck = now + cfg.getint("activity", "interval", fallback=1800)
                threading.Thread(target=self.refresh, args=(cfg,), daemon=True).start()
            cutoff = now - cfg.getint("activity", "hours", fallback=48) * 3600
            public = set(self.data["public"])
            return [name for name, stamp in sorted(
                self.data["edited"].items(), key=lambda entry: entry[1], reverse=True)
                    if stamp >= cutoff and name in public]

    def refresh(self, cfg):
        try:
            self.scan(cfg)
        except Exception:
            logging.exception("repo activity check failed")
        finally:
            with self.lock:
                self.busy = False

    def scan(self, cfg):
        now = time.time()
        owner = cfg.get("activity", "owner", fallback="sogful").lower()
        organizations = [name.strip().lower() for name in cfg.get("activity", "organizations", fallback="ssoggycat").split(";") if name.strip()]
        owners = [owner] + organizations
        with self.lock:
            data = json.loads(json.dumps(self.data))
        if now - data["fetched"] > 21600 or data.get("owners") != owners:
            public = []
            for account in owners:
                route = "users" if account == owner else "orgs"
                for page in range(1, 21):
                    response = requests.get(f"https://api.github.com/{route}/{account}/repos",
                                            params={"per_page": 100, "page": page}, timeout=15)
                    response.raise_for_status()
                    repos = response.json()
                    public.extend(repo["full_name"].lower() for repo in repos if not repo["private"])
                    if len(repos) < 100:
                        break
            data.update(public=public, fetched=now, owners=owners)
        public = set(data["public"])
        roots = cfg.get("activity", "roots", fallback=str(self.root.parent)).split(";")
        excluded = {"node_modules", ".git", "build", "dist", "vendor", ".claude", ".venv", "venv"}
        deadline = time.monotonic() + 30
        candidates = []
        for folder in roots:
            parent = Path(folder.strip())
            if not parent.is_dir():
                continue
            candidates.extend([parent] if (parent / ".git").exists() else list(parent.iterdir()))
        candidates.sort(key=lambda path: str(path).lower())
        start = data.get("cursor", 0) % max(1, len(candidates))
        candidates = candidates[start:] + candidates[:start]
        for offset, repo in enumerate(candidates):
            if time.monotonic() > deadline:
                data["cursor"] = (start + offset) % len(candidates)
                break
            metadata = repo / ".git"
            if not metadata.is_dir():
                continue
            config = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                config.read(metadata / "config", encoding="utf-8")
                urls = [config.get(section, "url", fallback="") for section in config.sections()
                        if section.startswith("remote ")]
                names = [match.group(1).lower().removesuffix(".git") for url in urls
                         if (match := re.search(r"github\.com[:/]([^/]+/[^/\s]+?)(?:\.git)?$", url))]
                name = next((name for name in names if name in public), None)
                if not name:
                    continue
                result = subprocess.run(["git", "-C", str(repo), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                                        capture_output=True, timeout=3, creationflags=0x08000000)
                if result.returncode:
                    continue
                files = result.stdout.split(b"\0")
                stamp = data["edited"].get(name, 0)
                repodeadline = min(deadline, time.monotonic() + 2)
                for entry in files:
                    if time.monotonic() > repodeadline:
                        break
                    relative = Path(os.fsdecode(entry))
                    if not entry or excluded.intersection(relative.parts):
                        continue
                    try:
                        stamp = max(stamp, min(now, (repo / relative).stat().st_mtime))
                        if stamp >= now - 86400:
                            break
                    except OSError:
                        continue
                data["edited"][name] = stamp
            except (OSError, ValueError, configparser.Error, subprocess.TimeoutExpired):
                continue
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as output:
            json.dump(data, output)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(self.path)
        with self.lock:
            self.data = data
