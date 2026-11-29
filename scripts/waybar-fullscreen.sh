#!/usr/bin/env bash
# Runs one Waybar instance per monitor and hides/shows only the bar on a monitor
# entering/exiting true fullscreen via SIGUSR1 so Hyprland plays Waybar's layer
# animation (e.g. `slide top` / `slide bottom`) instead of just fading behind the window.
#
# Usage:
#   waybar-fullscreen.sh            # start (no-op if already running)
#   waybar-fullscreen.sh --restart  # restart watcher and all per-monitor bars

set -u

RUNTIME="${XDG_RUNTIME_DIR:-/tmp}"
CONF_DIR="$RUNTIME/waybar-monitors"
LOCK_FILE="$RUNTIME/waybar-fullscreen.lock"
PID_FILE="$RUNTIME/waybar-fullscreen.pid"
BASE_CFG="${XDG_CONFIG_HOME:-$HOME/.config}/waybar/config.jsonc"
BASE_STYLE="${XDG_CONFIG_HOME:-$HOME/.config}/waybar/style.css"

RESTART=0
if [ "${1:-}" = "--restart" ]; then
    RESTART=1
fi

if [ "$RESTART" -eq 1 ]; then
    if [ -f "$PID_FILE" ]; then
        old_pid=$(cat "$PID_FILE" 2>/dev/null || true)
        if [ -n "$old_pid" ] && [ "$old_pid" != "$$" ] && kill -0 "$old_pid" 2>/dev/null; then
            kill "$old_pid" 2>/dev/null || true
            for _ in 1 2 3 4 5 6 7 8 9 10; do
                kill -0 "$old_pid" 2>/dev/null || break
                sleep 0.05
            done
        fi
    fi
    pkill -x waybar 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pgrep -x waybar >/dev/null 2>&1 || break
        sleep 0.05
    done
fi

# Ensure only one watcher runs at a time
exec 9>"$LOCK_FILE"
flock -n 9 || exit 0
echo "$$" > "$PID_FILE"

mkdir -p "$CONF_DIR"

declare -A BAR_PID=()
declare -A BAR_HIDDEN=()

spawn_bar() {
    local mon="$1"
    local pid="${BAR_PID[$mon]:-}"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        return 0
    fi
    local cfg="$CONF_DIR/${mon}.jsonc"
    # Use "overlay" layer so Waybar remains visible above a fullscreening window while
    # Hyprland plays its slide-out animation; SIGUSR1 unmaps it immediately on fullscreen.
    printf '{\n    "layer": "overlay",\n    "output": "%s",\n    "include": ["%s"]\n}\n' "$mon" "$BASE_CFG" > "$cfg"
    if [ -f "$BASE_STYLE" ]; then
        waybar -c "$cfg" -s "$BASE_STYLE" >/dev/null 2>&1 &
    else
        waybar -c "$cfg" >/dev/null 2>&1 &
    fi
    BAR_PID[$mon]=$!
    BAR_HIDDEN[$mon]=0
}

stop_bar() {
    local mon="$1"
    local pid="${BAR_PID[$mon]:-}"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        kill "$pid" 2>/dev/null || true
    fi
    unset "BAR_PID[$mon]"
    unset "BAR_HIDDEN[$mon]"
}

sync_bars() {
    local mons clients
    mons=$(hyprctl monitors -j 2>/dev/null) || return 0
    clients=$(hyprctl clients -j 2>/dev/null) || return 0

    local active_mons=()
    local line mon ws
    while IFS=$'\t' read -r mon ws; do
        [ -n "$mon" ] || continue
        active_mons+=("$mon")
        spawn_bar "$mon"

        local full
        full=$(jq -r --argjson ws "${ws:-0}" '
            [ .[] | select(.mapped != false)
                  | select(.workspace.id == $ws)
                  | select(.fullscreen == 2 or (.fullscreen == true and .fullscreenMode == 2)) ]
            | length' <<<"$clients" 2>/dev/null || echo 0)

        local hidden="${BAR_HIDDEN[$mon]:-0}"
        local pid="${BAR_PID[$mon]:-}"
        if [ "${full:-0}" -gt 0 ] && [ "$hidden" -eq 0 ]; then
            if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
                kill -SIGUSR1 "$pid" 2>/dev/null || true
                BAR_HIDDEN[$mon]=1
            fi
        elif [ "${full:-0}" -eq 0 ] && [ "$hidden" -eq 1 ]; then
            if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
                kill -SIGUSR1 "$pid" 2>/dev/null || true
                BAR_HIDDEN[$mon]=0
            fi
        fi
    done < <(jq -r '.[] | "\(.name)\t\(.activeWorkspace.id // 0)"' <<<"$mons" 2>/dev/null)

    # Stop bars for disconnected monitors
    for mon in "${!BAR_PID[@]}"; do
        local keep=0
        for am in "${active_mons[@]}"; do
            if [ "$am" = "$mon" ]; then
                keep=1
                break
            fi
        done
        if [ "$keep" -eq 0 ]; then
            stop_bar "$mon"
        fi
    done
}

# Kill any legacy single-process waybar started outside this script
pkill -x waybar 2>/dev/null || true
for _ in 1 2 3 4 5 6; do
    pgrep -x waybar >/dev/null 2>&1 || break
    sleep 0.05
done

sync_bars

SOCK="$RUNTIME/hypr/${HYPRLAND_INSTANCE_SIGNATURE:-}/.socket2.sock"
if [ ! -S "$SOCK" ]; then
    exit 0
fi

socat -U - "UNIX-CONNECT:$SOCK" |
while IFS= read -r line; do
    case "${line%%>>*}" in
        fullscreen|workspace|workspacev2|openwindow|closewindow|movewindow|movewindowv2|moveworkspace|moveworkspacev2|monitoradded|monitorremoved)
            sync_bars
            ;;
    esac
done
