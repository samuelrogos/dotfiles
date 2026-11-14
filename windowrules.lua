-- Ignore maximize requests from apps (you control maximize with your own keybind)
hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})
 
-- Fix some dragging issues with XWayland
hl.window_rule({
    name  = "fix-xwayland-drags",
    match = {
        class      = "^$",
        title      = "^$",
        xwayland   = true,
        float      = true,
        fullscreen = false,
        pin        = false,
    },
    no_focus = true,
})
 
-- Don't let the screen lock/idle while something is fullscreen (videos, games)
hl.window_rule({
    name  = "idle-inhibit-fullscreen",
    match = { class = ".*" },
    idle_inhibit = "fullscreen",
})
 
---------------------------
---- FLOATING UTILITIES ----
---------------------------
 
hl.window_rule({
    name  = "float-audio",
    match = { class = "^(pavucontrol|org\\.pulseaudio\\.pavucontrol)$" },
    float  = true,
    size   = { 800, 600 },
    center = true,
})
 
hl.window_rule({
    name  = "float-network-bluetooth",
    match = { class = "^(nm-connection-editor|\\.blueman-manager-wrapped|blueman-manager)$" },
    float  = true,
    size   = { 700, 500 },
    center = true,
})
 
hl.window_rule({
    name  = "float-polkit",
    match = { class = "^(polkit-gnome-authentication-agent-1|hyprpolkitagent)$" },
    float  = true,
    center = true,
})
 
-- File pickers / save dialogs from the portal
hl.window_rule({
    name  = "float-file-dialogs",
    match = { title = "^(Open File|Open Folder|Save As|Select.*|Choose.*)$" },
    float  = true,
    size   = { "(monitor_w*0.6)", "(monitor_h*0.6)" },
    center = true,
})
 
-- Firefox Picture-in-Picture: small, floating, bottom-right corner
hl.window_rule({
    name  = "pip",
    match = { title = "^(Picture-in-Picture)$" },
    float = true,
    size  = { 480, 270 },
    move  = "monitor_w-window_w-20 monitor_h-window_h-20",
})


---------------------------
---- PRIVACY           ----
---------------------------
 
-- Hide password managers from screen sharing (black rectangle instead)
hl.window_rule({
    name  = "hide-from-screenshare",
    match = { class = "^(org\\.keepassxc\\.KeePassXC|Bitwarden|1Password)$" },
    no_screen_share = true,
})
  
-- Always keep video players fully opaque:
hl.window_rule({ name = "opaque-video", match = { class = "^(mpv|vlc)$" }, opaque = true })

-- fuzzel blur: blur the background behind fuzzel, but not the corners (which are transparent)
hl.layer_rule({
    name  = "fuzzel-blur",
    match = { namespace = "^launcher$" },
    blur  = true,
    ignore_alpha = 0.3,   -- skip blur on the fully transparent corners
})

hl.window_rule({
    name  = "float-thunar",
    match = { class = "^([Tt]hunar)$" },
    float  = true,
    center = true,
})

--blur the background behind wlogout
hl.layer_rule({
    name  = "wlogout-blur",
    match = { namespace = "^logout_dialog$" },
    blur  = true,
    ignore_alpha = 0.2,
})

--blur the background behind media popups (like from waybar)
hl.layer_rule({
    name  = "media-popup-blur",
    match = { namespace = "^media-popup$" },
    blur  = true,
    ignore_alpha = 0.3,
})

--blur the background behind waybar and corners
hl.layer_rule({
    name         = "bar-blur",
    match        = { namespace = "^(waybar|bar-corner)$" },
    blur         = true,
    ignore_alpha = 0.2,
})

hl.layer_rule({ name = "waybar-blur", match = { namespace = "waybar" },     blur = true, ignore_alpha = 0.2 })
hl.layer_rule({ name = "corner-blur", match = { namespace = "bar-corner" }, blur = true, ignore_alpha = 0.2 })