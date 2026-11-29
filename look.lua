local c = {
    mauve    = "rgba(ffffffee)",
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
        border_size = 0,
 
        col = {
            active_border   = { colors = { c.mauve, c.blue }, angle = 45 },
            inactive_border = c.surface,
        },
 
        resize_on_border = false,    -- drag borders and gaps to resize
        allow_tearing    = false,
    },
 
    decoration = {
        rounding         = 24,
        rounding_power   = 4,      -- 2 = circular corners, 4 = squircle
        active_opacity   = 1.0,
        inactive_opacity = 0.95,
 
        shadow = {
            enabled      = false,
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
        key_press_enables_dpms  = true,
        mouse_move_enables_dpms = true,
        vrr                     = 2,    -- Fullscreen-only Variable Refresh Rate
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
-- Clean deceleration curves with no overshoot or bounce
hl.curve("cleanOut",       { type = "bezier", points = { {0.16, 1},    {0.3, 1}    } })  -- smooth exponential ease-out
hl.curve("cleanInOut",     { type = "bezier", points = { {0.25, 0.1},  {0.25, 1}   } })  -- smooth ease for fades & focus changes
hl.curve("snappy",         { type = "bezier", points = { {0.2, 0.9},   {0.2, 1}    } })  -- crisp ease-out for closing/hiding
hl.curve("gentle",         { type = "bezier", points = { {0.22, 1},    {0.36, 1}   } })  -- soft quintic ease-out
hl.curve("linear",         { type = "bezier", points = { {0, 0},       {1, 1}      } })

---------------------------
---- ANIMATIONS        ----
---------------------------
-- speed is in deciseconds: 3 = 300 ms. Unset leaves inherit from their parent.
hl.animation({ leaf = "global",           enabled = true,  speed = 3.5, bezier = "cleanOut" })

-- Windows: smooth open/close, maximizing/unmaximizing, fullscreen, tiling & resizing
hl.animation({ leaf = "windows",          enabled = true,  speed = 3.0, bezier = "cleanOut" })
hl.animation({ leaf = "windowsIn",        enabled = true,  speed = 3.0, bezier = "cleanOut",   style = "popin 90%" })
hl.animation({ leaf = "windowsOut",       enabled = true,  speed = 2.4, bezier = "snappy",     style = "popin 90%" })
hl.animation({ leaf = "windowsMove",      enabled = true,  speed = 3.5, bezier = "cleanOut" })

-- Window focus changes, fades & borders (no extra spinning or shadow effects)
hl.animation({ leaf = "fade",             enabled = true,  speed = 2.5, bezier = "cleanInOut" })
hl.animation({ leaf = "fadeIn",           enabled = true,  speed = 2.5, bezier = "cleanInOut" })
hl.animation({ leaf = "fadeOut",          enabled = true,  speed = 2.0, bezier = "cleanInOut" })
hl.animation({ leaf = "fadeSwitch",       enabled = true,  speed = 2.5, bezier = "cleanInOut" })
hl.animation({ leaf = "fadeDim",          enabled = true,  speed = 2.5, bezier = "cleanInOut" })
hl.animation({ leaf = "fadeShadow",       enabled = false })
hl.animation({ leaf = "border",           enabled = true,  speed = 3.0, bezier = "cleanOut" })
hl.animation({ leaf = "borderangle",      enabled = false })

-- Workspaces & minimized/scratchpad special workspace
hl.animation({ leaf = "workspaces",       enabled = true,  speed = 2.8, bezier = "cleanOut",   style = "slide" })
hl.animation({ leaf = "specialWorkspace", enabled = true,  speed = 3.0, bezier = "cleanOut",   style = "slidevert" })

-- Bars, launchers, notifications & popups
hl.animation({ leaf = "layers",           enabled = true,  speed = 2.8, bezier = "cleanOut",   style = "fade" })
hl.animation({ leaf = "layersIn",         enabled = true,  speed = 2.8, bezier = "cleanOut" })
hl.animation({ leaf = "layersOut",        enabled = true,  speed = 2.2, bezier = "snappy" })
hl.animation({ leaf = "fadeLayersIn",     enabled = true,  speed = 2.4, bezier = "cleanInOut" })
hl.animation({ leaf = "fadeLayersOut",    enabled = true,  speed = 1.9, bezier = "cleanInOut" })

-- Waybar slides up to hide and slides down to show (follows top/bottom edge anchor)
hl.layer_rule({
    name      = "waybar-animation",
    match     = { namespace = "waybar" },
    animation = "slide",
})

-- Fullscreen / maximized windows slide on close; floating windows pop in/out
hl.window_rule({
    name      = "anim-fullscreen-window",
    match     = { fullscreen = true },
    animation = "slide",
})
hl.window_rule({
    name      = "anim-floating-window",
    match     = { float = true, fullscreen = false },
    animation = "popin 90%",
})



local GLASS_SETTINGS_CLASS = "^dev\\.glass\\.Settings$"

hl.window_rule({
    name   = "glass-settings",
    match  = { class = GLASS_SETTINGS_CLASS },
    float  = true,
    size   = { 1040, 700 },
    center = true,
})

if hl.plugin.hyprliquid then
    local GLASS_TINT = "rgba(0x1a, 0x1b, 0x26, 0.5)"

    hl.config({
        plugin = {
            hyprliquid = {
                watch_system_color_scheme = true,
                background_sharing        = true,
            },
        },
    })

    local function glass_window(name, class, extra)
        local rule = {
            name  = name,
            match = { class = class },
            border_size = 0,
            no_blur     = true,
            no_shadow   = true,
            ["hyprliquid:rounding_lua"]     = 24,
            ["hyprliquid:effect"]           = "liquid_glass",
            ["hyprliquid:highlight_style"]  = 2,
            ["hyprliquid:glass_dispersion"] = false,
        }
        if extra then
            for k, v in pairs(extra) do rule[k] = v end
        end
        hl.window_rule(rule)
    end

    local function glass_layer(name, namespace, extra)
        local rule = {
            name  = name,
            match = { namespace = namespace },
            ["hyprliquid:effect"]           = "liquid_glass",
            ["hyprliquid:corner_radius"]    = 24,
            ["hyprliquid:highlight_style"]  = 2,
            ["hyprliquid:glass_dispersion"] = false,
        }
        if extra then
            for k, v in pairs(extra) do rule[k] = v end
        end
        hl.layer_rule(rule)
    end

    glass_window("kitty",               "kitty",               { ["hyprliquid:tint_color"] = GLASS_TINT })
    glass_window("app.zen_browser.zen", "app.zen_browser.zen")
    glass_window("thunar",              "^[Tt]hunar$",         { ["hyprliquid:tint_color"] = GLASS_TINT })
    glass_window("glass-settings-glass", GLASS_SETTINGS_CLASS, { ["hyprliquid:tint_color"] = GLASS_TINT })

    glass_layer("waybar", "waybar", {
        ["hyprliquid:tint_color"]            = GLASS_TINT,
        ["hyprliquid:corner_radius"]         = 12,
        ["hyprliquid:vdf_map_mode"]          = 4,
        ["hyprliquid:vdf_map_update_policy"] = "onchange",
    })
    glass_layer("eww-player", "media-popup", {
        ["hyprliquid:tint_color"] = GLASS_TINT,
    })
    glass_layer("eww-notifications", "notif-popup", {
        ["hyprliquid:tint_color"] = GLASS_TINT,
    })
    glass_layer("wlogout", "logout_dialog", {
        ["hyprliquid:vdf_map_mode"]          = 2,
        ["hyprliquid:vdf_map_update_policy"] = "once",
    })
    glass_layer("fuzzel", "launcher")
    glass_layer("mako", "notifications", {
        ["hyprliquid:tint_color"]            = GLASS_TINT,
        ["hyprliquid:corner_radius"]         = 18,
        ["hyprliquid:vdf_map_mode"]          = 2,
        ["hyprliquid:vdf_map_update_policy"] = "onchange",
    })
end

-- Values set on the Appearance / Animations / Input / Waybar pages of Glass Settings (loaded last so they win).
pcall(require, "glass_overrides")
pcall(require, "glass_waybar")
pcall(require, "glass_animations")
