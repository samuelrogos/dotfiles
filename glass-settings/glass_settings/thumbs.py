"""Preview thumbnails for the wallpaper page (cached in ~/.cache/glass-settings/thumbs)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Optional

from . import paths, proc, wallpaper

WIDTH = 960   # a bit more than the largest preview needs at 2x, so HiDPI stays sharp


def thumb_path(src: str) -> Path:
    try:
        st = os.stat(src)
        key = f"{os.path.abspath(src)}|{st.st_mtime_ns}|{st.st_size}|{WIDTH}"
    except OSError:
        key = f"{src}|missing"
    return paths.cache_dir() / "thumbs" / (hashlib.sha1(key.encode()).hexdigest() + ".jpg")


def _ffmpeg(src: str, dst: Path, seek: str) -> bool:
    tmp = dst.with_suffix(".part.jpg")
    argv = ["ffmpeg", "-v", "error", "-y"]
    if seek:
        argv += ["-ss", seek]
    argv += ["-i", src, "-frames:v", "1", "-vf", f"scale={WIDTH}:-2", "-q:v", "4", str(tmp)]
    res = proc.run(argv, timeout=25)
    if res.ok and tmp.exists() and tmp.stat().st_size > 0:
        os.replace(tmp, dst)
        return True
    try:
        tmp.unlink()
    except OSError:
        pass
    return False


def _pixbuf(src: str, dst: Path) -> bool:
    """Fallback for pictures when ffmpeg isn't installed."""
    try:
        import gi

        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf

        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(src, WIDTH, -1, True)
        tmp = dst.with_suffix(".part.jpg")
        pb.savev(str(tmp), "jpeg", ["quality"], ["85"])
        os.replace(tmp, dst)
        return True
    except Exception:
        return False


def make(src: str) -> Optional[Path]:
    """Return a small JPEG preview of a picture or a video's first frames, or None."""
    kind = wallpaper.kind_of(src)
    if kind is None or not os.path.isfile(src):
        return None
    dst = thumb_path(src)
    if dst.exists():
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    if proc.have("ffmpeg"):
        # Seek a second in (the very first frame of a video is often black); retry from 0 for short clips.
        seeks = ("1", "0") if kind == "video" else ("",)
        for seek in seeks:
            if _ffmpeg(src, dst, seek):
                return dst
    if kind == "image" and _pixbuf(src, dst):
        return dst
    return None
