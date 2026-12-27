# WASD changelog

Work that landed on the hardcore and normal branches.

## Anton font for Impact (2026-11-15)

WASD installs the Anton font, and fontconfig answers Impact and Impact Condensed with it while the family name stays Anton (39b3786). It reached the normal image with Sunshine and OpenDeck in 417afb7.

## Spawn in WASD Launchers (2026-11-18)

Spawn was added to WASD Launchers (23326b1). A follow-up note recorded that the sign-in test covers Spawn (00b19ad).

## Games and Emulators in WASD Install and the Games menu (2026-11-18 to 2026-11-20)

WASD Install gained a Games and Emulators step, and those apps were put in the Games menu, with Flatpak overrides for RetroArch, Dolphin, PCSX2, and RPCS3 (3d0d5c3). The change shipped on the normal image in 03ca800.

## Faster install copy (2026-11-23 to 2026-11-24)

The installer reads the live image in larger pieces and skips trimming a new games drive, so installing copies faster (9330ba8). It shipped on the normal image in 77c5cc8.

## Xwayland client cap raised to 2048 (2026-11-23 to 2026-11-24)

Xwayland starts with a client cap of 2048 on every image (391445d), and the Xwayland programs were kept with the rest of the image in the update layers (5ec4b23). It shipped on the normal image in 77c5cc8.

## Games drive added to Steam (2026-11-25 to 2026-11-26)

Steam was set up to use the games drive (6814e66), and Bazzite's update layer was cleared on the saved Steam script so the change sticks (f4ce123). It shipped on the normal image in 593837a.

## /games as the default, with an existing Windows Steam library (2026-11-27 to 2026-11-28)

The installer makes /games the default and uses a Windows Steam library when one is already there (6647adf). It shipped on the normal image in e24b9c4.

## Install order shown, Game Jolt and Spawn checked (2026-11-27 to 2026-11-28)

WASD Install shows the install order before the Install WASD button, and Game Jolt and Spawn start checked (65df651). The image check was updated to allow that button (ad62872). It shipped on the normal image in e24b9c4.

## Saved Wi-Fi profile and scrolling Wi-Fi list (2026-11-27 to 2026-11-28)

The Wi-Fi chosen during install is saved as a NetworkManager profile in its connection directory, and NetworkManager is allowed to read that file (871a239, 7b31906). The Wi-Fi networks show in a scrolling frame and the saved profile is kept (56803bf). It shipped on the normal image in e24b9c4.

## Saved choices on reinstall, and restoring the previous home (2026-11-28 to 2026-11-29)

On a reinstall, the first screen offers the last install's choices, says where Wi-Fi is chosen, and can show the passphrase (ca7fef6, dedaf87). The saved choices are read from the games drive even when it is not mounted yet (2cc792c), and this shipped on normal in 665720f. A one-click reinstall also restores the previous home directory (cfe7a0a).

## Sunshine and OpenDeck offered in the installer (2026-11-28 to 2026-12-05)

The installer offers Sunshine and OpenDeck as unchecked apps (13d5e9e, 358d20b). They reached the normal image in 91e665b and 417afb7.

## Linux Epic Games launcher and its Proton choice (2026-12-02 to 2026-12-04)

The Linux Epic Games launcher was added beside the Windows installer (f187f6e, f3ffa52). Linux Epic games were first run on the same Proton as the Windows launcher (fa7c091, fb8d40f), then on GE-Proton so Fortnite can play a trailer (886a0a0). Later, Epic's current Proton is left in place when Bazzite can run it (713385d).

## Easy Anti-Cheat boot settings (2026-12-02)

kexec is disabled at boot for Easy Anti-Cheat (fec3f5f). Kernel lockdown and the Intel IOMMU are turned on at boot as well (f296dce).

## Stale GnuPG keybox lock cleared before the wallet opens (2026-12-03)

A stale GnuPG keybox lock is dropped before the wallet opens, so the key still opens after a reboot (44bdbdb). The helper was kept with the rest of the image in the update layers (41d9f0a).

## December 4 audit fixes and per-channel build queue (2026-12-04)

The audit findings in the image and the installer were fixed (d58fe42). The build workflow now queues each channel on its own, so a hardcore push can sit beside a waiting normal build on the one builder.

## Terminal greeting with the menu W and system stats (2026-12-04)

Opening a terminal shows the menu W, drawn large, with the system stats beside it (729efb1).

## Image signing login for cosign (2026-12-04)

The build gives cosign the same GHCR login the image push already used, so signing the pushed image works (bf1ef62).

## Driver-key warning fixes (2026-12-05 to 2026-12-12)

The driver-key warning stops when the Universal Blue key is already enrolled (11fa68e). The installer warns before install when Secure Boot is on and the driver key is not enrolled (4f8dcdb), and that shipped on normal in f5bd600.

## See-through Grok terminal theme (2026-12-05)

Grok uses the terminal theme so the rest of the window stays see-through, while the band behind a sent message stays solid (f669513, c538e64). It was noted for the next hardcore image in 98bbfa0 and shipped on normal in d197477.

## Game library: launcher games and ROMs become Steam shortcuts (2026-12-08 to 2026-12-11)

Games from WASD Launchers go into the Steam library as shortcuts that open the right launcher (7ea80fb). /games/roms has folders whose ROMs join the same library and start in their emulator (6c08b36). The game library files stay with the rest of the image (4930785), and it shipped on normal in b5b8896.

## Smaller image (2026-12-10 to 2026-12-11)

The image was trimmed by dropping Plasma stock wallpapers, duplicate CJK fonts, package docs, the Bazzite offline manual, the AWS library, extra OCR languages, and four heavy Expose themes (ab5ed2e). It shipped on normal in b5b8896.

## Game-power fix (2026-12-11)

wasd-game-power dropped the broken performance hold and kept the screen-on inhibit while a game is open (af3ac31). It shipped on normal in b5b8896.

## Minecraft shader instances in PolyMC (2026-12-12 to 2026-12-19)

A Minecraft shaders instance was pre-seeded in PolyMC on hardcore (4ad8d54). It became two instances, Shaders (Classic) and Shaders (Realistic), on every channel (3d4e1fc), and shipped on normal in f5bd600.

## December 12 audit hardening (2026-12-12 to 2026-12-19)

WASD was hardened per the December 12 audit: no-follow privileged writes, auth_admin_keep on org.wasd.* actions with first-boot-only rules, signed image pulls, and safer disk, rollback, and download handling (7ab6dad). It shipped on normal in f5bd600.

## Theme pack accepts SHA-256 pins (2026-12-12 to 2026-12-19)

The theme pack accepts SHA-256 pins, and MD5 pins are still accepted (637f9b7). It shipped on normal in f5bd600.

## Friendly installer labels (2026-12-13 to 2026-12-19)

The installer shows friendly labels for Spawn, Game Jolt, Games, and Emulators (6956439). It shipped on normal in f5bd600.

## Faster and thicker scrolling (2026-12-17 to 2026-12-25)

WASD Launchers scrolls 1.5 times as far per mouse-wheel step (7e1eb2f). Scrollbars were made thicker and mouse-wheel scrolling faster across the WASD apps (96c5a6c). It shipped on normal in 61fd3ac.

## Display guard, installer Displays step, and unified WASD Settings (2026-12-19 to 2026-12-25)

A display guard keeps refresh rates and monitor layout after wake, the installer gained a Displays step, and Look, Displays, and Launchers were combined into one WASD Settings app (96c5a6c). The Displays checkbox labels and the Launchers background were fixed in 7a85085. It shipped on normal in 61fd3ac.

## /games low-space warning (2026-12-27)

Hardcore warns once a day when the drive mounted at /games is low on space, below 20 GiB free or below 10% free, whichever is smaller (266d099). It is still in testing and is not on the normal download.
