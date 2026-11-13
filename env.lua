---------------------------
---- SESSION           ----
---------------------------
hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
hl.env("XDG_SESSION_TYPE",    "wayland")
hl.env("XDG_SESSION_DESKTOP", "Hyprland")
 
---------------------------
---- CURSOR            ----
---------------------------
hl.env("XCURSOR_THEME",    "Colloid-Dracula-cursors-dark")
hl.env("XCURSOR_SIZE",     "40")
hl.env("HYPRCURSOR_THEME", "Colloid-Dracula-cursors-dark")
hl.env("HYPRCURSOR_SIZE",  "40")
 
---------------------------
---- TOOLKITS          ----
---------------------------
-- Qt: prefer Wayland, fall back to X11; use qt6ct for theming
hl.env("QT_QPA_PLATFORM",                    "wayland;xcb")
hl.env("QT_QPA_PLATFORMTHEME",               "qt6ct")
hl.env("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")
 
-- GTK: prefer Wayland, fall back to X11
hl.env("GDK_BACKEND", "wayland,x11,*")
 
-- Electron / Chromium apps: use Wayland when possible
hl.env("ELECTRON_OZONE_PLATFORM_HINT", "auto")
 
-- SDL games (uncomment if a game misbehaves under XWayland)
-- hl.env("SDL_VIDEODRIVER", "wayland")
 
---------------------------
---- NVIDIA ---------------
---------------------------
hl.env("LIBVA_DRIVER_NAME",           "nvidia")
hl.env("__GLX_VENDOR_LIBRARY_NAME",   "nvidia")
hl.env("NVD_BACKEND",                 "direct")
