hl.monitor({
    output        = "DP-2",
    mode          = "2560x1440@280",
    scale         = 'auto',
    position      = "0x0",
    bitdepth      = 10,
    cm            = 'hdr',
    sdr_max_luminance = 465,
    sdr_min_luminance = 0.0002,
    sdrbrightness = 1,
    sdrsaturation = 1.0,
})

hl.monitor({
    output   = "DP-1",
    mode     = "1920x1080@120",
    position = "2560x360",
    scale    = 1,
})

hl.monitor({
    output   = "HDMI-A-1",
    mode     = "1680x1050@60",
    position = "-1680x575",
    scale    = 1,
})

-- Anything else you plug in later goes to the right at its preferred mode
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })

---------------------------
---- WORKSPACES        ----
---------------------------
local workspace_monitors = {
    { monitor = "HDMI-A-1", workspaces = { 1, 4, 7 } },
    { monitor = "DP-2",     workspaces = { 2, 5, 8 } },
    { monitor = "DP-1",     workspaces = { 3, 6, 9 } },
}

for _, entry in ipairs(workspace_monitors) do
    for idx, ws in ipairs(entry.workspaces) do
        hl.workspace_rule({
            workspace = tostring(ws),
            monitor   = entry.monitor,
            default   = (idx == 1),
        })
    end
end