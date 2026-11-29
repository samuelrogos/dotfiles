"""Command line entry point: GUI by default, plus a few non-GUI helpers."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import APP_NAME, __version__

PAGES = ("wifi", "bluetooth", "sound", "wallpaper", "appearance", "animations", "waybar", "input", "power", "shortcuts", "about")


def _print_report(rep) -> None:
    for line in rep.actions:
        print(" -", line)
    for line in rep.warnings:
        print(" !", line)
    if not rep.actions and not rep.warnings:
        print(" - nothing to do (already up to date)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="glass-settings", description=f"{APP_NAME}: Wi-Fi, Bluetooth, sound, wallpaper, appearance, input and shortcuts.")
    ap.add_argument("--page", choices=PAGES, help="open on this page")
    ap.add_argument("--restore-wallpaper", action="store_true", help="apply the saved wallpaper and exit (used at login)")
    ap.add_argument("--stop-wallpaper", action="store_true", help="stop the wallpaper processes and exit")
    ap.add_argument("--stop-watcher", action="store_true",
                    help="stop only the fullscreen-pause helper (the wallpaper keeps playing) and exit")
    ap.add_argument("--watch-fullscreen", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--setup-hyprland", action="store_true", help="wire autostart + window rules into ~/.config/hypr")
    ap.add_argument("--remove-hyprland", action="store_true", help="undo --setup-hyprland")
    ap.add_argument("--dry-run", action="store_true", help="with --setup/--remove-hyprland: show what would change")
    ap.add_argument("--bin", help="path of the installed glass-settings launcher (for the generated Lua)")
    ap.add_argument("--backup-dir", help="with --setup-hyprland: copy each file here before it is changed")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    args = ap.parse_args(argv)

    if args.watch_fullscreen:
        from . import watcher
        return watcher.run()

    if args.restore_wallpaper:
        from . import wallpaper
        res = wallpaper.restore()
        if res.message:
            print(res.message, file=sys.stderr if not res.ok else sys.stdout)
        return 0 if res.ok else 1

    if args.stop_wallpaper:
        from . import wallpaper
        wallpaper.stop_all()
        return 0

    if args.stop_watcher:
        from . import wallpaper
        wallpaper.ensure_watcher(False)   # the watcher resumes any paused wallpaper on its way out
        return 0

    if args.setup_hyprland or args.remove_hyprland:
        from . import hyprconf, paths
        try:
            if args.remove_hyprland:
                rep = hyprconf.remove(paths.hypr_dir(), dry_run=args.dry_run)
            else:
                bin_path = paths.launcher_path(args.bin)
                if not bin_path:
                    print("Can't find the glass-settings launcher. Pass --bin /path/to/glass-settings.", file=sys.stderr)
                    return 2
                backup_dir = Path(args.backup_dir).expanduser() if args.backup_dir else None
                rep = hyprconf.setup(paths.hypr_dir(), bin_path, dry_run=args.dry_run, backup_dir=backup_dir)
        except OSError as e:
            print(f"glass-settings: couldn't update the Hyprland config: {e}", file=sys.stderr)
            return 1
        _print_report(rep)
        return 0 if rep.ok else 1

    from .ui.app import run
    return run(start_page=args.page)


if __name__ == "__main__":
    sys.exit(main())
