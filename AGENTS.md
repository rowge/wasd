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

A change under `site/` does not publish wasd.run by itself. Publishing is an owner step. It is in Owner sessions below.

Pictures that ship live in the folders named in `docs/ben.md`. `artwork/` is not one of them.

## Product lines

The image has no WASD agent and no local model. The agents a person can check are other companies' tools. They sign into their own account.

Do not add copyrighted content, proprietary game files, ROMs, BIOS or firmware images, piracy tools, or anything you do not have the right to redistribute. Do not add instructions or links for finding console games, ROMs, or firmware.

Both images install Anton. fontconfig answers Impact and Impact Condensed with it. The family name stays Anton.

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

### Branches

`hardcore` is the testing branch. New features go in one after another as separate commits. Benjamin runs hardcore on SoulForge, updates, tests, sends fixes, updates hardcore again, and retests. Hardcore collects several commits in a row. When he says all of it is good, those hardcore changes go to `normal` as one commit, a squash of the tested work. `normal` is the default download.

`main` holds the website and the owner docs. The branches diverge. That is expected. Leave the divergence alone.

Image and OS changes are committed on the hardcore branch, in a worktree of hardcore, and pushed with `git push origin hardcore`. Website and docs changes are committed on `main` and pushed with `git push origin main`. Never force-push. From the main checkout, `git push origin HEAD:hardcore` would put main's older OS tree on hardcore. Use the hardcore worktree for that push.

Leave `normal` where it is until Benjamin has tested the hardcore build and signed off.

### Every update

Whenever Benjamin says there is a new Bazzite update or a new pin, or any OS change goes in:

1. On the hardcore worktree, bump the pin in `images.env` when the current stable digests are newer. Update both image lines on the same day, and update the date comments. When the digests already match, keep that pin.
2. On `main`, update `site/achievements.html` with every feature that is going into the normal download. A feature that exists only on hardcore, and that Benjamin has not signed off, stays off this page.
3. On `main`, update `site/known-issues.html` from `git diff origin/normal origin/hardcore`. List each difference the hardcore download is testing, including the Bazzite pin, its date, and its version. When the pin is the only difference, the list says that and stops.
4. Commit the website and the docs on `main`. Commit the image change on hardcore. Leave uncommitted only the files in Stays out of the repo.
5. Publish the site. A site page that changed goes to wasd.run in the same update. If it is in the build, it is on the live page. From the `main` checkout on the machine holding the Cloudflare token, with `deno` on `PATH` (`~/.deno/bin/deno`):

```sh
scripts/deploy-site.sh
```

`scripts/deploy-site.sh` runs that same Cloudflare Pages deploy first, then uploads `site/` to the Bunny Storage zone `wasd`, which https://wasd-site.b-cdn.net serves, and purges that pull zone's cache. Each page is also stored as `<page>/index.html` so extensionless URLs such as `/about` work on Bunny. `scripts/deploy-site.sh --bunny-only` updates only the Bunny copy, and `--dry-run` shows what the Bunny upload would change. A Bunny failure is reported and makes the script exit nonzero, but the Cloudflare deploy has already happened. The Bunny storage password is `~/.config/bunny/wasd-site.storage-password` and the Bunny API key is `~/.config/bunny/api-key`, both outside the repo.

The Cloudflare token stays in `~/.config/cloudflare/api_token`. The Pages project is `wasd`. The folder is `site/`. The production branch is `main`. That deploy is what https://wasd.run serves. The pages.dev host is `wasd-v7v.pages.dev`.

6. Push `main` with `git push origin main`. Push the hardcore worktree with `git push origin hardcore` so Build WASD starts when the commit touches a build path. Do that before any normal build.
7. Leave `normal` where it is until Benjamin has tested the hardcore build and signed off.

## Stays out of the repo

These stay untracked. Do not commit them, and do not delete them.

- `wasd-install/steamlib.py`
- `system_files/usr/libexec/wasd-steam-launch`
- `artwork/`
- `wasd-screenshots/`
- `distrowatch/`
- `apps-page-updates.txt`
- `buildchanges.txt`
- `what-we-added.txt`
- `laptop.md`
- `claude-audit-prompt.txt`
- `claude-audit-report.md`
- `grok-image-*.jpg`
- `.wrangler/`

`cosign.key` is the image signing private key. It is gitignored. The Cloudflare API token is `~/.config/cloudflare/api_token`, outside the repo. Never commit, print, or copy a private key or that token. `scripts/open-laptop.sh` is tracked and holds a public SSH key. The private key for that script stays off the repo.
