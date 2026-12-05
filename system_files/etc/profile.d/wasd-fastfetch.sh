# Opening a terminal prints the menu W, with the system stats beside it.
# Typing fastfetch prints it again.

if [[ ! -x /usr/bin/fastfetch || ! -r /usr/share/wasd/fastfetch/config.jsonc ]]; then
    return 0
fi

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
wasd_fastfetch || true
