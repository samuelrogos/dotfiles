   hl.on("hyprland.start", function()
       hl.exec_cmd("waybar")
       hl.exec_cmd("hyprpaper")
       hl.exec_cmd("mako")
       hl.exec_cmd("hypridle")
       -- plus your polkit agent and wl-paste --watch cliphist store
   end)