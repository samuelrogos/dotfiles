#!/usr/bin/env bash
# Glass Settings installer. Everything goes into your home folder; nothing here needs sudo.
set -euo pipefail

SRC=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)

PREFIX=
NO_HYPR=0
DRY_RUN=0
ASSUME_YES=0

usage() {
    cat <<'EOF'
Install Glass Settings for your user (no sudo needed).

Usage: ./install.sh [options]

  --prefix DIR   install under DIR instead of ~/.local
                 (launcher in DIR/bin, app files in DIR/share)
  --no-hypr      don't touch your Hyprland config
  -y, --yes      don't ask before editing your Hyprland config
  --dry-run      check everything and show what would change, but write nothing
  -h, --help     show this text
EOF
}

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    B=$'\e[1m'; DIM=$'\e[2m'; GRN=$'\e[32m'; YEL=$'\e[33m'; RED=$'\e[31m'; OFF=$'\e[0m'
else
    B=; DIM=; GRN=; YEL=; RED=; OFF=
fi
say()  { printf '%s\n' "$*"; }
step() { printf '\n%s%s%s\n' "$B" "$*" "$OFF"; }
ok()   { printf '  %s✓%s %s\n' "$GRN" "$OFF" "$*"; }
miss() { printf '  %s–%s %s\n' "$YEL" "$OFF" "$*"; }
warn() { printf '%s!%s %s\n' "$YEL" "$OFF" "$*" >&2; }
die()  { printf '%s✗%s %s\n' "$RED" "$OFF" "$*" >&2; exit 1; }
# shellcheck disable=SC2088  # the ~ is for display, not for expansion
show() { case $1 in "$HOME"/*) printf '~/%s' "${1#"$HOME"/}" ;; *) printf '%s' "$1" ;; esac; }

while [ $# -gt 0 ]; do
    case $1 in
        --prefix)   [ $# -ge 2 ] || die "--prefix needs a folder"; PREFIX=$2; shift 2 ;;
        --prefix=*) PREFIX=${1#*=}; shift ;;
        --no-hypr)  NO_HYPR=1; shift ;;
        -y|--yes)   ASSUME_YES=1; shift ;;
        --dry-run)  DRY_RUN=1; shift ;;
        -h|--help)  usage; exit 0 ;;
        *)          usage >&2; die "unknown option: $1" ;;
    esac
done

if [ "$(id -u)" -eq 0 ] && [ -z "${GLASS_ALLOW_ROOT:-}" ]; then
    die "Run this as your normal user, without sudo. It installs into your home folder and edits your own Hyprland config."
fi
[ -f "$SRC/glass_settings/__main__.py" ] || die "Run install.sh from inside the unpacked glass-settings folder."

# --- where things go --------------------------------------------------------------------------------

if [ -n "$PREFIX" ]; then
    case $PREFIX in /*) ;; *) PREFIX=$PWD/$PREFIX ;; esac
    BIN_DIR=$PREFIX/bin
    DATA_HOME=$PREFIX/share
else
    BIN_DIR=$HOME/.local/bin
    DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
fi
APP_HOME=$DATA_HOME/glass-settings
LAUNCHER=$BIN_DIR/glass-settings
DESKTOP_FILE=$DATA_HOME/applications/dev.glass.Settings.desktop
ICON_DIR=$DATA_HOME/icons/hicolor/scalable/apps
HYPR_DIR=${GLASS_HYPR_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/hypr}
BACKUP_DIR=${XDG_STATE_HOME:-$HOME/.local/state}/glass-settings/backups/$(date +%Y%m%d-%H%M%S)
VERSION=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$SRC/glass_settings/__init__.py")

# The system Python is the one pacman gave PyGObject and GTK 4. GLASS_SETTINGS_PYTHON=/path/to/python
# picks another one, and the launcher then remembers it.
BAKED_PY=${GLASS_SETTINGS_PYTHON:-}
PY=${BAKED_PY:-/usr/bin/python3}
[ -x "$PY" ] || PY=$(command -v python3 || true)
[ -n "$PY" ] || die "python3 isn't installed.   sudo pacman -S python python-gobject gtk4"

# These end up inside a shell script and a .desktop Exec= line, so keep them boring.
case $APP_HOME$LAUNCHER$BAKED_PY in
    *\'*|*\"*|*\\*|*%*|*$'\n'*) die "A path here contains a quote, backslash, % or newline, which isn't supported. Pick another --prefix." ;;
esac

# --- requirements ------------------------------------------------------------------------------------

step "Checking what's installed"

PROBE='
import sys
if sys.version_info < (3, 10):
    print("old-python"); raise SystemExit
try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
except Exception:
    print("no-gtk"); raise SystemExit
if (Gtk.get_major_version(), Gtk.get_minor_version()) < (4, 10):
    print("old-gtk"); raise SystemExit
print("ok %d.%d GTK %d.%d" % (sys.version_info[0], sys.version_info[1], Gtk.get_major_version(), Gtk.get_minor_version()))
'
probe=$("$PY" -c "$PROBE" 2>/dev/null || true)
case $probe in
    ok*)        ok "Python ${probe#ok }" ;;
    old-python) die "Python 3.10 or newer is needed (found $("$PY" --version 2>&1))." ;;
    old-gtk)    die "GTK 4.10 or newer is needed.   sudo pacman -Syu gtk4" ;;
    *)          die "Python can't load GTK 4 here.   sudo pacman -S python-gobject gtk4" ;;
esac

MISSING_PKGS=()
MISSING_AUR=()
check_tool() {   # command, package, what it is for
    if command -v "$1" >/dev/null 2>&1; then
        ok "$1   ${DIM}$3${OFF}"
    else
        miss "$1 not found   ${DIM}$3 (package: $2)${OFF}"
        if [ "$2" = mpvpaper ]; then MISSING_AUR+=("$2"); else MISSING_PKGS+=("$2"); fi
    fi
}
check_tool nmcli        networkmanager "Wi-Fi page"
check_tool bluetoothctl bluez-utils    "Bluetooth page"
check_tool pactl        libpulse       "Sound page (with pipewire-pulse or PulseAudio running)"
check_tool mpvpaper     mpvpaper       "video wallpapers"
check_tool swaybg       swaybg         "picture wallpapers (mpvpaper is used if it's missing)"
check_tool ffmpeg       ffmpeg         "preview pictures for video wallpapers"
check_tool hyprctl      hyprland       "monitor detection and pause-in-fullscreen"
if [ ${#MISSING_PKGS[@]} -gt 0 ] || [ ${#MISSING_AUR[@]} -gt 0 ]; then
    say "  ${DIM}Nothing above is needed to install. A page just says what it's missing until you add it:${OFF}"
    [ ${#MISSING_PKGS[@]} -eq 0 ] || say "  ${DIM}sudo pacman -S ${MISSING_PKGS[*]}${OFF}"
    [ ${#MISSING_AUR[@]} -eq 0 ] || say "  ${DIM}yay -S ${MISSING_AUR[*]}   (AUR)${OFF}"
fi

# --- copy the files ---------------------------------------------------------------------------------

install_files() {
    [ "$(basename -- "$APP_HOME")" = glass-settings ] || die "Refusing to install into $APP_HOME"
    install -d -m 755 "$APP_HOME" "$BIN_DIR" "$(dirname -- "$DESKTOP_FILE")" "$ICON_DIR"

    # A fresh copy each time, so modules deleted in a newer version don't linger.
    local fresh=$APP_HOME/.glass_settings.new line tmp
    rm -rf "$fresh"
    cp -R "$SRC/glass_settings" "$fresh"
    find "$fresh" -name __pycache__ -type d -prune -exec rm -rf {} +
    find "$fresh" -type d -exec chmod 755 {} +
    find "$fresh" -type f -exec chmod 644 {} +
    rm -rf "$APP_HOME/glass_settings"
    mv "$fresh" "$APP_HOME/glass_settings"
    install -m 755 "$SRC/uninstall.sh" "$APP_HOME/uninstall.sh"

    # The launcher is a copy of bin/glass-settings that knows where the app files are.
    tmp=$(mktemp "$BIN_DIR/.glass-settings.XXXXXX")
    while IFS= read -r line || [ -n "$line" ]; do
        case $line in
            'APP_HOME="@APP_HOME@"') printf "APP_HOME='%s'\n" "$APP_HOME" ;;
            'PYTHON="@PYTHON@"') printf "PYTHON='%s'\n" "$BAKED_PY" ;;
            *) printf '%s\n' "$line" ;;
        esac
    done < "$SRC/bin/glass-settings" > "$tmp"
    chmod 755 "$tmp"
    mv -f "$tmp" "$LAUNCHER"

    # The menu entry points at the launcher by full path, so it works even if ~/.local/bin isn't in PATH.
    local exec_path=$LAUNCHER
    case $exec_path in *[[:space:]]*) exec_path="\"$exec_path\"" ;; esac
    tmp=$(mktemp "$(dirname -- "$DESKTOP_FILE")/.glass-settings.XXXXXX")
    while IFS= read -r line || [ -n "$line" ]; do
        case $line in
            'Exec=@BIN@') printf 'Exec=%s\n' "$exec_path" ;;
            *) printf '%s\n' "$line" ;;
        esac
    done < "$SRC/data/dev.glass.Settings.desktop" > "$tmp"
    chmod 644 "$tmp"
    mv -f "$tmp" "$DESKTOP_FILE"

    install -m 644 "$SRC/data/dev.glass.Settings.svg" "$ICON_DIR/dev.glass.Settings.svg"

    # Only needed if a cache already exists for this icon folder; otherwise GTK just scans it.
    local icon_root=$DATA_HOME/icons/hicolor
    if [ -f "$icon_root/icon-theme.cache" ] && command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t -f "$icon_root" || true
    fi
}

if [ "$DRY_RUN" -eq 1 ]; then
    step "Would install Glass Settings $VERSION (dry run: nothing is written)"
else
    step "Installing Glass Settings $VERSION"
    install_files
fi
say "  app files   $(show "$APP_HOME")"
say "  launcher    $(show "$LAUNCHER")"
say "  menu entry  $(show "$DESKTOP_FILE")"

# --- Hyprland ------------------------------------------------------------------------------------------

# The app's own command line: the installed copy, or the unpacked one during a dry run.
gs() {
    if [ "$DRY_RUN" -eq 1 ]; then
        PYTHONDONTWRITEBYTECODE=1 PYTHONSAFEPATH=1 PYTHONPATH="$SRC${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m glass_settings "$@"
    else
        "$LAUNCHER" "$@"
    fi
}
indent() { sed 's/^/  /'; }

HYPR_NOTE=
hyprland_step() {
    step "Hyprland config ($(show "$HYPR_DIR"))"
    if [ "$NO_HYPR" -eq 1 ]; then
        say "  Skipped (--no-hypr). Whenever you want it:   glass-settings --setup-hyprland"
        HYPR_NOTE=skipped
        return
    fi
    if [ ! -f "$HYPR_DIR/hyprland.lua" ]; then
        warn "No hyprland.lua there. Glass Settings only wires itself into a Lua-based Hyprland config; the app itself works without it."
        HYPR_NOTE=missing
        return
    fi

    # Find out what would change first (this writes nothing).
    local preview rc=0 ask=0
    preview=$(gs --setup-hyprland --bin "$LAUNCHER" --dry-run --backup-dir "$BACKUP_DIR" 2>&1) || rc=$?
    if [ $rc -eq 0 ] && printf '%s' "$preview" | grep -q 'nothing to do'; then
        printf '%s\n' "$preview" | indent
        HYPR_NOTE=ready
        return
    fi
    if [ "$DRY_RUN" -eq 0 ] && [ "$ASSUME_YES" -eq 0 ] && [ -t 0 ]; then ask=1; fi
    if [ "$DRY_RUN" -eq 1 ] || [ $ask -eq 1 ]; then
        printf '%s\n' "$preview" | indent
    fi
    if [ "$DRY_RUN" -eq 1 ]; then
        HYPR_NOTE=dry
        return
    fi
    if [ $ask -eq 1 ]; then
        printf '\n  Make these changes? %s[Y/n]%s ' "$B" "$OFF"
        local reply=
        read -r reply || reply=n
        case $reply in
            [nN]*) say "  OK. Your Hyprland config is untouched. Whenever you want it:   glass-settings --setup-hyprland"
                   HYPR_NOTE=declined
                   return ;;
        esac
        printf '\n'
    fi

    rc=0
    gs --setup-hyprland --bin "$LAUNCHER" --backup-dir "$BACKUP_DIR" 2>&1 | indent || rc=$?   # pipefail: rc is gs's status
    if [ $rc -eq 0 ]; then
        HYPR_NOTE=applied
    else
        HYPR_NOTE=partial
        warn "Some of that didn't go through (see above). The app is installed and works; retry later with glass-settings --setup-hyprland, or undo with uninstall.sh."
    fi
}
hyprland_step

# --- what now -------------------------------------------------------------------------------------------

if [ "$DRY_RUN" -eq 1 ]; then
    printf '\n%sDry run finished. Nothing was written.%s\n' "$B" "$OFF"
    exit 0
fi

printf '\n%sDone.%s\n' "$B" "$OFF"
n=1
if [ "$HYPR_NOTE" = applied ] || [ "$HYPR_NOTE" = ready ]; then
    say "  $n. Reload Hyprland so the window rules apply:   hyprctl reload"
    n=$((n + 1))
fi
say "  $n. Open it from your app launcher (\"Glass Settings\") or run:   glass-settings"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) warn "$(show "$BIN_DIR") isn't in your PATH, so typing glass-settings won't work yet. The menu entry and your Hyprland config use the full path, so they're fine." ;;
esac
say ""
say "  ${DIM}Optional keybind, in keybinds.lua:   hl.bind(mainMod .. \" + I\", hl.dsp.exec_cmd(\"$LAUNCHER\"))${OFF}"
say "  ${DIM}To remove everything later:        $(show "$APP_HOME")/uninstall.sh${OFF}"
