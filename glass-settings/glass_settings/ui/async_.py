"""Run blocking work off the GTK main loop and hop back with the result."""

from __future__ import annotations

import threading
import traceback
from typing import Any, Callable, Optional

from gi.repository import GLib

from .. import proc


class Failed:
    """Stand-in result when a background action raised (quacks like proc.Result)."""

    ok = False
    rc = 1

    def __init__(self, message: str):
        self.message = message
        self.text = message
        self.out = ""
        self.err = message


def _deliver(done: Callable[[Any], None], result: Any) -> bool:
    done(result)
    return GLib.SOURCE_REMOVE


def bg(fn: Callable[[], Any], done: Optional[Callable[[Any], None]] = None) -> None:
    """Run fn() in a thread; call done(result) on the main loop. Exceptions are logged."""

    def worker() -> None:
        try:
            result = fn()
        except Exception:  # a parser bug must not kill the thread silently
            traceback.print_exc()
            return
        if done is not None:
            GLib.idle_add(_deliver, done, result)

    threading.Thread(target=worker, daemon=True).start()


def bg_action(fn: Callable[[], Any], done: Callable[[Any], None]) -> None:
    """Like bg, but `done` is always called (with a Failed on error) so busy states can reset."""

    def safe() -> Any:
        try:
            return fn()
        except Exception as exc:
            traceback.print_exc()
            return Failed(f"{type(exc).__name__}: {exc}")

    bg(safe, done)


def message_of(result: Any) -> str:
    """Human text from a proc.Result / ApplyResult / Failed."""
    for attr in ("message", "text"):
        value = getattr(result, attr, None)
        if isinstance(value, str) and value:
            return value
    return ""


class Poller:
    """Calls `callback` every `seconds` while started (the page is visible)."""

    def __init__(self, seconds: int, callback: Callable[[], None]):
        self.seconds = seconds
        self.callback = callback
        self._id = 0

    @property
    def running(self) -> bool:
        return bool(self._id)

    def start(self, immediately: bool = True) -> None:
        if self._id:
            return
        if immediately:
            self.callback()
        self._id = GLib.timeout_add_seconds(self.seconds, self._tick)

    def _tick(self) -> bool:
        self.callback()
        return GLib.SOURCE_CONTINUE

    def stop(self) -> None:
        if self._id:
            GLib.source_remove(self._id)
            self._id = 0


def later(ms: int, fn: Callable[[], None]) -> int:
    """One-shot timer on the main loop."""

    def once() -> bool:
        fn()
        return GLib.SOURCE_REMOVE

    return GLib.timeout_add(ms, once)


__all__ = ["bg", "bg_action", "Poller", "Failed", "later", "message_of", "proc"]
