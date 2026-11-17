"""Wallpaper: choose a looping video or a picture.

It is applied right away, saved to the config, and brought back at every login by the
autostart entry that the Hyprland setup adds.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from .. import config, hyprconf, paths, proc, thumbs, wallpaper
from .async_ import bg, bg_action, message_of
from .page import Page
from .widgets import (
    CENTER, END, H, START, V, Card, Segmented, box, button, chip, clear, glass_list, icon, label, margins,
    set_chip, set_icon, setting_row, spinner, switch,
)

FIT_OPTIONS = [("fill", "Fill"), ("fit", "Fit"), ("stretch", "Stretch")]
THUMB_W, THUMB_H = 150, 86
PREVIEW_W, PREVIEW_H = 440, 248


def _relabel(btn: Gtk.Button, icon_name: str, text: str) -> None:
    """Change the icon and text of a button made by widgets.button(text, icon_name)."""
    inner = btn.get_child()
    first = inner.get_first_child() if inner is not None else None
    if isinstance(first, Gtk.Image):
        set_icon(first, icon_name)
        last = first.get_next_sibling()
        if isinstance(last, Gtk.Label):
            last.set_text(text)


class Preview(Gtk.Overlay):
    """The current wallpaper as a fixed-size picture, with a kind badge and a busy spinner on top."""

    def __init__(self) -> None:
        super().__init__()
        self.add_css_class("preview")
        self.set_overflow(Gtk.Overflow.HIDDEN)   # clip the picture to the rounded corners
        self.set_halign(CENTER)

        # The spacer fixes the size. The picture is an unmeasured overlay: it is stretched over the
        # spacer and cropped to fit, instead of asking for its own (much larger) natural size.
        spacer = Gtk.Box()
        spacer.set_size_request(PREVIEW_W, PREVIEW_H)
        self.set_child(spacer)

        self.picture = Gtk.Picture()
        self.picture.set_content_fit(Gtk.ContentFit.COVER)
        self.picture.set_can_shrink(True)
        self.picture.set_visible(False)
        self.add_overlay(self.picture)
        self.set_clip_overlay(self.picture, True)

        self.empty = box(V, 8, halign=CENTER, valign=CENTER)
        self.none_icon = icon("image", 56, ["empty-icon"])
        self.none_title = label("", ["empty-title"], xalign=0.5, ellipsize=True)
        self.none_text = label("", ["empty-text"], xalign=0.5, wrap=True)
        self.none_text.set_max_width_chars(40)
        self.none_text.set_justify(Gtk.Justification.CENTER)
        for w in (self.none_icon, self.none_title, self.none_text):
            self.empty.append(w)
        margins(self.empty, end=24, start=24)
        self.add_overlay(self.empty)

        self.badge = label("", ["badge"])
        self.badge.set_halign(START)
        self.badge.set_valign(END)
        self.badge.set_can_target(False)
        margins(self.badge, bottom=12, start=12)
        self.add_overlay(self.badge)

        self.spin = spinner(34)
        self.spin.set_halign(CENTER)
        self.spin.set_valign(CENTER)
        self.spin.set_visible(False)
        self.add_overlay(self.spin)
        self.show_none("No wallpaper yet", "", "mountains")

    def show_picture(self, filename: str) -> None:
        self.picture.set_filename(filename)
        self.picture.set_visible(True)
        self.empty.set_visible(False)

    def show_none(self, title: str, text: str, icon_name: str) -> None:
        set_icon(self.none_icon, icon_name)
        self.none_title.set_text(title)
        self.none_text.set_text(text)
        self.none_text.set_visible(bool(text))
        self.picture.set_visible(False)
        self.empty.set_visible(True)

    def set_badge(self, text: str) -> None:
        self.badge.set_text(text)
        self.badge.set_visible(bool(text))

    def set_busy(self, busy: bool) -> None:
        self.spin.set_visible(busy)
        self.spin.set_spinning(busy)
        for w in (self.picture, self.empty):
            w.set_opacity(0.5 if busy else 1.0)


class Thumb(Gtk.Button):
    """A small clickable preview in the "Recent" card."""

    def __init__(self, path: str, on_click) -> None:
        super().__init__()
        self.path = path
        self.add_css_class("thumb")
        self.set_overflow(Gtk.Overflow.HIDDEN)   # clip the picture to the rounded corners
        self.set_tooltip_text(os.path.basename(path))

        # The spacer fixes the size. The picture is an unmeasured overlay: it is stretched to the
        # spacer and cropped, instead of asking for its own (much larger) natural size.
        overlay = Gtk.Overlay()
        spacer = Gtk.Box()
        spacer.set_size_request(THUMB_W, THUMB_H)
        overlay.set_child(spacer)
        self.picture = Gtk.Picture()
        self.picture.set_content_fit(Gtk.ContentFit.COVER)
        self.picture.set_can_shrink(True)
        self.picture.set_visible(False)
        overlay.add_overlay(self.picture)
        overlay.set_clip_overlay(self.picture, True)
        self.placeholder = icon("film-strip" if wallpaper.kind_of(path) == "video" else "image", 26, ["empty-icon"])
        self.placeholder.set_halign(CENTER)
        self.placeholder.set_valign(CENTER)
        overlay.add_overlay(self.placeholder)
        self.set_child(overlay)
        self.connect("clicked", lambda *_: on_click(path))

    def set_thumb(self, filename: Optional[str]) -> None:
        if filename:
            self.picture.set_filename(filename)
            self.picture.set_visible(True)
            self.placeholder.set_visible(False)

    def set_current(self, current: bool) -> None:
        if current:
            self.add_css_class("current")
        else:
            self.remove_css_class("current")


class WallpaperPage(Page):
    key = "wallpaper"
    title = "Wallpaper"
    subtitle = "A looping video or a picture"
    icon_name = "image"
    tile = "wallpaper"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.cfg = config.load()
        self._busy = False
        self._again: dict = {}                 # changes made while an apply was still running
        self._running = False
        self._tools: set[str] = set()
        self._probed = False                   # True once _probe has reported back
        self._login: dict = {}
        self._quiet = False                    # True while the controls are set from the config
        self._thumbs: dict[str, Optional[str]] = {}   # finished previews: path -> JPEG (None: none possible)
        self._thumb_wait: set[str] = set()            # previews being made right now
        self._recent: dict[str, Thumb] = {}

        # ---- preview + file ----------------------------------------------------------------
        top = Card()
        pad = box(V, 12, ["card-pad"])
        self.preview = Preview()
        pad.append(self.preview)
        info = box(H, 10)
        names = box(V, 2, hexpand=True, valign=CENTER)
        self.name = label("", ["row-title"], ellipsize=True)
        self.detail = label("", ["row-sub"], ellipsize=True)
        names.append(self.name)
        names.append(self.detail)
        self.toggle_btn = button("Stop", icon_name="stop", on_click=lambda *_: self._toggle())
        self.choose_btn = button("Choose file…", icon_name="folder-open", css=["accent"], on_click=lambda *_: self.choose())
        for w in (names, self.toggle_btn, self.choose_btn):
            info.append(w)
        pad.append(info)
        self.note = label("", ["error-text"], wrap=True)
        self.note.set_visible(False)
        pad.append(self.note)
        top.add(pad)
        self.content.append(top)

        # ---- options --------------------------------------------------------------------------
        opts = Card("Options")
        lb = glass_list()
        self.fit = Segmented(FIT_OPTIONS, self.cfg["wallpaper"]["fit"], self._on_fit)
        row, _t, _s = setting_row("Scaling", "How it fills each monitor", self.fit)
        lb.append(row)
        self.pause_sw = switch()
        self.pause_sw.connect("notify::active", self._on_pause)
        row, _t, self.pause_sub = setting_row(
            "Pause in fullscreen", "Stops the video while a window is fullscreen, so games and films get the whole GPU.", self.pause_sw
        )
        lb.append(row)
        self.hwdec_sw = switch()
        self.hwdec_sw.connect("notify::active", self._on_hwdec)
        row, _t, self.hwdec_sub = setting_row(
            "Hardware decoding", "Let the GPU decode the video. Turn it off if the wallpaper stutters or glitches.", self.hwdec_sw
        )
        lb.append(row)
        opts.add(lb)
        self.content.append(opts)

        # ---- login ----------------------------------------------------------------------------
        login = Card("At login")
        ll = glass_list()
        side = box(H, 10, valign=CENTER)
        self.login_chip = chip("")
        self.login_btn = button("Set up", css=["accent"], on_click=lambda *_: self.setup_login())
        side.append(self.login_chip)
        side.append(self.login_btn)
        row, _t, self.login_sub = setting_row("Start it with Hyprland", "", side)
        ll.append(row)
        login.add(ll)
        self.content.append(login)

        # ---- recent ----------------------------------------------------------------------------
        self.recent_card = Card("Recent")
        rpad = box(V, 0, ["card-pad"])
        self.recent_flow = Gtk.FlowBox()
        self.recent_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.recent_flow.set_max_children_per_line(4)
        self.recent_flow.set_min_children_per_line(2)
        self.recent_flow.set_column_spacing(12)
        self.recent_flow.set_row_spacing(12)
        self.recent_flow.set_halign(START)
        rpad.append(self.recent_flow)
        self.recent_card.add(rpad)
        self.content.append(self.recent_card)

        self._render()

    # ---- lifecycle ----------------------------------------------------------------------------------
    def on_show(self) -> None:
        self.cfg = config.load()   # the installer may have imported your old wallpaper meanwhile
        self._render()
        self._probe()

    # ---- what is shown ------------------------------------------------------------------------------
    def _current(self) -> tuple[str, Optional[str], bool]:
        path = os.path.expanduser(str(self.cfg["wallpaper"].get("path") or ""))
        kind = wallpaper.kind_of(path) if path else None
        return path, kind, bool(path) and os.path.isfile(path)

    def _render(self) -> None:
        wp = self.cfg["wallpaper"]
        path, kind, exists = self._current()
        self.name.set_tooltip_text(path or None)

        self._quiet = True
        self.fit.set_value(wp["fit"])
        self.pause_sw.set_active(bool(wp["pause_fullscreen"]))
        self.hwdec_sw.set_active(bool(wp["hwdec"]))
        self._quiet = False
        video_only = bool(path) and kind != "video"   # for a picture these two do nothing
        for sw, sub in ((self.pause_sw, self.pause_sub), (self.hwdec_sw, self.hwdec_sub)):
            sw.set_sensitive(not video_only)
            sub.set_opacity(0.55 if video_only else 1.0)

        if not path:
            self.preview.show_none("No wallpaper yet", "Choose a looping video or a picture to get started.", "mountains")
            self.preview.set_badge("")
            self.name.set_text("Nothing selected")
            self.detail.set_text("Videos loop forever. Pictures stay as they are.")
        elif not exists:
            self.preview.show_none("File not found", paths.tilde(path), "warning-circle")
            self.preview.set_badge("")
            self.name.set_text(os.path.basename(path))
            self.detail.set_text("This file is missing. Choose another one.")
        else:
            kind_text = "Video · loops" if kind == "video" else "Picture"
            self.name.set_text(os.path.basename(path))
            self.detail.set_text(f"{kind_text} · {paths.tilde(os.path.dirname(path))}")
            self.preview.set_badge(kind_text)
            self._load_preview(path)
        self._render_state()
        self._render_recent()

    def _render_state(self) -> None:
        """Everything that depends on what is running / installed (filled in by _probe)."""
        path, kind, exists = self._current()
        base = os.path.basename(path)
        if not path:
            sub = "Choose a looping video or a picture"
        elif not exists:
            sub = "The saved file is missing"
        elif self._busy:
            sub = "Applying…"
        elif self._running:
            sub = f"{'Looping' if kind == 'video' else 'Showing'} {base}"
        else:
            sub = f"Stopped · {base}"
        self.set_subtitle(sub)

        playing = self._running and not self._busy
        _relabel(self.toggle_btn, "stop" if playing else "play", "Stop" if playing else "Play")
        self.toggle_btn.set_tooltip_text(
            "Stop the wallpaper for now. It comes back at the next login." if playing else "Start the saved wallpaper again"
        )
        self.toggle_btn.set_sensitive(exists and not self._busy)
        self.choose_btn.set_sensitive(not self._busy)

        # Missing tools are the most likely reason for "nothing happens", so say so.
        note = ""
        if self._probed and exists:
            if kind == "video" and "mpvpaper" not in self._tools:
                note = "mpvpaper isn't installed, so videos can't play. Install it, then press Play."
            elif kind == "image" and not ({"swaybg", "mpvpaper"} & self._tools):
                note = "Neither swaybg nor mpvpaper is installed, so pictures can't be shown."
        self.note.set_text(note)
        self.note.set_visible(bool(note))

        lg = self._login
        if not lg:
            self.login_chip.set_visible(False)
            self.login_btn.set_visible(False)
            self.login_sub.set_text("Checking your Hyprland config…")
            self.login_sub.set_visible(True)
        elif not lg.get("found"):
            self.login_chip.set_visible(True)
            set_chip(self.login_chip, "No Lua config", "warn")
            self.login_btn.set_visible(False)
            self.login_sub.set_text(f"{paths.tilde(lg.get('dir', ''))}/hyprland.lua wasn't found, so there is nothing to hook into.")
        elif lg.get("autostart"):
            self.login_chip.set_visible(True)
            set_chip(self.login_chip, "On", "ok")
            self.login_btn.set_visible(False)
            self.login_sub.set_text("Your wallpaper comes back every time Hyprland starts.")
        else:
            self.login_chip.set_visible(True)
            set_chip(self.login_chip, "Off", "warn")
            self.login_btn.set_visible(True)
            self.login_sub.set_text(
                "Adds an autostart entry to your Hyprland config. Any old wallpaper lines there are kept as comments."
            )

    # ---- previews --------------------------------------------------------------------------------------
    def _load_preview(self, path: str) -> None:
        self._request_thumb(path)   # does nothing when it is already made or being made
        self._show_thumb(path)

    def _request_thumb(self, path: str) -> None:
        if path in self._thumbs or path in self._thumb_wait:
            return
        self._thumb_wait.add(path)
        bg_action(lambda: thumbs.make(path), lambda res: self._thumb_ready(path, res))

    def _thumb_ready(self, path: str, result) -> None:
        self._thumb_wait.discard(path)
        filename = str(result) if isinstance(result, (str, Path)) else None   # None or Failed: no preview
        self._thumbs[path] = filename
        if path == self._current()[0]:
            self._show_thumb(path)
        widget = self._recent.get(path)
        if widget is not None:
            widget.set_thumb(filename)

    def _show_thumb(self, path: str) -> None:
        filename = self._thumbs.get(path)
        if filename:
            self.preview.show_picture(filename)
            return
        kind = wallpaper.kind_of(path)
        if path in self._thumb_wait:
            text = "Loading preview…"
        elif kind == "video" and self._probed and "ffmpeg" not in self._tools:
            text = "Install ffmpeg to see video previews. The wallpaper itself isn't affected."
        else:
            text = "No preview available"
        self.preview.show_none(os.path.basename(path), text, "film-strip" if kind == "video" else "image")

    def _render_recent(self) -> None:
        current = self._current()[0]
        items: list[str] = []
        for p in self.cfg["wallpaper"].get("recent", []):
            full = os.path.expanduser(str(p))
            if os.path.isfile(full) and full not in items:
                items.append(full)
        clear(self.recent_flow)
        self._recent = {}
        for p in items:
            thumb = Thumb(p, self.apply_path)
            thumb.set_current(p == current)
            self.recent_flow.append(thumb)
            parent = thumb.get_parent()
            if parent is not None:
                parent.set_focusable(False)   # the button inside is the focus target
            self._recent[p] = thumb
            if self._thumbs.get(p):
                thumb.set_thumb(self._thumbs[p])
            else:
                self._request_thumb(p)
        self.recent_card.set_visible(len(items) > 1)   # one entry would only repeat the preview

    # ---- finding out what is running ------------------------------------------------------------------
    def _probe(self) -> None:
        def work() -> dict:
            return {
                "login": hyprconf.status(paths.hypr_dir()),
                "running": bool(wallpaper.running()),
                "tools": {t for t in ("mpvpaper", "swaybg", "ffmpeg") if proc.have(t)},
            }

        bg_action(work, self._on_probe)

    def _on_probe(self, info) -> None:
        if not isinstance(info, dict):   # the probe raised; keep what we had
            return
        self._login = info["login"]
        self._running = info["running"]
        self._tools = info["tools"]
        self._probed = True
        self._render_state()
        path = self._current()[0]
        if path and self._thumbs.get(path) is None and path not in self._thumb_wait:
            self._show_thumb(path)   # the "no preview" text depends on whether ffmpeg exists

    # ---- choosing a file --------------------------------------------------------------------------------
    def _start_folder(self) -> Optional[str]:
        path = os.path.expanduser(str(self.cfg["wallpaper"].get("path") or ""))
        for candidate in (os.path.dirname(path) if path else "", "~/Videos", "~/Pictures", "~"):
            folder = os.path.expanduser(candidate)
            if folder and os.path.isdir(folder):
                return folder
        return None

    def choose(self) -> None:
        dialog = Gtk.FileDialog()
        dialog.set_title("Choose a wallpaper")
        dialog.set_modal(True)

        everything = Gtk.FileFilter()
        everything.set_name("Videos and pictures")
        videos = Gtk.FileFilter()
        videos.set_name("Videos")
        pictures = Gtk.FileFilter()
        pictures.set_name("Pictures")
        for ext in sorted(wallpaper.VIDEO_EXT):
            videos.add_suffix(ext.lstrip("."))
            everything.add_suffix(ext.lstrip("."))
        for ext in sorted(wallpaper.IMAGE_EXT):
            pictures.add_suffix(ext.lstrip("."))
            everything.add_suffix(ext.lstrip("."))
        filters = Gio.ListStore.new(Gtk.FileFilter)
        for f in (everything, videos, pictures):
            filters.append(f)
        dialog.set_filters(filters)
        dialog.set_default_filter(everything)
        start = self._start_folder()
        if start:
            dialog.set_initial_folder(Gio.File.new_for_path(start))
        dialog.open(self.win, None, self._chosen)

    def _chosen(self, dialog: Gtk.FileDialog, result) -> None:
        try:
            chosen = dialog.open_finish(result)
        except GLib.Error:
            return   # cancelled
        path = chosen.get_path() if chosen is not None else None
        if path:
            self.apply_path(path)

    # ---- applying ----------------------------------------------------------------------------------------
    def apply_path(self, path: str) -> None:
        path = os.path.expanduser(path)
        if wallpaper.kind_of(path) is None:
            self.toast("That file type isn't supported. Pick a video or a picture.", error=True)
            return
        self._request_thumb(path)   # start the preview now, while the wallpaper is being applied
        self._apply({"path": path}, announce=True)

    def _save(self) -> None:
        try:
            config.save(self.cfg)
        except OSError as exc:
            self.toast(f"Couldn't save the settings: {exc.strerror or exc}", error=True)

    def _apply(self, changes: dict, announce: bool = False) -> None:
        """Apply the saved wallpaper with `changes` on top. Nothing is saved unless it worked."""
        if self._busy:
            self._again.update(changes)   # run once more, with everything asked for meanwhile
            return
        wp = {**self.cfg["wallpaper"], **changes}
        if not wp.get("path"):
            self.cfg["wallpaper"].update(changes)   # nothing to show yet: just remember the choice
            self._save()
            return

        self._busy = True
        self.preview.set_busy(True)
        self._render_state()
        known = list(self.cfg.get("last_monitors") or [])

        def work():
            outputs = wallpaper.detect_outputs({"last_monitors": known})
            return outputs, wallpaper.apply(wp, outputs)

        def done(result) -> None:
            self._busy = False
            self.preview.set_busy(False)
            if isinstance(result, tuple):
                outputs, res = result
            else:   # the worker raised
                outputs, res = [], wallpaper.ApplyResult(False, message_of(result) or "Something went wrong.")
            if res.ok:
                self.cfg["wallpaper"].update(wp)
                config.push_recent(self.cfg, wp["path"])
                if outputs:
                    self.cfg["last_monitors"] = outputs
                self._save()
                self._running = True
                if announce:
                    self.toast("Wallpaper applied")
            else:
                self.toast(res.message or "Couldn't apply the wallpaper.", error=True)
            pending, self._again = self._again, {}
            self._render()     # puts the controls back to what is actually saved
            self._probe()
            if pending:
                self._apply(pending)

        bg_action(work, done)

    def _toggle(self) -> None:
        if self._busy:
            return
        if self._running:
            def stopped(_res) -> None:
                self._running = False
                self._render_state()
                self._probe()

            bg_action(wallpaper.stop_all, stopped)
        else:
            self._apply({}, announce=False)

    # ---- the options ---------------------------------------------------------------------------------------
    def _on_fit(self, value: str) -> None:
        self._apply({"fit": value})

    def _on_hwdec(self, sw: Gtk.Switch, _pspec) -> None:
        if not self._quiet:
            self._apply({"hwdec": sw.get_active()})

    def _on_pause(self, sw: Gtk.Switch, _pspec) -> None:
        if self._quiet:
            return
        on = sw.get_active()
        self.cfg["wallpaper"]["pause_fullscreen"] = on
        self._save()
        if self._running and self._current()[1] == "video":
            bg(lambda: wallpaper.ensure_watcher(on))   # starts or stops the fullscreen watcher

    # ---- login ------------------------------------------------------------------------------------------------
    def setup_login(self) -> None:
        bin_path = paths.launcher_path()
        if not bin_path:
            self.toast("Run ./install.sh first: Hyprland needs the glass-settings launcher to call.", error=True)
            return
        self.login_btn.set_sensitive(False)

        def done(result) -> None:
            self.login_btn.set_sensitive(True)
            if isinstance(result, hyprconf.Report):
                if result.ok:
                    self.toast("Autostart added to your Hyprland config")
                else:
                    self.toast(" ".join(result.warnings) or "Couldn't change the Hyprland config.", error=True)
            else:
                self.toast(message_of(result) or "Couldn't change the Hyprland config.", error=True)
            self._probe()

        bg_action(lambda: hyprconf.setup(paths.hypr_dir(), bin_path), done)
