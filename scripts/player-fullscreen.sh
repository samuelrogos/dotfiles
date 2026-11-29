#!/usr/bin/env bash
# Closes the eww media miniplayer when the monitor it's open on enters fullscreen.
# Requires: socat, jq, hyprctl, eww

set -u

SCREEN_STATE=/tmp/eww-player-screen
MON_STATE=/tmp/eww-player-monitor
LOCK_FILE="${XDG_RUNTIME_DIR:-/tmp}/player-fullscreen.lock"

# Fallback reverse mapping of toggle-player.sh's SCREEN table
declare -A SCREEN_TO_MON=( [1]="DP-1" [2]="DP-2" [0]="HDMI-A-1" )

# Ensure only one watcher runs at a time
exec 9>"$LOCK_FILE"
flock -n 9 || exit 0

check_fullscreen() {
    eww active-windows 2>/dev/null | grep -q '^player' || return 0

    local mon screen clients mons ws full
    mon=$(cat "$MON_STATE" 2>/dev/null || true)
    if [ -z "$mon" ]; then
        screen=$(cat "$SCREEN_STATE" 2>/dev/null || true)
        mon=${SCREEN_TO_MON[$screen]:-}
    fi

    clients=$(hyprctl clients -j 2>/dev/null) || return 0
    mons=$(hyprctl monitors -j 2>/dev/null) || return 0

    if [ -n "$mon" ]; then
        ws=$(jq -r --arg m "$mon" '.[] | select(.name == $m) | .activeWorkspace.id' <<<"$mons")
    else
        ws=$(jq -r '.[] | select(.focused) | .activeWorkspace.id' <<<"$mons")
    fi
    [ -n "$ws" ] || return 0

    full=$(jq -r --argjson ws "${ws:-0}" '
        [ .[] | select(.mapped != false)
              | select(.workspace.id == $ws)
              | select(.fullscreen == 2 or (.fullscreen == true and .fullscreenMode == 2)) ]
        | length' <<<"$clients")

    if [ "${full:-0}" -gt 0 ]; then
        eww close player 2>/dev/null || true
        eww update popup-open=false 2>/dev/null || true
    fi
}

check_fullscreen

socat -U - "UNIX-CONNECT:$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock" |
while IFS= read -r line; do
    case "${line%%>>*}" in
        fullscreen|workspace|workspacev2|openwindow|movewindow|movewindowv2|moveworkspace|moveworkspacev2)
            check_fullscreen
            ;;
    esac
done
