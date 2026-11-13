local c = {
    mauve    = "rgba(cba6f7ee)",
    blue     = "rgba(89b4faee)",
    surface  = "rgba(45475aaa)",
    shadow   = 0xee11111b,   -- shadow.color wants ARGB as a number: 0xAARRGGBB
}
 
---------------------------
---- GAPS, BORDERS, UI ----
---------------------------
hl.config({
    general = {
        layout      = "dwindle",
        gaps_in     = 5,
        gaps_out    = 12,
        border_size = 2,
 
        col = {
            active_border   = { colors = { c.mauve, c.blue }, angle = 45 },
            inactive_border = c.surface,
        },
 
        resize_on_border = false,    -- drag borders and gaps to resize
        allow_tearing    = false,
    },
 
    decoration = {
        rounding         = 12,
        rounding_power   = 4,      -- 2 = circular corners, 4 = squircle
        active_opacity   = 1.0,
        inactive_opacity = 0.95,
 
        shadow = {
            enabled      = true,
            range        = 18,
            render_power = 3,
            color        = c.shadow,
        },
 
        blur = {
            enabled  = true,
            size     = 2,
            passes   = 2,
            vibrancy = 0.1696,
        },
    },

    misc = {
        force_default_wallpaper = 1,    -- Set to 0 or 1 to disable the anime mascot wallpapers
        disable_hyprland_logo   = true, -- If true disables the random hyprland logo / anime girl background. :(
    },
 
    animations = {
        enabled = true,
    },
})
 
---------------------------
---- DWINDLE LAYOUT    ----
---------------------------
hl.config({
    dwindle = {
        preserve_split = true,    -- keep the split direction when windows open/close
    },
})
 
---------------------------
---- CURVES            ----
---------------------------
hl.curve("smooth",         { type = "bezier", points = { {0.05, 0.9},  {0.1, 1.05} } })  -- slight overshoot
hl.curve("easeOutQuint",   { type = "bezier", points = { {0.23, 1},    {0.32, 1}   } })
hl.curve("easeInOutCubic", { type = "bezier", points = { {0.65, 0.05}, {0.36, 1}   } })
hl.curve("linear",         { type = "bezier", points = { {0, 0},       {1, 1}      } })
hl.curve("quick",          { type = "bezier", points = { {0.15, 0},    {0.1, 1}    } })
 
---------------------------
---- ANIMATIONS        ----
---------------------------
-- speed is in deciseconds: 4 = 400 ms. Unset leaves inherit from their parent.
hl.animation({ leaf = "global",     enabled = true, speed = 10,  bezier = "default" })
 
-- Windows pop in with a little bounce and shrink away on close
hl.animation({ leaf = "windowsIn",  enabled = true, speed = 4,   bezier = "smooth",       style = "popin 85%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 3,   bezier = "easeOutQuint", style = "popin 85%" })
hl.animation({ leaf = "windowsMove",enabled = true, speed = 4,   bezier = "easeOutQuint" })   -- dwindle re-tiling, dragging, resizing
 
-- Borders and fades
hl.animation({ leaf = "border",     enabled = true, speed = 6,   bezier = "easeOutQuint" })
hl.animation({ leaf = "fade",       enabled = true, speed = 3,   bezier = "quick" })
 
-- Bars, launchers, notifications
hl.animation({ leaf = "layers",     enabled = true, speed = 4,   bezier = "easeOutQuint", style = "fade" })
 
-- Workspaces: kept very short so scrolling through them feels instant.
-- Set enabled = false for no animation at all.
hl.animation({ leaf = "workspaces", enabled = true, speed = 1.5, bezier = "easeOutQuint", style = "fade" })
