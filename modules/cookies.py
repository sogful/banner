import os
import re
import json
import base64
import sqlite3
import shutil
import tempfile
import win32crypt
import win32file
import win32con
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# reads + decrypts x.com auth_token/ct0 from a chromium profile (helium). the
# cookie db is held with an exclusive lock while the browser runs, so this only
# succeeds when it is closed (e.g. at login before you open it). callers should
# treat a None return as "keep the current cookies".

DEFAULT_PROFILE = r"C:\Users\Admin\AppData\Local\imput\Helium\User Data"

def _aes_key(user_data):
    ls = json.load(open(os.path.join(user_data, "Local State"), encoding="utf8"))
    enc = base64.b64decode(ls["os_crypt"]["encrypted_key"])[5:] # strip "DPAPI"
    return win32crypt.CryptUnprotectData(enc, None, None, None, 0)[1]

def _decrypt(blob, key):
    if blob[:3] in (b"v10", b"v11"):
        return AESGCM(key).decrypt(blob[3:15], blob[15:], None) # nonce, ct+tag
    return win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1]

def _copy_locked(src, dst):
    # shared-handle copy for a file another process opened; still fails if that
    # process holds it exclusively (which chromium does for the live cookie db)
    h = win32file.CreateFile(
        src, win32con.GENERIC_READ,
        win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE | win32con.FILE_SHARE_DELETE,
        None, win32con.OPEN_EXISTING, 0, None)
    try:
        with open(dst, "wb") as f:
            while True:
                _, chunk = win32file.ReadFile(h, 1 << 20)
                if not chunk:
                    break
                f.write(chunk)
    finally:
        h.Close()

def _clean(name, raw):
    # chromium may prefix a 32-byte domain hash; auth_token is 40 hex, ct0 ~160
    for cand in (raw, raw[32:]):
        try:
            s = cand.decode("ascii")
        except UnicodeDecodeError:
            continue
        if not re.fullmatch(r"[A-Za-z0-9%._-]+", s):
            continue
        if name == "auth_token" and len(s) == 40:
            return s
        if name == "ct0" and len(s) >= 100:
            return s
    return None

def read_x_cookies(user_data=DEFAULT_PROFILE):
    # returns (auth_token, ct0) or None if unreadable (browser open / no profile)
    try:
        key = _aes_key(user_data)
        src = os.path.join(user_data, "Default", "Network", "Cookies")
        td = tempfile.mkdtemp(prefix="xck_")
        try:
            dst = os.path.join(td, "Cookies")
            try:
                shutil.copy2(src, dst)
            except (PermissionError, OSError):
                _copy_locked(src, dst)
            con = sqlite3.connect(dst)
            rows = con.execute(
                "SELECT name, encrypted_value FROM cookies "
                "WHERE host_key LIKE '%x.com' AND name IN ('auth_token','ct0')"
            ).fetchall()
            con.close()
        finally:
            shutil.rmtree(td, ignore_errors=True)
        out = {}
        for name, ev in rows:
            val = _clean(name, _decrypt(ev, key))
            if val:
                out[name] = val
        if out.get("auth_token") and out.get("ct0"):
            return out["auth_token"], out["ct0"]
    except Exception:
        return None
    return None

def persist_env(env_path, auth_token, ct0):
    # rewrite X_AUTH_TOKEN / X_CT0 in .env and the live process env
    lines = open(env_path, encoding="utf8").read().splitlines() if os.path.exists(env_path) else []
    seen = {"X_AUTH_TOKEN": False, "X_CT0": False}
    for i, ln in enumerate(lines):
        for k, v in (("X_AUTH_TOKEN", auth_token), ("X_CT0", ct0)):
            if ln.startswith(k + "="):
                lines[i] = f"{k}={v}"
                seen[k] = True
    for k, v in (("X_AUTH_TOKEN", auth_token), ("X_CT0", ct0)):
        if not seen[k]:
            lines.append(f"{k}={v}")
    open(env_path, "w", encoding="utf8").write("\n".join(lines) + "\n")
    os.environ["X_AUTH_TOKEN"] = auth_token
    os.environ["X_CT0"] = ct0
