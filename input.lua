hl.config({
    binds = {
        scroll_event_delay = 0,
    },

    input = {
        repeat_rate  = 40,    -- repeats per second
        repeat_delay = 250,   -- ms before repeating starts
        kb_layout  = "us,sk",
        kb_variant = ",qwerty",             -- first slot (us) empty, second slot is Slovak QWERTY
        kb_options = "grp:alt_shift_toggle", -- Alt+Shift switches layouts
    },
})
