# The first terminal uses the W greeting. Turning the old banner back on stays that way.
# shellcheck shell=bash
if [[ -z ${HOME:-} || ! -d $HOME || -e $HOME/.config/wasd-terminal-chosen ]]; then
    return 0
fi
mkdir -p "$HOME/.config"
touch "$HOME/.config/no-show-user-motd"
touch "$HOME/.config/wasd-terminal-chosen"
