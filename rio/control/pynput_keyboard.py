# SPDX-FileCopyrightText: 2026 RIO Developers
# SPDX-License-Identifier: Apache-2.0

"""Keyboard buttons for machines without evdev (macOS), via a global pynput listener."""

import threading
from typing import TYPE_CHECKING

import numpy as np
from rio_hw import time
from rio_hw.middleware import ClientFactory, ServerFactory
from rio_hw.node import Node

from .buttons import resolve_keycode

try:
    from pynput import keyboard
except ImportError as e:
    if TYPE_CHECKING:
        raise e
    else:
        keyboard = None

# Matches EvdevKeyboard, so `ButtonPoller` reads either node unchanged.
KEY_COUNT = 768


def _keycode(key) -> int | None:
    """Translate a pynput key into the Linux input-event code that bindings use."""
    name = getattr(key, "name", None)  # special keys, e.g. Key.right -> "right"
    if name is None:
        name = getattr(key, "char", None)
    if not name:
        return None
    try:
        return resolve_keycode(name)
    except ValueError:
        return None


class PynputKeyboard(Node):
    """Publishes per-key press counters from a global keyboard listener.

    A drop-in for `EvdevKeyboard` where evdev is unavailable. Keys are seen whichever
    window has focus, so the operator can watch the visualizer while pressing them. On
    macOS the terminal app needs Input Monitoring permission, or no presses arrive.
    """

    __api__ = [
        "get_state",
        "get_all_state",
    ]
    __pub__ = True
    __req__ = False

    def __init__(
        self,
        dtype=np.float32,
        *,
        freq: int = 100,
        max_buffer_size: int = 30,
        **kwargs,
    ):
        """Initialize the node.

        Args:
            dtype: Floating point dtype for the node.
            freq: Publish rate in Hz.
            max_buffer_size: Ring buffer depth.
        """
        self.dtype = dtype
        super().__init__(freq=freq, max_buffer_size=max_buffer_size, **kwargs)

    def __post_init__(self):
        self.example_request = None
        self.example_data = {
            "press_count": np.zeros((KEY_COUNT,), dtype=np.uint16),
            "timestamp": time.now(),
        }
        self.worker = None
        self.run = self.pub
        super().__post_init__()

    def pub(self):
        if keyboard is None:
            raise ImportError("PynputKeyboard needs pynput: `uv pip install pynput`.")

        lock = threading.Lock()
        held_keys: set[int] = set()
        press_count = np.zeros((KEY_COUNT,), dtype=np.uint16)

        def on_press(key):
            code = _keycode(key)
            # Auto-repeat sends repeated presses while held; count only the first.
            if code is None or code >= KEY_COUNT or code in held_keys:
                return
            with lock:
                held_keys.add(code)
                press_count[code] += 1  # wraps at 2**16; consumers diff modulo the dtype

        def on_release(key):
            code = _keycode(key)
            with lock:
                held_keys.discard(code)

        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.start()
        listener.wait()
        if getattr(listener, "IS_TRUSTED", True) is False:
            # Fail before signalling readiness, so the station falls back to running
            # without buttons instead of silently ignoring every press.
            listener.stop()
            raise RuntimeError(
                "key presses are blocked: allow the app running this terminal under System Settings > "
                "Privacy & Security > Accessibility and Input Monitoring, then restart that app."
            )

        try:
            # Main loop
            rate = time.Rate(self.freq)
            not_pub_ready = True
            while not self.exit_event.is_set():
                with lock:
                    current_press_count = press_count.copy()
                # Store current state in ring buffer
                data = {
                    "press_count": current_press_count,
                    "timestamp": time.now(),
                }
                self.ring_buffer.put(data)
                if not_pub_ready:
                    self.pub_ready_event.set()
                    not_pub_ready = False
                rate.precise_sleep()
        except KeyboardInterrupt:
            pass
        finally:
            listener.stop()

    def get_state(self, k=None, out=None):
        if k is None:
            return self.ring_buffer.get(out=out)
        else:
            return self.ring_buffer.get_last_k(k=k, out=out)

    def get_all_state(self):
        return self.ring_buffer.get_all()


def PynputKeyboardServer(mw, *args, **kwargs):
    return ServerFactory(mw, PynputKeyboard, *args, **kwargs)


def PynputKeyboardClient(mw, *args, **kwargs):
    return ClientFactory(mw, PynputKeyboard, *args, **kwargs)
