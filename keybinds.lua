local mainMod  = "SUPER"
local terminal = "kitty"
local launcher = "fuzzel"
local browser  = "app.zen_browser.zen"
local code = "com.visualstudio.code"
local files = "thunar"
local settings = "/home/samuel/.local/bin/glass-settings"



---------------------------
---- APPS & SESSION    ----
---------------------------
hl.bind(mainMod .. " + T",          hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + W",          hl.dsp.exec_cmd(browser))
hl.bind(mainMod .. " + L",          hl.dsp.exec_cmd("/home/samuel/.config/hypr/scripts/lock.sh"))
hl.bind(mainMod .. " + C",          hl.dsp.exec_cmd(code))
hl.bind(mainMod .. " + E",          hl.dsp.exec_cmd(files))
hl.bind(mainMod .. " + I",          hl.dsp.exec_cmd(settings))
hl.bind(mainMod .. " + SHIFT + X",  hl.dsp.exit())
 
---------------------------
---- WINDOW MANAGEMENT ----
---------------------------
hl.bind(mainMod .. " + Q", hl.dsp.window.close())
hl.bind(mainMod .. " + V", hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + V", hl.dsp.window.fullscreen({ mode = "maximized", action = "unset" }))
hl.bind(mainMod .. " + F", hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" }))
hl.bind(mainMod .. " + F", hl.dsp.window.float({ action = "disable" }))
hl.bind(mainMod .. " + SHIFT + F", hl.dsp.window.fullscreen({ mode = "fullscreen", action = "toggle" })) 
-- Focus (arrows)
hl.bind(mainMod .. " + left",  hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + down",  hl.dsp.focus({ direction = "down" }))
hl.bind(mainMod .. " + up",    hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
 
-- Move windows
hl.bind(mainMod .. " + SHIFT + left",  hl.dsp.window.move({ direction = "left" }))
hl.bind(mainMod .. " + SHIFT + down",  hl.dsp.window.move({ direction = "down" }))
hl.bind(mainMod .. " + SHIFT + up",    hl.dsp.window.move({ direction = "up" }))
hl.bind(mainMod .. " + SHIFT + right", hl.dsp.window.move({ direction = "right" }))
 
-- Mouse: SUPER + left-drag moves, SUPER + right-drag resizes
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })
 
---------------------------
---- WORKSPACES        ----
---------------------------
for i = 1, 10 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key,             hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. key,     hl.dsp.window.move({ workspace = i }))
end
 
-- Scroll through workspaces with SUPER + mouse wheel
hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))

--Move windows to next/previous workspace with SUPER + SHIFT + mouse wheel
hl.bind(mainMod .. " + SHIFT + mouse_down", hl.dsp.window.move({ workspace = "e+1" }))
hl.bind(mainMod .. " + SHIFT + mouse_up",   hl.dsp.window.move({ workspace = "e-1" }))

-- Music controls
-- Music controls (Spotify first, any other player as fallback)
hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl --player=spotify,%any -p 'spotify,%any' play-pause"), { locked = true })
hl.bind("XF86AudioNext", hl.dsp.exec_cmd("playerctl --player=spotify,%any -p 'spotify,%any' next"),       { locked = true })
hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl --player=spotify,%any -p 'spotify,%any' previous"),   { locked = true })

-- Volume
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"),        { locked = true })
hl.bind("XF86AudioMute",        hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"),       { locked = true })

-- Volume with SUPER + ALT + scroll (SUPER + scroll is already workspaces)
hl.bind(mainMod .. " + ALT + mouse_up",   hl.dsp.exec_cmd("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+"))
hl.bind(mainMod .. " + ALT + mouse_down", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"))

-- Brightness: SUPER + CTRL + scroll
hl.bind(mainMod .. " + CTRL + mouse_up",   hl.dsp.exec_cmd("~/.config/waybar/scripts/brightness.sh up"))
hl.bind(mainMod .. " + CTRL + mouse_down", hl.dsp.exec_cmd("~/.config/waybar/scripts/brightness.sh down"))

-- Tap Super (under 0.5 s) to toggle fuzzel; holding it longer does nothing
local tapToken = 0
local heldLong = false

-- Tap Super alone to toggle fuzzel.
-- Nothing happens if Super is held > 0.5 s, or if another key was pressed while it was down.
local tapToken  = 0
local superDown = false
local heldLong  = false
local comboUsed = false

-- The Super keys themselves must not count as "another key"
-- (XKB codes 133/134; 125/126 included in case raw evdev codes are reported)
local superKeys = { [133] = true, [134] = true, [125] = true, [126] = true }

hl.on("input.keyboard.key", function(keycode, _, state)
    -- hl.notification.create({ text = "key " .. keycode, timeout = 2000, icon = "ok" })  -- debug
    if state == 1 and superDown and not superKeys[keycode] then
        comboUsed = true
    end
end)

-- Super pressed: reset state and start the 150 ms timer
hl.bind("Super_L", function()
    superDown = true
    comboUsed = false
    heldLong  = false
    tapToken  = tapToken + 1
    local myToken = tapToken
    hl.timer(function()
        if tapToken == myToken then heldLong = true end
    end, { timeout = 150, type = "oneshot" })
end, { transparent = true, non_consuming = true })

-- Super released: open only for a quick, solo tap
hl.bind("SUPER + SUPER_L", function()
    tapToken = tapToken + 1          -- cancels the pending timer
    if superDown and not heldLong and not comboUsed then
        hl.dispatch(hl.dsp.exec_cmd("pkill fuzzel || fuzzel"))
    end
    superDown, heldLong, comboUsed = false, false, false
end, { release = true, transparent = true, non_consuming = true })

--Screen capture
-- Dark dim over the screen, clear selection, mauve outline
local sel = "slurp -b 00000066 -c cba6f7ff -s 00000000 -w 2"

-- Drag to select, save to ~/Pictures/Screenshots AND copy
hl.bind(mainMod .. " + S", hl.dsp.exec_cmd(
    'mkdir -p ~/Pictures/Screenshots && f=~/Pictures/Screenshots/$(date +%F_%H-%M-%S).png'
    .. ' && grim -g "$(' .. sel .. ')" "$f" && wl-copy --type image/png < "$f"'))

-- Whole focused monitor to the clipboard
hl.bind(mainMod .. " + SHIFT + S", hl.dsp.exec_cmd("grim - | wl-copy --type image/png"))

--session
hl.bind("SUPER + X", hl.dsp.exec_cmd(
    "pkill wlogout || wlogout -b 5 -c 24 -r 24 -L 200 -R 200 -T 400 -B 400"))