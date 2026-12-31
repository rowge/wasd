# Opening a terminal prints the menu W, with the system stats beside it.
# Typing fastfetch prints it again.
# shellcheck shell=bash

if [[ ! -x /usr/bin/fastfetch || ! -r /usr/share/wasd/fastfetch/config.jsonc ]]; then
    return 0
fi

# Aliases pass extra flags. The first print calls this with no arguments.
# shellcheck disable=SC2120
wasd_fastfetch() {
    /usr/bin/fastfetch -c /usr/share/wasd/fastfetch/config.jsonc "$@"
}

alias fastfetch=wasd_fastfetch
alias neofetch=wasd_fastfetch
alias neowofetch=wasd_fastfetch

case $- in
    *i*) ;;
    *) return 0 ;;
esac
[[ -t 1 ]] || return 0
[[ -n ${WASD_FASTFETCH_SHOWN:-} ]] && return 0
export WASD_FASTFETCH_SHOWN=1
# The aliases pass extra flags through wasd_fastfetch. This first print does not.
# shellcheck disable=SC2119
wasd_fastfetch || true
