hl.monitor({
    output        = "DP-1",
    mode          = "2560x1440@280",
    position      = "0x0",
    scale         = 1
})

-- Secondary: 1080p 120 Hz, to the right of the main one
hl.monitor({
    output   = "DP-2",
    mode     = "1920x1080@120",
    position = "2560x0",      -- main monitor's width, so it sits directly to the right
    scale    = 1,
})

-- Anything else you plug in later goes to the right at its preferred mode
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })