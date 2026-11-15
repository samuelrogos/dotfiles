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
hl.on("hyprland.start", function()
    local video = "/home/samuel/Videos/winterforest.mp4"
    local opts  = [["no-audio loop hwdec=auto"]]
    hl.exec_cmd("mpvpaper -o " .. opts .. " DP-1 " .. video)
    hl.exec_cmd("mpvpaper -o " .. opts .. " DP-2 " .. video)
    hl.exec_cmd("~/.config/hypr/scripts/wallpaper-pause.sh")
end)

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
