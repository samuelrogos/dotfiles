   hl.on("hyprland.start", function()
       hl.exec_cmd("waybar")
       hl.exec_cmd("hyprpaper")
       hl.exec_cmd("mako")
       hl.exec_cmd("hypridle")
       -- plus your polkit agent and wl-paste --watch cliphist store
   end)

   hl.on("hyprland.start", function()
    hl.exec_cmd("hyprctl setcursor Colloid-Dracula-cursors-dark 40")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-theme 'Colloid-Dracula-cursors-dark'")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-size 40")
end)