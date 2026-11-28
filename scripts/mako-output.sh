#!/usr/bin/env bash
# Routes mako notifications to the highest-priority monitor without a fullscreen window.
# Priority: DP-2 -> DP-1 -> HDMI-A-1
# Requires: socat, jq, hyprctl, makoctl

set -u

PRIORITY=("DP-2" "DP-1" "HDMI-A-1")
MAKO_CONF="${XDG_CONFIG_HOME:-$HOME/.config}/mako/config"
LOCK_FILE="${XDG_RUNTIME_DIR:-/tmp}/mako-output.lock"

# Ensure only one watcher runs at a time
exec 9>"$LOCK_FILE"
flock -n 9 || exit 0

last_output=""

pick_output() {
    local clients mons mon ws full fallback=""
    clients=$(hyprctl clients -j 2>/dev/null) || return 1
    mons=$(hyprctl monitors -j 2>/dev/null) || return 1

    for mon in "${PRIORITY[@]}"; do
        ws=$(jq -r --arg m "$mon" '.[] | select(.name == $m) | .activeWorkspace.id' <<<"$mons")
        [ -n "$ws" ] || continue
        [ -n "$fallback" ] || fallback="$mon"

        full=$(jq -r --argjson ws "${ws:-0}" '
            [ .[] | select(.mapped != false)
                  | select(.workspace.id == $ws)
                  | select(.fullscreen == 2 or (.fullscreen == true and .fullscreenMode == 2)) ]
            | length' <<<"$clients")

        if [ "${full:-0}" -eq 0 ]; then
            echo "$mon"
            return 0
        fi
    done

    # All priority monitors have a fullscreen app: fall back to highest-priority connected monitor
    [ -n "$fallback" ] && echo "$fallback"
}

apply_output() {
    local target tmp
    target=$(pick_output) || return
    [ -n "$target" ] || return
    [ "$target" = "$last_output" ] && return
    [ -f "$MAKO_CONF" ] || return

    tmp=$(mktemp "${MAKO_CONF}.XXXXXX") || return
    if grep -q '^output=' "$MAKO_CONF"; then
        sed "s|^output=.*|output=$target|" "$MAKO_CONF" >"$tmp"
    else
        { printf 'output=%s\n' "$target"; cat "$MAKO_CONF"; } >"$tmp"
    fi
    mv -f "$tmp" "$MAKO_CONF"

    last_output="$target"
    makoctl reload >/dev/null 2>&1 || true
}

apply_output

socat -U - "UNIX-CONNECT:$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock" |
while IFS= read -r line; do
    case "${line%%>>*}" in
        fullscreen|workspace|workspacev2|focusedmon|focusedmonv2|openwindow|closewindow|movewindow|movewindowv2|moveworkspace|moveworkspacev2|monitoradded|monitoraddedv2|monitorremoved|monitorremovedv2)
            apply_output
            ;;
    esac
done
