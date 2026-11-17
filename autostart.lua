-- Autostart applications for Hyprland
hl.on("hyprland.start", function()
    hl.exec_cmd("waybar")
    hl.exec_cmd("mako")
    hl.exec_cmd("hypridle")
    hl.exec_cmd("com.github.wwmm.easyeffects")
end)

--cursor theme
hl.on("hyprland.start", function()
    hl.exec_cmd("hyprctl setcursor Colloid-Dracula-cursors-dark 40")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-theme 'Colloid-Dracula-cursors-dark'")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-size 40")
end)

-- Wallpaper
-- gs-off: hl.on("hyprland.start", function()
-- gs-off:     local video = "/home/samuel/Videos/Wallpapers/crownofthorns.mp4"
-- gs-off:     local opts  = [["no-audio loop hwdec=auto"]]
-- gs-off:     hl.exec_cmd("mpvpaper -o " .. opts .. " DP-1 " .. video)
-- gs-off:     hl.exec_cmd("mpvpaper -o " .. opts .. " DP-2 " .. video)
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
end)

-- waybar corners
hl.on("hyprland.start", function()
    hl.exec_cmd("eww daemon && sleep 1 && eww open corner-left --screen 0 --id cl0 && eww open corner-right --screen 0 --id cr0 && eww open corner-left --screen 1 --id cl1 && eww open corner-right --screen 1 --id cr1")
end)

-- Hyprglass plugin
hl.on("hyprland.start", function()
    hl.exec_cmd("hyprctl plugin load /usr/lib/libhyprliquid.so")
end)
