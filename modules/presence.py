import threading
import logging
import win32con
import win32gui
import win32ts
import ctypes

WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
NOTIFY_FOR_THIS_SESSION = 0

class Presence:
    # on_change(online: bool, blocking: bool) fires when the state flips.
    # blocking=True means shutdown/logoff: the callback should update the banner
    # synchronously, since the process is about to exit.
    def __init__(self, on_change):
        self.on_change = on_change
        self._online = self.unlocked()
        self._manual = None     # None = follow pc, True/False = forced from tray
        self._lock = threading.Lock()
        self._hwnd = None

    @property
    def online(self):
        with self._lock:
            return self._online if self._manual is None else self._manual

    @property
    def manual(self):
        with self._lock:
            return self._manual

    def set_manual(self, value): # True (online) / False (offline) / None (auto)
        with self._lock:
            self._manual = value

    @staticmethod
    def unlocked():
        user = ctypes.windll.user32
        user.OpenInputDesktop.restype = ctypes.c_void_p
        handle = user.OpenInputDesktop(0, False, 1)
        if not handle:
            return False
        try:
            name = ctypes.create_unicode_buffer(256)
            needed = ctypes.c_ulong()
            user.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                                      ctypes.c_ulong, ctypes.c_void_p]
            if user.GetUserObjectInformationW(handle, 2, name, ctypes.sizeof(name), ctypes.byref(needed)):
                return name.value.lower() == "default"
            return False
        finally:
            user.CloseDesktop.argtypes = [ctypes.c_void_p]
            user.CloseDesktop(handle)

    def _set(self, online, blocking=False):
        with self._lock:
            changed = online != self._online
            self._online = online
        if changed and self.on_change:
            try:
                self.on_change(online, blocking)
            except Exception:
                pass

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_WTSSESSION_CHANGE:
            if wparam == WTS_SESSION_LOCK:
                logging.info("presence: session locked")
                self._set(False)
            elif wparam == WTS_SESSION_UNLOCK:
                logging.info("presence: session unlocked")
                self._set(True)
        elif msg == 0x0218:
            if wparam == 4:
                self._set(False)
            elif wparam in (7, 18):
                self._set(self.unlocked())
        elif msg == win32con.WM_QUERYENDSESSION:
            logging.info("presence: shutdown/logoff starting")
            self._set(False, blocking=True) # push offline banner before shutdown
            return True # allow the shutdown to proceed
        elif msg == win32con.WM_ENDSESSION:
            self._set(False, blocking=True)
            return 0
        elif msg == win32con.WM_DESTROY:
            try:
                win32ts.WTSUnRegisterSessionNotification(hwnd)
            except Exception:
                pass
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _run(self):
        try:
            wc = win32gui.WNDCLASS()
            wc.lpszClassName = "TwitterBannerPresence"
            wc.lpfnWndProc = self._wndproc
            atom = win32gui.RegisterClass(wc)
            self._hwnd = win32gui.CreateWindow(atom, "presence", 0, 0, 0, 0, 0, 0, 0, 0, None)
            win32ts.WTSRegisterSessionNotification(self._hwnd, NOTIFY_FOR_THIS_SESSION)
            logging.info("presence: session notifications registered")
            win32gui.PumpMessages()
        except Exception as e:
            logging.error(f"presence thread failed: {e}", exc_info=True)

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def stop(self):
        if self._hwnd:
            win32gui.PostMessage(self._hwnd, win32con.WM_CLOSE, 0, 0)
