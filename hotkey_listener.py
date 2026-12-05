import ctypes
import threading
import time
from typing import Callable, Optional

from pynput import keyboard
from pynput.keyboard import Key

# Virtual-key codes for GetAsyncKeyState — a backup to the pynput press/release
# events, which Windows can occasionally fail to deliver for Win-key combos
# (another shortcut or a focus change can swallow the key-up), leaving
# recording — and the open mic stream — stuck on forever.
_VK_LCONTROL = 0xA2
_VK_RCONTROL = 0xA3
_VK_LWIN = 0x5B
_VK_RWIN = 0x5C

_POLL_INTERVAL_SECONDS = 0.5


class HotkeyListener:
    """Hold Ctrl+Win to record; release either key to stop.

    Uses a raw keyboard.Listener with manual modifier tracking so the
    combination works system-wide on Windows. A background poll of the
    actual key state (via GetAsyncKeyState) backs up the release event in
    case Windows drops it, so a recording can never get stuck open.
    """

    def __init__(
        self,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
    ) -> None:
        self._on_start = on_start
        self._on_stop  = on_stop
        self._pressed: set = set()
        self._active   = False          # True while we're in a recording hold
        self._lock     = threading.Lock()
        self._listener: Optional[keyboard.Listener] = None
        self._running  = False

    def start(self) -> None:
        """Start the listener and the release-watchdog poll, both in daemon threads."""
        self._listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
            suppress=False,
        )
        self._listener.daemon = True
        self._listener.start()

        self._running = True
        threading.Thread(target=self._poll_loop, daemon=True).start()

    def stop(self) -> None:
        self._running = False
        if self._listener:
            self._listener.stop()

    # ------------------------------------------------------------------

    def _is_ctrl(self) -> bool:
        return bool(self._pressed & {Key.ctrl, Key.ctrl_l, Key.ctrl_r})

    def _is_win(self) -> bool:
        return bool(self._pressed & {Key.cmd, Key.cmd_l, Key.cmd_r})

    def _on_press(self, key: Key) -> None:
        self._pressed.add(key)
        with self._lock:
            if not self._active and self._is_ctrl() and self._is_win():
                self._active = True
                threading.Thread(target=self._on_start, daemon=True).start()

    def _on_release(self, key: Key) -> None:
        self._pressed.discard(key)
        self._stop_if_active()

    def _stop_if_active(self) -> None:
        with self._lock:
            if self._active and not (self._is_ctrl() and self._is_win()):
                self._active = False
                self._pressed.clear()
                threading.Thread(target=self._on_stop, daemon=True).start()

    def _poll_loop(self) -> None:
        while self._running:
            time.sleep(_POLL_INTERVAL_SECONDS)
            if self._active and not self._physically_held():
                print("[Hotkey] Keys released without an event reaching us — forcing stop.")
                self._stop_if_active()

    @staticmethod
    def _physically_held() -> bool:
        ctrl_down = (
            ctypes.windll.user32.GetAsyncKeyState(_VK_LCONTROL) & 0x8000
            or ctypes.windll.user32.GetAsyncKeyState(_VK_RCONTROL) & 0x8000
        )
        win_down = (
            ctypes.windll.user32.GetAsyncKeyState(_VK_LWIN) & 0x8000
            or ctypes.windll.user32.GetAsyncKeyState(_VK_RWIN) & 0x8000
        )
        return bool(ctrl_down and win_down)
