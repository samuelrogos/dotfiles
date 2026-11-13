#!/usr/bin/env bash
pkill mpvpaper
pkill -f wallpaper-pause.sh
sleep 0.5
VIDEO=/home/samuel/Videos/winterforest.mp4
mpvpaper -o "no-audio loop hwdec=auto" DP-1 "$VIDEO" >/dev/null 2>&1 &
mpvpaper -o "no-audio loop hwdec=auto" DP-2 "$VIDEO" >/dev/null 2>&1 &
~/.config/hypr/scripts/wallpaper-pause.sh >/dev/null 2>&1 &