#!/usr/bin/env bash
# ~/.config/hypr/scripts/hyprlock-media.sh
# Lightweight helper for hyprlock Eww-style liquid-glass miniplayer.
# Priority matches waybar/eww/keybinds: Spotify first, any other MPRIS player as fallback.

PLAYERS="spotify,%any"
CACHE="$HOME/.cache/hyprlock-cover"
mkdir -p "$CACHE"

IM=$(command -v magick || command -v convert || true)

escape_pango() {
    local s="$1"
    s="${s//&/&amp;}"
    s="${s//</&lt;}"
    s="${s//>/&gt;}"
    printf '%s' "$s"
}

truncate_str() {
    local s="$1" max="$2"
    if [ "${#s}" -gt "$max" ]; then
        printf '%s…' "${s:0:$((max - 1))}"
    else
        printf '%s' "$s"
    fi
}

refresh_lock() {
    sleep 0.12
    pkill -USR2 hyprlock 2>/dev/null || true
}

render_glass() {
    local w="$1" h="$2" r="$3" out="$4"
    [ -s "$out" ] && return 0
    [ -n "$IM" ] || return 0
    local top_h=$(( h * 34 / 100 ))
    local bot_h=$(( h * 18 / 100 ))
    # Sleek dark frosted glass body with subtle top specular gloss & soft bottom reflection
    "$IM" -size "${w}x${h}" xc:"rgba(18,20,30,0.44)" \
        \( -size "${w}x${top_h}" gradient:"rgba(255,255,255,0.16)-rgba(255,255,255,0.0)" \) \
        -gravity North -compose Over -composite \
        \( -size "${w}x${bot_h}" gradient:"rgba(255,255,255,0.0)-rgba(255,255,255,0.07)" \) \
        -gravity South -compose Over -composite \
        \( -size "${w}x${h}" xc:none -fill white \
           -draw "roundrectangle 0,0 $((w-1)),$((h-1)) $r,$r" \) \
        -alpha set -compose DstIn -composite \
        PNG32:"$out" 2>/dev/null
}

render_bar() {
    local pct="$1"
    [[ "$pct" =~ ^[0-9]+$ ]] || pct=0
    [ "$pct" -lt 0 ] && pct=0
    [ "$pct" -gt 100 ] && pct=100
    # Quantize to 5% steps (21 cached files max) so ImageMagick almost never spawns while locked
    pct=$(( ((pct + 2) / 5) * 5 ))
    [ "$pct" -gt 100 ] && pct=100

    local out="$CACHE/bar6-${pct}.png"
    if [ ! -s "$out" ] && [ -n "$IM" ]; then
        local w=360 h=12 r=6
        local fill=$(( w * pct / 100 ))
        if [ "$fill" -ge 12 ]; then
            "$IM" -size "${w}x${h}" xc:none \
                -fill "rgba(255,255,255,0.20)" -draw "roundrectangle 0,0 $((w-1)),$((h-1)) $r,$r" \
                -fill "rgba(255,255,255,0.92)" -draw "roundrectangle 0,0 $((fill-1)),$((h-1)) $r,$r" \
                PNG32:"$out" 2>/dev/null
        elif [ "$fill" -gt 0 ]; then
            "$IM" -size "${w}x${h}" xc:none \
                -fill "rgba(255,255,255,0.20)" -draw "roundrectangle 0,0 $((w-1)),$((h-1)) $r,$r" \
                -fill "rgba(255,255,255,0.92)" -draw "roundrectangle 0,0 12,$((h-1)) $r,$r" \
                PNG32:"$out" 2>/dev/null
        else
            "$IM" -size "${w}x${h}" xc:none \
                -fill "rgba(255,255,255,0.20)" -draw "roundrectangle 0,0 $((w-1)),$((h-1)) $r,$r" \
                PNG32:"$out" 2>/dev/null
        fi
    fi
    [ -s "$out" ] && printf '%s\n' "$out"
}

ensure_default_cover() {
    local def="$CACHE/default.png"
    if [ ! -s "$def" ] && [ -n "$IM" ]; then
        "$IM" -size 240x240 xc:'rgba(36,39,58,0.72)' \
            -fill '#a6adc8' -gravity center \
            -font "JetBrainsMono-Nerd-Font" -pointsize 72 -annotate +0+0 "󰎆" \
            PNG32:"$def" 2>/dev/null \
        || "$IM" -size 240x240 xc:'rgba(36,39,58,0.72)' PNG32:"$def" 2>/dev/null
    fi
    [ -s "$def" ] && printf '%s\n' "$def"
}

cmd_init() {
    # Pre-generate liquid-glass sheen textures (2x resolution) & fallback assets
    render_glass 776 312 48 "$CACHE/glass-card-v2.png"
    render_glass 640 108 54 "$CACHE/glass-pill-v2.png"
    ensure_default_cover >/dev/null
    render_bar 0 >/dev/null
}

cmd_cover() {
    local art src tmp out
    art=$(playerctl --player="$PLAYERS" metadata mpris:artUrl 2>/dev/null | head -n1)

    case "$art" in
        file://*)
            src="${art#file://}"
            src=$(printf '%b' "${src//%/\\x}")
            ;;
        http://*|https://*)
            src="$CACHE/src-$(printf '%s' "$art" | md5sum | cut -d' ' -f1)"
            if [ ! -s "$src" ]; then
                tmp="$src.tmp.$$"
                curl -fsSL --max-time 4 "$art" -o "$tmp" 2>/dev/null && mv "$tmp" "$src"
                rm -f "$tmp"
            fi
            ;;
        *)
            ensure_default_cover
            return 0
            ;;
    esac

    if [ ! -s "$src" ]; then
        ensure_default_cover
        return 0
    fi

    if [ -n "$IM" ]; then
        out="$CACHE/sq240-$(printf '%s' "$src" | md5sum | cut -d' ' -f1).png"
        if [ ! -s "$out" ]; then
            "$IM" "$src" -resize 240x240^ -gravity center -extent 240x240 PNG32:"$out" 2>/dev/null
        fi
        if [ -s "$out" ]; then
            printf '%s\n' "$out"
            return 0
        fi
    fi

    printf '%s\n' "$src"
}

cmd_title() {
    local title
    title=$(playerctl --player="$PLAYERS" metadata --format '{{xesam:title}}' 2>/dev/null | head -n1)
    if [ -z "$title" ]; then
        printf '<b>Nothing playing</b>\n'
    else
        printf '<b>%s</b>\n' "$(escape_pango "$(truncate_str "$title" 20)")"
    fi
}

cmd_artist() {
    local artist player
    artist=$(playerctl --player="$PLAYERS" metadata --format '{{xesam:artist}}' 2>/dev/null | head -n1)
    player=$(playerctl --player="$PLAYERS" metadata --format '{{playerName}}' 2>/dev/null | head -n1)
    if [ -z "$artist" ] && [ -z "$player" ]; then
        printf 'No active media player\n'
    elif [ -z "$artist" ]; then
        printf '%s\n' "$(escape_pango "$(truncate_str "${player^}" 26)")"
    else
        printf '%s\n' "$(escape_pango "$(truncate_str "$artist" 26)")"
    fi
}

cmd_icon() {
    local status
    status=$(playerctl --player="$PLAYERS" status 2>/dev/null | head -n1)
    if [ "$status" = "Playing" ]; then
        printf '󰏤\n'
    else
        printf '󰐊\n'
    fi
}

cmd_seek() {
    local pos len pct=0
    pos=$(playerctl --player="$PLAYERS" position 2>/dev/null | head -n1)
    len=$(playerctl --player="$PLAYERS" metadata mpris:length 2>/dev/null | head -n1)
    if [[ "$len" =~ ^[0-9]+$ ]] && [ "$len" -gt 0 ] && [ -n "$pos" ]; then
        pct=$(awk -v p="$pos" -v l="$len" 'BEGIN { v = int((p * 100000000 / l) + 0.5); if (v < 0) v = 0; if (v > 100) v = 100; print v }')
    fi
    render_bar "$pct"
}

cmd_vol() {
    local pct=0
    if [ -f "$HOME/.config/eww/scripts/app-volume.sh" ]; then
        pct=$(bash "$HOME/.config/eww/scripts/app-volume.sh" get 2>/dev/null | head -n1)
    else
        local v
        v=$(playerctl --player="$PLAYERS" volume 2>/dev/null | head -n1)
        pct=$(awk -v v="${v:-0}" 'BEGIN { printf "%d\n", v * 100 }')
    fi
    render_bar "${pct:-0}"
}

cmd_vol_step() {
    local dir="$1"
    if [ -f "$HOME/.config/eww/scripts/app-volume.sh" ]; then
        bash "$HOME/.config/eww/scripts/app-volume.sh" scroll "$dir" 2>/dev/null
    else
        if [ "$dir" = "up" ]; then
            wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+ 2>/dev/null
        else
            wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%- 2>/dev/null
        fi
    fi
    refresh_lock
}

case "${1:-}" in
    init)     cmd_init ;;
    title)    cmd_title ;;
    artist)   cmd_artist ;;
    icon)     cmd_icon ;;
    cover)    cmd_cover ;;
    seek)     cmd_seek ;;
    vol)      cmd_vol ;;
    vol-up)   cmd_vol_step up ;;
    vol-down) cmd_vol_step down ;;
    toggle)   playerctl --player="$PLAYERS" play-pause 2>/dev/null; refresh_lock ;;
    next)     playerctl --player="$PLAYERS" next       2>/dev/null; refresh_lock ;;
    prev)     playerctl --player="$PLAYERS" previous   2>/dev/null; refresh_lock ;;
esac
