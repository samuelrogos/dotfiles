#!/usr/bin/env bash
# Locks the screen and turns the monitors off 2 minutes later if still locked.

# Already locked? Do nothing.
pidof hyprlock >/dev/null && exit 0

(
    sleep 120
    pidof hyprlock >/dev/null && hyprctl dispatch 'hl.dsp.dpms("off")'
) &

exec hyprlock