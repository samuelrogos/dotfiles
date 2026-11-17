"""Tiny subprocess helpers. Nothing in here imports GTK."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple, Optional, Sequence

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x01\x02]")


class Result(NamedTuple):
    rc: int
    out: str
    err: str

    @property
    def ok(self) -> bool:
        return self.rc == 0

    @property
    def text(self) -> str:
        """Best human-readable message from a finished command."""
        return strip_ansi((self.err or self.out)).strip()

    @property
    def message(self) -> str:
        """Same as `text`; lets the UI treat every kind of result alike."""
        return self.text


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text)


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _env() -> dict:
    env = dict(os.environ)
    # Stable, English output for the parsers (and for error-message matching).
    env.update(LC_ALL="C", LANG="C", LANGUAGE="C")
    return env


def run(argv: Sequence[str], timeout: float = 15, input: Optional[str] = None) -> Result:
    """Run a command without a shell. Never raises."""
    try:
        p = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            input=input,
            env=_env(),
        )
        return Result(p.returncode, p.stdout or "", p.stderr or "")
    except FileNotFoundError:
        return Result(127, "", f"{argv[0]}: command not found")
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return Result(124, out, "timed out")
    except OSError as exc:
        return Result(126, "", str(exc))


def spawn_detached(argv: Sequence[str], log: Optional[Path] = None, env: Optional[dict] = None) -> subprocess.Popen:
    """Start a long-running child in its own session so it outlives the caller."""
    out = subprocess.DEVNULL
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        out = open(log, "wb")
    try:
        return subprocess.Popen(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT if log is not None else subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
            env=env,
        )
    finally:
        if log is not None:
            out.close()  # the child keeps its own copy of the fd
