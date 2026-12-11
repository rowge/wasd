# Next build

Changes to the distribution wait here until a build. Nothing is waiting. The normal image and the hardcore image both start from Bazzite stable 45.20261207. AMD was created 2026-12-07T04:54:35Z. NVIDIA was created 2026-12-07T04:56:56Z. The hardcore tree differs by two deleted screenshots, and those files are not in the image. Pushing main does not start a build.

## The normal image

Both images install Anton. fontconfig answers Impact and Impact Condensed with Anton. The family name stays Anton. The channel argument chooses the image tag, normal or hardcore. It does not choose the font.

The launcher order in Install WASD and WASD Launchers is Battle.net, Rockstar Launcher, Epic Games, Epic Games (Windows), GOG Galaxy, Ubisoft Connect, Star Citizen, Minecraft Java, Minecraft Bedrock, FTB (modded Minecraft), PolyMC (modded Minecraft), MultiMC (modded Minecraft), CurseForge (modded Minecraft), Spawn, and Game Jolt. Spawn and Game Jolt start checked. The others start off.

Epic Games is the Linux launcher. Its games stay out of `/games/epic`, and that row has no Reinstall. Epic Games (Windows) is the Windows installer. Its games folder is `/games/epic`, mounted on `C:\Program Files\Epic Games`, and Reinstall stays. A Linux Epic game keeps Epic's Proton when it is GE-Proton 11-14 or newer and this Bazzite has the Easy Anti-Cheat update. An older Proton, or a Bazzite image without that update, hands the game to umu with GE-Proton. Fortnite is installed from that Linux launcher. When the game is handed to umu, the id is `umu-fn`.

GOG Galaxy keeps its games in `/games/gog`, mounted on `C:\Program Files\GOG Galaxy\Games`. Reinstall stays. Game Jolt keeps its games in `/games/gamejolt`. Spawn keeps its games on Spawn's servers. Neither of those two rows has Reinstall.

The kernel command line sets kexec off, `lockdown=integrity`, and `intel_iommu=on`. It does not set `iommu=pt`.

Emulators start unchecked: RetroArch, Dolphin, PCSX2, and RPCS3. They show up under Games, in Emulators.

The Games menu order is Browser games, Real Games, then Emulators. Browser games are Starship, Kitten Cannon, Line Rider, and QWOP. Each one opens in the browser. itch.io, 0 A.D., OpenTTD, SuperTuxKart, Luanti, Battle for Wesnoth, and Freeciv start checked under Real Games.

The disk page says "The selected drive will be wiped. /games is set up with it." The buttons are Choose drives and Install WASD. On one drive that can be split, the choices are Configure /games and Use one partition. The install dialog is titled Install WASD, and Yes stays off until "I read the order" is checked.

The image drops Plasma's extra wallpapers, the duplicate Chinese, Japanese, and Korean fonts, the offline Bazzite manual, the package docs, an AWS library nothing uses, and every text-recognition language except English. Noto Sans CJK, the default Plasma wallpaper, and man pages stay. The recipe does not record how many bytes that removes.

The name in os-release is WASD. Last Update is the Pacific day the image was built. A text login says Welcome to WASD, and that WASD is based on Bazzite.
