#!/usr/bin/env bash

set -exo pipefail

source /etc/os-release

# Remove all versionlocks, in order to avoid dependency issues
dnf -qy versionlock clear

# Install Anaconda
dnf install -qy --enable-repo=fedora-cisco-openh264 --allowerasing anaconda-live libblockdev-{btrfs,lvm,dm}

mkdir -p /var/lib/rpm-state # Needed for Anaconda Web UI

# Utilities for displaying a dialog prompting users to review secure boot documentation
dnf install -qy --setopt=install_weak_deps=0 qrencode yad

# Variables
# The image is pulled by digest, so podman lists it as
# ghcr.io/rowge/wasd@sha256:<hex> and the tag is <none>.
# Cutting that name at the first colon left ghcr.io/rowge/wasd@sha256
# and an empty tag. The installer then told bootc to copy a blank digest.
image_line="$(podman images --format '{{.Repository}} {{.Tag}} {{.Digest}}' '*wasd*')"
if [[ -z $image_line ]]; then
    echo "no WASD image is loaded for the installer" >&2
    exit 1
fi
image_count=$(wc -l <<<"$image_line")
if [[ $image_count -ne 1 ]]; then
    echo "expected one WASD image for the installer, found ${image_count}" >&2
    printf '%s\n' "$image_line" >&2
    exit 1
fi
read -r image_repo image_tag image_digest <<<"$image_line"
if [[ -z $image_repo || $image_repo == "<none>" || $image_repo == *:* || $image_repo == *@* || $image_repo == *..* ]]; then
    echo "the WASD image name is not usable: ${image_repo}" >&2
    exit 1
fi
if [[ ! $image_digest =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "the WASD image has no digest" >&2
    exit 1
fi
# A digest-only load has no tag. Name it for this disc's channel so the
# install and later updates both follow that channel. normal is the default
# download. hardcore is the fast download. latest stays an alias of normal.
channel="${WASD_CHANNEL:-normal}"
if [[ $channel != normal && $channel != hardcore ]]; then
    echo "the WASD image channel is not usable: ${channel}" >&2
    exit 1
fi
if [[ -z $image_tag || $image_tag == "<none>" ]]; then
    image_tag="$channel"
    podman tag "${image_repo}@${image_digest}" "${image_repo}:${image_tag}"
elif [[ $image_tag == *[!A-Za-z0-9._-]* || $image_tag == -* || $image_tag == *..* ]]; then
    echo "the WASD image tag is not usable: ${image_tag}" >&2
    exit 1
fi
imageref="$image_repo"
imagetag="$image_tag"
image_ref="${imageref}:${imagetag}"
if [[ $image_ref == *[!A-Za-z0-9._:/-]* || $image_ref == -* || $image_ref == *..* ]]; then
    echo "the installer image reference is not usable: ${image_ref}" >&2
    exit 1
fi
podman image exists "$image_ref"
sbkey='https://github.com/ublue-os/akmods/raw/main/certs/public_key.der'
SECUREBOOT_KEY="/usr/share/ublue-os/sb_pubkey.der"
SECUREBOOT_DOC_URL="https://docs.bazzite.gg/sb"
SECUREBOOT_DOC_URL_QR="/usr/share/ublue-os/secure_boot_qr.png"

# Bazzite anaconda profile
: "${VARIANT_ID:?}"

echo "WASD release $VERSION_ID ($VERSION_CODENAME)" >/etc/system-release

# Secure Boot key. The image already ships the Universal Blue akmods key
# that signs its kernel modules; wasd-mok-warn checks that same file. The
# download is only a fallback, and an error page or a non-certificate fails.
mkdir -p /usr/share/ublue-os
local_sbkey=/usr/share/ublue-os/etc/pki/akmods/certs/akmods-ublue.der
if [[ -s $local_sbkey && ! -L $local_sbkey ]]; then
    install -m 0644 "$local_sbkey" /usr/share/ublue-os/sb_pubkey.der
else
    curl -fsSL --retry 3 -o /usr/share/ublue-os/sb_pubkey.der "$sbkey"
fi
test -s /usr/share/ublue-os/sb_pubkey.der
if command -v openssl >/dev/null 2>&1; then
    openssl x509 -inform der -in /usr/share/ublue-os/sb_pubkey.der -noout
fi

# Default Kickstart
cat <<EOF >>/usr/share/anaconda/interactive-defaults.ks

# Create log directory
%pre
mkdir -p /tmp/anacoda_custom_logs
%end

# Check if there is a bitlocker partition and ask the user to disable it
%pre --erroronfail --log=/tmp/anacoda_custom_logs/detect_bitlocker.log
DOCS_QR=/tmp/detect_bitlocker_qr.png
IS_BITLOCKER=\$(lsblk -o FSTYPE --json | jq '.blockdevices | map(select(.fstype == "BitLocker")) | . != []')
{ WARNING_MSG="\$(</dev/stdin)"; } << 'WARNINGEOF'
<span size="x-large">Windows Bitlocker partition detected</span>

It might interrupt the installation process.
In such case, please, do <b>one</b> of the following:
    a) Disconnect its storage drive.
    b) Disable Bitlocker in Windows.
    c) Delete it in GNOME Disks.

Do you wish to continue?
WARNINGEOF

if [[ \$IS_BITLOCKER =~ true ]]; then
    qrencode -o \$DOCS_QR "https://www.wikihow.com/Turn-Off-BitLocker"
    _EXITLOCK=1
    _RETCODE=0
    while [[ \$_EXITLOCK -ne 0 ]]; do
        run0 --user=player yad \
            --on-top \
            --timeout=10 \
            --image=\$DOCS_QR \
            --text="\$WARNING_MSG" \
            --button="Yes, I'm aware, continue":0 --button="Cancel installation":10
        _RETCODE=\$?
        case \$_RETCODE in
            0) _EXITLOCK=0; ;;
            10) _EXITLOCK=0; pkill liveinst; pkill firefox; exit 0 ;;
        esac
    done
fi
%end

# Remove the efi dir, must match efi_dir from the profile config
%pre-install --erroronfail
rm -rf /mnt/sysroot/boot/efi/EFI/fedora
%end

# Relabel the boot partition for the
%pre-install --erroronfail --log=/tmp/anacoda_custom_logs/repartitioning.log
set -x
xboot_dev=\$(findmnt -o SOURCE --nofsroot --noheadings -f --target /mnt/sysroot/boot)
if [[ -z \$xboot_dev ]]; then
  echo "ERROR: xboot_dev not found"
  exit 1
fi
e2label "\$xboot_dev" "bazzite_xboot"
%end

# Open a dialog with the installation logs
%onerror
run0 --user=player yad \
    --timeout=0 \
    --text-info \
    --no-buttons \
    --width=600 \
    --height=400 \
    --text="An error occurred during installation. Please report this issue to the developers." \
    < /tmp/anaconda.log
%end

ostreecontainer --url=$imageref:$imagetag --transport=containers-storage --no-signature-verification
%include /usr/share/anaconda/post-scripts/install-configure-upgrade.ks
%include /usr/share/anaconda/post-scripts/disable-fedora-flatpak.ks
%include /usr/share/anaconda/post-scripts/install-flatpaks.ks
%include /usr/share/anaconda/post-scripts/restore-selinux-labels.ks
%include /usr/share/anaconda/post-scripts/secureboot-enroll-key.ks
%include /usr/share/anaconda/post-scripts/secureboot-docs.ks

EOF

# Signed Images
cat <<EOF >>/usr/share/anaconda/post-scripts/install-configure-upgrade.ks
%post --erroronfail --log=/tmp/anacoda_custom_logs/bootc-switch.log
bootc switch --mutate-in-place --enforce-container-sigpolicy --transport registry $imageref:$imagetag
%end
EOF

# Enroll Secureboot Key
cat <<EOF >>/usr/share/anaconda/post-scripts/secureboot-enroll-key.ks
%post --erroronfail --nochroot --log=/tmp/anacoda_custom_logs/secureboot-enroll-key.log
set -oue pipefail

readonly ENROLLMENT_PASSWORD="universalblue"
readonly SECUREBOOT_KEY="$SECUREBOOT_KEY"

if [[ ! -d "/sys/firmware/efi" ]]; then
	echo "EFI mode not detected. Skipping key enrollment."
	exit 0
fi

if [[ ! -f "\$SECUREBOOT_KEY" ]]; then
	echo "Secure boot key not provided: \$SECUREBOOT_KEY"
	exit 0
fi

SYS_ID="\$(cat /sys/devices/virtual/dmi/id/product_name)"
if [[ ":Jupiter:Galileo:" =~ ":\$SYS_ID:" ]]; then
	echo "Steam Deck hardware detected. Skipping key enrollment."
	exit 0
fi

mokutil --timeout -1 || :
echo -e "\$ENROLLMENT_PASSWORD\n\$ENROLLMENT_PASSWORD" | mokutil --import "\$SECUREBOOT_KEY" || :
%end
EOF

cat <<EOF >>/usr/share/anaconda/post-scripts/secureboot-docs.ks
%post --nochroot --log=/tmp/anacoda_custom_logs/secureboot-docs.log
SECUREBOOT_KEY="$SECUREBOOT_KEY"
SECUREBOOT_DOC_URL="$SECUREBOOT_DOC_URL"
SECUREBOOT_DOC_URL_QR="$SECUREBOOT_DOC_URL_QR"

LC_ALL=C mokutil -t "\$SECUREBOOT_KEY" | grep -q "is already in the enrollment request" && \
    run0 --user=player yad --timeout=0 --on-top --button=Ok:0 --image="\$SECUREBOOT_DOC_URL_QR" --text="<b>Secure Boot Key added:</b>\nPlease check the documentation to finish enrolling the key\n\$SECUREBOOT_DOC_URL"
%end
EOF

qrencode -o "$SECUREBOOT_DOC_URL_QR" "$SECUREBOOT_DOC_URL"

# TODO (@Zeglius): Hide grub by default and set timeout to 5 seconds
# # Hide grub by default and set timeout to 5 seconds
# mkdir -p /boot/grub2
# cat >>/boot/grub2/grub.cfg <<'EOF'

# # Setup for liveisos
# set menu_auto_hide=2
# set timeout_style=hidden
# set timeout=5
# EOF

### Livecds runtime tweaks ###

# Disable services
(
    set +e
    for s in \
        rpm-ostree-countme.service \
        tailscaled.service \
        bazzite-hardware-setup.service \
        ublue-hardware-setup.service \
        bootloader-update.service \
        brew-upgrade.timer \
        brew-update.timer \
        brew-setup.service \
        rpm-ostreed-automatic.timer \
        uupd.timer \
        ublue-guest-user.service \
        ublue-os-media-automount.service \
        ublue-system-setup.service \
        bazzite-flatpak-manager.service \
        ublue-flatpak-manager.service \
        flatpak-add-fedora-repos.service \
        greenboot-set-rollback-trigger.service \
        greenboot-healthcheck.service \
        input-remapper.service \
        switcheroo-control.service \
        check-sb-key.service; do
        if systemctl list-unit-files "$s" >/dev/null 2>&1; then
            systemctl disable "$s"
        fi
    done

    for s in \
        podman-auto-update.timer \
        bazzite-user-setup.service \
        ublue-user-setup.service; do
        if systemctl --global list-unit-files "$s" >/dev/null 2>&1; then
            systemctl --global disable "$s"
        fi
    done
)

### Desktop-enviroment specific tweaks ###
# Setup script to show dialog popups at login

# Use GSK_RENDERER=gl for nvidia, workaround for GTK apps not opening.
if [[ $imageref == *-nvidia* ]]; then
    mkdir -p /etc/environment.d /etc/skel/.config/environment.d
    echo "GSK_RENDERER=gl" >>/etc/environment.d/99-nvidia-fix.conf
    echo "GSK_RENDERER=gl" >>/etc/skel/.config/environment.d/99-nvidia-fix.conf
fi

# Reenable nouveau on Bazzite's legacy NVIDIA image. WASD's NVIDIA
# image is named wasd-nvidia and uses the open driver, which has no
# nouveau Vulkan ICD. Matching it here fails the ISO build.
if [[ $imageref == *-nvidia* && $imageref != *wasd-nvidia* ]]; then
    for pkg in nvidia-gpu-firmware mesa-vulkan-drivers; do
        dnf -yq reinstall --allowerasing $pkg ||
            dnf -yq install --allowerasing $pkg
    done
    # Ensure nouveau vulkan icds exist
    (
        shopt -u nullglob
        ls /usr/share/vulkan/icd.d/nouveau_icd.*.json >/dev/null
    ) || {
        echo >&2 "::error::No nouveau vulkan icds found at /usr/share/vulkan/icd.d/nouveau_icd.*.json"
        exit 1
    }
fi

# Determine desktop environment. Must match one of /usr/libexec/livesys/sessions.d/livesys-{desktop_env}
# See https://github.com/ublue-os/titanoboa/blob/6c2e8ba58c7534b502081fe24363d2a60e7edca9/Justfile#L199-L213
desktop_env=""
_session_file="$(find /usr/share/wayland-sessions/ /usr/share/xsessions \
    -maxdepth 1 -type f -not -name '*gamescope*.desktop' -and -name '*.desktop' -printf '%P' -quit)"
case $_session_file in
budgie*) desktop_env=budgie ;;
cosmic*) desktop_env=cosmic ;;
gnome*) desktop_env=gnome ;;
plasma*) desktop_env=kde ;;
sway*) desktop_env=sway ;;
xfce*) desktop_env=xfce ;;
esac

# Install conky to display hardware information on the desktop
# Excluded from GNOME for the time being
if [[ $desktop_env == kde ]]; then
    dnf install -qy --setopt=install_weak_deps=0 conky
fi

# Don't start Steam at login
rm -vf /etc/skel/.config/autostart/steam*.desktop

# Remove packages that shouldn't be used in a live session
# Steam and Lutris stay in the live session so a game can be launched before install.

# Don't check for verified image
rm -vf /etc/profile.d/verify_motd.sh

(
    wallpaper_url=https://github.com/ublue-os/bazzite/raw/refs/heads/main/press_kit/art/Convergence_Wallpaper_DX.jxl
    wallpaper_file=/usr/share/wallpapers/convergence.jxl
    wget -nv -O "$wallpaper_file" "$wallpaper_url"
    rm -f /usr/share/backgrounds/default.xml
)

# Enable on-screen keyboard
if [[ $imageref == *-deck* ]]; then
    # Enable keyboard here
    if [[ $desktop_env == gnome ]]; then
        echo >>/etc/skel/.bash_profile \
            "gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true >/dev/null 2>&1 || :"
        rm -rf /usr/share/gnome-shell/extensions/block-caribou-36@lxylxy123456.ercli.dev
    elif [[ $desktop_env == kde ]]; then
        mv /usr/share/ublue-os/backup/com.github.maliit.keyboard.desktop \
            /usr/share/applications/com.github.maliit.keyboard.desktop || :
    fi
fi

# Change default pins for KDE
if [[ $desktop_env == kde ]]; then
    sed -i '/const allPanels/,$d' /usr/share/plasma/layout-templates/org.kde.plasma.desktop.defaultPanel/contents/layout.js
    # sed's $ is the last line, not a shell variable.
    # shellcheck disable=SC2016
    sed -i '$r /usr/share/plasma/shells/org.kde.plasma.desktop/contents/updates/bazzite-pins.js' /usr/share/plasma/layout-templates/org.kde.plasma.desktop.defaultPanel/contents/layout.js
fi

# Don't start the fedora-welcome app (gnome only)
if [[ $desktop_env == gnome ]]; then
    sed -i 's@\[Desktop Entry\]@\[Desktop Entry\]\nHidden=true@g' /usr/share/anaconda/gnome/org.fedoraproject.welcome-screen.desktop || :
fi

rm -f /usr/share/applications/bbrew.desktop /usr/share/applications/bazzite-steam*.desktop
rm -f /usr/bin/rpm-ostree # Should never under any circumstance be ran on the live ISO

# Set new background for GNOME
if [[ $desktop_env == gnome ]]; then
    glib-compile-schemas /usr/share/glib-2.0/schemas
fi

# Install Gparted
dnf -yq install gparted

# Anaconda's "Install to Hard Drive" opens the old installer. The live
# desktop and the menu get WASD Install instead.
rm -f \
    /usr/share/applications/liveinst.desktop \
    /usr/share/applications/anaconda.desktop \
    /etc/skel/Desktop/liveinst.desktop \
    /etc/skel/Desktop/anaconda.desktop
install -d -m 0755 /usr/share/applications /etc/skel/Desktop
cat > /usr/share/applications/wasd-install.desktop << 'EOF'
[Desktop Entry]
Type=Application
Name=WASD Install
GenericName=WASD Install
Comment=WASD Install on this computer
Exec=wasd-install
Icon=wasd-logo
Terminal=false
Categories=System;
Keywords=install;installer;wasd;
EOF
cp -a /usr/share/applications/wasd-install.desktop /etc/skel/Desktop/wasd-install.desktop
chmod 0755 /usr/share/applications/wasd-install.desktop /etc/skel/Desktop/wasd-install.desktop
test -s /usr/share/applications/wasd-install.desktop
test ! -e /usr/share/applications/liveinst.desktop

###############################
