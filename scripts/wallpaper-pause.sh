#!/usr/bin/env bash
# Pauses the mpvpaper instance of any monitor that has a fullscreen window.
# Requires: socat, jq

resume_all() {
    pkill -CONT -x mpvpaper 2>/dev/null || true
}
trap resume_all EXIT INT TERM

update() {
    local clients mons mon ws full
    clients=$(hyprctl clients -j 2>/dev/null) || return
    mons=$(hyprctl monitors -j 2>/dev/null) || return
    while IFS=$'\t' read -r mon ws; do
        [ -n "$mon" ] || continue
        full=$(jq -r --argjson ws "${ws:-0}" '
            [ .[] | select(.mapped != false)
                  | select(.workspace.id == $ws)
                  | select(.fullscreen == 2 or (.fullscreen == true and .fullscreenMode == 2)) ]
            | length' <<<"$clients")
        if [ "${full:-0}" -gt 0 ]; then
            pkill -STOP -f "^mpvpaper .* $mon "
        else
            pkill -CONT -f "^mpvpaper .* $mon "
        fi
    done < <(jq -r '.[] | "\(.name)\t\(.activeWorkspace.id)"' <<<"$mons")
}

update
socat -U - "UNIX-CONNECT:$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock" |
while IFS= read -r line; do
    case "${line%%>>*}" in
        fullscreen|workspace|workspacev2|focusedmon|focusedmonv2|openwindow|closewindow|movewindow|movewindowv2|moveworkspace|moveworkspacev2|monitoradded|monitoraddedv2|monitorremoved|monitorremovedv2)
            update
            ;;
    esac
done
