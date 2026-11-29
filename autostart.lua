-- Autostart applications for Hyprland
hl.on("hyprland.start", function()
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")
    hl.exec_cmd("~/.config/hypr/scripts/waybar-fullscreen.sh")
    hl.exec_cmd("mako")
    hl.exec_cmd("~/.config/hypr/scripts/mako-output.sh")
    hl.exec_cmd("hypridle")
    hl.exec_cmd("com.github.wwmm.easyeffects")
    -- Polkit agent (starts whichever is installed if not already running via systemd)
    hl.exec_cmd([[pgrep -f '[p]olkit.*agent|[h]yprpolkitagent' >/dev/null || if [ -x /usr/lib/hyprpolkitagent ]; then exec /usr/lib/hyprpolkitagent; elif command -v hyprpolkitagent >/dev/null; then exec hyprpolkitagent; elif [ -x /usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 ]; then exec /usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1; fi]])
    -- Clipboard persistence
    hl.exec_cmd("command -v cliphist >/dev/null && wl-paste --type text --watch cliphist store")
    hl.exec_cmd("command -v cliphist >/dev/null && wl-paste --type image --watch cliphist store")
end)

--cursor theme
hl.on("hyprland.start", function()
    hl.exec_cmd("hyprctl setcursor Colloid-Dracula-cursors-dark 40")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-theme 'Colloid-Dracula-cursors-dark'")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-size 40")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface icon-theme 'Glass-Dark'")
end)

-- Wallpaper
-- gs-off: hl.on("hyprland.start", function()
-- gs-off:     local video = "/home/samuel/Videos/Wallpapers/crownofthorns.mp4"
-- gs-off:     local opts  = [["no-audio loop hwdec=auto"]]
-- gs-off:     hl.exec_cmd("mpvpaper -o " .. opts .. " DP-1 " .. video)
-- gs-off:     hl.exec_cmd("mpvpaper -o " .. opts .. " DP-2 " .. video)
-- gs-off:     hl.exec_cmd("mpvpaper -o " .. opts .. " HDMI-A-1 " .. video)
-- gs-off:     hl.exec_cmd("~/.config/hypr/scripts/wallpaper-pause.sh")
-- gs-off: end)
-- glass-settings:begin (wallpaper is managed by Glass Settings; change it in the app)
hl.on("hyprland.start", function()
    hl.exec_cmd("/home/samuel/.local/bin/glass-settings --restore-wallpaper")
end)
-- glass-settings:end

-- Eww daemon
hl.on("hyprland.start", function()
    hl.exec_cmd("eww daemon")
    hl.exec_cmd("~/.config/hypr/scripts/player-fullscreen.sh")
end)

-- Hyprglass plugin
hl.on("hyprland.start", function()
    hl.exec_cmd("hyprctl plugin load /usr/lib/libhyprliquid.so")
end)

-- Primary monitor for XWayland
hl.on("hyprland.start", function()
    hl.exec_cmd("xrandr --output DP-2 --primary")
end)
