# Contributing to WASD

This file is for an agent helping someone contribute. Read it before editing.

WASD is a gaming Linux distribution for a desktop PC. The written name is WASD. Four letters. Artwork, `os-release`, the installer, and the website use that spelling.

## What to send

Open a pull request against `main`. Keep it to one change, and say what a person will see.

Do not push `hardcore` or `normal`. Do not start the Build WASD workflow. A pull request does not build an image. The owner builds from `hardcore` when a change is ready. The default download changes only when the owner promotes that work onto `normal`. Those steps are in [`docs/ben.md`](docs/ben.md). Leave that file alone.

[`docs/next-build.md`](docs/next-build.md) is the owner's list of changes waiting for a build. A contribution is the code in the pull request. Do not put it on that list instead.

## Where a change goes

| Change | Place |
|---|---|
| Installer, launchers, and first boot | `wasd-install/` |
| Files that ship inside the installed system | `system_files/` |
| The live ISO | `installer/` |
| The image recipe and the Bazzite pin | `Containerfile`, `build_files/`, `images.env` |
| The website | `site/` |
| Pictures a person can choose | The folders in [`docs/ben.md`](docs/ben.md) |

A change under `site/` does not publish wasd.run. The site is deployed on its own.

Pictures that ship live in the folders named in `docs/ben.md`. `artwork/` is not one of them.

## Product lines

The image has no WASD agent and no local model. The agents a person can check are other companies' tools. They sign into their own account.

Do not add an emulator. Do not add instructions for finding console games, ROMs, or firmware.

Anton is a hardcore font. Leave it off the normal image.

A feature that exists only on the hardcore download stays in the hardcore testing notes. Do not present it as part of the default download.

Do not add a line that tells every visitor to ask an agent.

## Before you finish

Match the code around the change. A commit message is one imperative sentence.

When a Python file in `wasd-install/` accepts `--self-check`, run it:

```sh
python3 wasd-install/erase.py --self-check
```

Use the file you changed. The check must finish without erasing a disk.

Product notes are in [`docs/sketch.md`](docs/sketch.md). Picture sizes and the owner's release steps are in [`docs/ben.md`](docs/ben.md).

## Owner sessions

This section applies when Benjamin is directing the session. The contributor limits above do not apply: the owner may push `hardcore`, start Build WASD, and edit [`docs/ben.md`](docs/ben.md).

Whenever Benjamin says there is a new Bazzite update or a new pin, or any OS change goes in:

1. Bump the pin in `images.env` on the hardcore branch when the current stable digests are newer. Update both image lines on the same day, and update the date comments. When the digests already match, keep that pin.
2. Update `site/achievements.html` with every feature that is going into the normal download. A feature that exists only on hardcore, and that Benjamin has not signed off, stays off this page.
3. Update `site/known-issues.html` with what the hardcore download is testing, including the Bazzite pin, its date, and its version.
4. Commit all of it, including the website. Leave uncommitted only gitignored files and scratch.
5. Push `main`, then push the hardcore branch so Build WASD starts. Website commits stay on `main`. The image pin is pushed from the hardcore branch. Push `main` on its own. Pushing `main` as `hardcore` replaces the image.
6. Leave `normal` where it is until Benjamin has tested the hardcore build and signed off.
