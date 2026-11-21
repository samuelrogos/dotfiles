#!/usr/bin/env bash
# glass-settings:begin (re-applies the wallpaper chosen in Glass Settings)
exec /home/samuel/.local/bin/glass-settings --restore-wallpaper
# glass-settings:end
# gs-off: pkill mpvpaper
# gs-off: pkill -f wallpaper-pause.sh
# gs-off: sleep 0.5
# gs-off: VIDEO=/home/samuel/Videos/Wallpapers/crownofthorns.mp4
# gs-off: mpvpaper -o "no-audio loop hwdec=auto" DP-1 "$VIDEO" >/dev/null 2>&1 &
# gs-off: mpvpaper -o "no-audio loop hwdec=auto" DP-2 "$VIDEO" >/dev/null 2>&1 &
# gs-off: mpvpaper -o "no-audio loop hwdec=auto" HDMI-A-1 "$VIDEO" >/dev/null 2>&1 &
# gs-off: ~/.config/hypr/scripts/wallpaper-pause.sh >/dev/null 2>&1 &