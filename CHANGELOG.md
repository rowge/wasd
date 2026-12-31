# Changelog

This list follows `origin/normal` and `origin/hardcore`. Newest first.

## Unreleased on hardcore

These commits are on `hardcore` and not yet on `normal`.

- 2026-12-23 `7a85085` Fix WASD Settings Displays labels and Launchers background, and pin 2026-12-21 Bazzite.
- 2026-12-19 `96c5a6c` Add display guard, installer Displays step, unified WASD Settings, and thicker/faster scrolling.
- 2026-12-17 `dd1d376` Point both images at the 2026-12-17 Bazzite stable.
- 2026-12-17 `7e1eb2f` WASD Launchers: scroll 1.5 times as far per mouse-wheel step.
- 2026-12-17 `3d4e1fc` PolyMC: seed Shaders (Classic) and Shaders (Realistic) on every channel.
- 2026-12-13 `6956439` Installer: add friendly labels to Spawn, Game Jolt, Games, and Emulators.
- 2026-12-12 `637f9b7` Theme pack: accept SHA-256 pins (MD5 still accepted); KDE Store top-10 refresh found no changes.
- 2026-12-12 `4f8dcdb` Installer: warn before install when the driver key is not enrolled.
- 2026-12-12 `7ab6dad` Harden WASD per the 2026-12-12 Claude audit (hardcore).
- 2026-12-12 `4ad8d54` Pre-seed a Minecraft shaders instance in PolyMC on the hardcore image.
- 2026-12-11 `af3ac31` wasd-game-power: drop broken performance hold, keep screen-on inhibit.
- 2026-12-10 `ab5ed2e` Trim the image: drop Plasma stock wallpapers, duplicate CJK fonts, package docs, the Bazzite offline manual, the AWS library, extra OCR languages, and four heavy Expose themes.
- 2026-12-08 `4930785` Keep the game library files with the rest of the image in the update layers.
- 2026-12-08 `6a696ab` Update the Expose Air window decoration pin to 7.0.
- 2026-12-08 `6c08b36` Make `/games/roms` folders whose ROMs join the Steam library and start in their emulator.
- 2026-12-08 `7ea80fb` Put games from WASD Launchers in the Steam library as shortcuts that open the right launcher.
- 2026-12-08 `c14906a` Point both images at the 2026-12-07 Bazzite stable.

## normal

- 2026-12-19 `f5bd600` Ship the two Minecraft shader instances, faster Launchers scrolling, the audit hardening, and the 2026-12-17 Bazzite pin on the normal image.
- 2026-12-11 `b5b8896` Ship the game library, ROM folders, the smaller image, and the game-power fix on the normal image.
- 2026-12-08 `e11366e` Point both images at the 2026-12-07 Bazzite stable.
- 2026-12-05 `d197477` Ship the see-through Grok theme on the normal image.
- 2026-12-05 `0f8bf18` Ship the hardcore system on the normal image.
- 2026-12-05 `417afb7` Offer Anton, Sunshine, and OpenDeck on the normal image.
- 2026-12-04 `d58fe42` Fix the audit findings in the image and the installer, and queue each channel on its own so a hardcore push can sit beside a waiting normal build on the one builder.
- 2026-12-03 `d45dff8` Ship the hardcore system changes on the normal image.
- 2026-09-26 `f96f2b6` Add the first WASD desktop image recipe.
