import hashlib
import io
import logging
import os
import json
import time
import threading
from pathlib import Path
import requests

#//////////////////////////////////////////////////////////////////////#

class cloud:
    def __init__(self):
        self.url = os.getenv("BANNER_WORKER_URL", "").rstrip("/")
        self.token = os.getenv("BANNER_PC_TOKEN", "")
        self.bannerhash = None
        self.assethash = None
        self.doodlerevision = 0
        self.doodlelock = threading.Lock()

    @property
    def enabled(self):
        return bool(self.url and self.token)

    def request(self, route, **kwargs):
        headers = {"Authorization": f"Bearer {self.token}", **kwargs.pop("headers", {})}
        pending = kwargs.pop("pending", False)
        response = requests.post(self.url + route, headers=headers,
                                 timeout=55, **kwargs)
        response.raise_for_status()
        state = response.json()
        if state.get("error") and not pending:
            raise RuntimeError(state["error"])
        return state

    def heartbeat(self, online, manual=None):
        return self.request("/pc", json={"online": online, "manual": manual})

    def revision(self):
        response = requests.get(self.url + "/revision", headers={"Authorization": f"Bearer {self.token}"}, timeout=15)
        response.raise_for_status()
        return response.json()["revision"]

    def localdoodle(self, root, data):
        path = Path(root) / "media" / "doodle.png"
        if path.exists() and path.read_bytes() == data:
            return
        if path.exists():
            backup = Path(root) / ".claude" / "doodles"
            backup.mkdir(parents=True, exist_ok=True)
            (backup / (str(time.time_ns()) + ".png")).write_bytes(path.read_bytes())
        temporary = path.with_suffix(".tmp")
        with temporary.open("wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(path)
        self.assethash = None

    def pull(self, root):
        if not self.enabled:
            return
        with self.doodlelock:
            revision = self.revision()
            if revision > 0 and revision != self.doodlerevision:
                response = requests.get(self.url + "/doodle.png", headers={"Authorization": f"Bearer {self.token}"}, timeout=20)
                response.raise_for_status()
                self.localdoodle(root, response.content)
                self.doodlerevision = int(response.headers["ETag"].strip("\""))

    def savedoodle(self, root, body, revision, clear=False):
        with self.doodlelock:
            state = self.request("/clear" if clear else "/save", data=body,
                                 headers={"If-Match": str(revision)}, pending=True)
            response = requests.get(self.url + "/doodle.png", headers={"Authorization": f"Bearer {self.token}"}, timeout=20)
            response.raise_for_status()
            self.localdoodle(root, response.content)
            self.doodlerevision = int(response.headers["ETag"].strip("\""))
            return state

    def sync(self, root, variants, online, manual=None, model=None, fonts=(), revision=None):
        digest = hashlib.sha256(b"".join(variants.values())).hexdigest()
        files = {}
        assets = {name: (Path(root) / "media" / file).read_bytes() for name, file in
                  (("base", "base.png"), ("sprite", "seth.png"))}
        doodle = Path(root) / "media" / "doodle.png"
        if doodle.exists():
            assets["doodle"] = doodle.read_bytes()
        assets.update({"font" + str(index): Path(path).read_bytes() for index, path in enumerate(fonts)})
        assethash = hashlib.sha256(b"".join(assets.values())).hexdigest()
        if model and assethash != self.assethash:
            files.update({name: (name, value, "application/octet-stream") for name, value in assets.items()})
        if digest != self.bannerhash:
            files.update({name: (name + ".png", value, "image/png") for name, value in variants.items()})
        metadata = {"online": str(bool(online)).lower(), "manual": "auto" if manual is None else str(manual).lower(),
                    "bannerhash": digest,
                    "doodlerevision": str(self.doodlerevision if revision is None else revision)}
        if model:
            metadata["model"] = json.dumps(model, ensure_ascii=False)
        if files:
            state = self.request("/sync", data=metadata, files=files)
        else:
            state = self.request("/sync", json=metadata)
        self.bannerhash = digest
        self.assethash = assethash
        self.doodlerevision = -1 if state.get("doodlestale") else state.get("revision", self.doodlerevision)
        logging.info("cloud: %s", state["status"])
        return state


def png(image):
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=False)
    return output.getvalue()
