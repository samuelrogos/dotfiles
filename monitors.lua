hl.monitor({
    output        = "DP-1",
    mode          = "2560x1440@280",
    position      = "0x0",
    cm            = "wide",
    bitdepth      = 10,
    scale         = 1
})

hl.monitor({
    output   = "DP-2",
    mode     = "1920x1080@120",
    position = "2560x0",
    scale    = 1,
})

-- Anything else you plug in later goes to the right at its preferred mode
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })