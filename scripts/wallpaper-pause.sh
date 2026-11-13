#!/usr/bin/env bash
# Pauses the mpvpaper instance of any monitor that has a fullscreen window.
# Requires: socat, jq

MONITORS=(DP-1 DP-2)

update() {
    local clients mons mon ws full
    clients=$(hyprctl clients -j)
    mons=$(hyprctl monitors -j)
    for mon in "${MONITORS[@]}"; do
        ws=$(jq -r --arg m "$mon" '.[] | select(.name==$m) | .activeWorkspace.id' <<<"$mons")
            full=$(jq -r --argjson ws "${ws:-0}" '
            [ .[] | select(.workspace.id==$ws)
                  | select(.fullscreen==2 or (.fullscreen==true and .fullscreenMode==2)) ]
            | length' <<<"$clients")
        if [ "${full:-0}" -gt 0 ]; then
            pkill -STOP -f "^mpvpaper .* $mon "
        else
            pkill -CONT -f "^mpvpaper .* $mon "
        fi
    done
}

update
socat -U - "UNIX-CONNECT:$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock" |
while read -r _; do update; done