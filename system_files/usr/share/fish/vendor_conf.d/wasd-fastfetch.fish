# Opening a terminal prints the menu W, with the system stats beside it.
# The first terminal uses that greeting. Turning the old banner back on stays that way.

if test -n "$HOME"; and test -d "$HOME"; and not test -e "$HOME/.config/wasd-terminal-chosen"
    mkdir -p "$HOME/.config"
    touch "$HOME/.config/no-show-user-motd"
    touch "$HOME/.config/wasd-terminal-chosen"
end

if test -x /usr/bin/fastfetch; and test -r /usr/share/wasd/fastfetch/config.jsonc
    function fastfetch
        /usr/bin/fastfetch -c /usr/share/wasd/fastfetch/config.jsonc $argv
    end

    function neofetch
        fastfetch $argv
    end

    function neowofetch
        fastfetch $argv
    end

    if status is-interactive; and isatty stdout; and not set -q WASD_FASTFETCH_SHOWN
        set -gx WASD_FASTFETCH_SHOWN 1
        fastfetch
    end
end
