# Known limits

This file lists limits that the current trees actually show. The public known-issues page lives on `main` as `site/known-issues.html`.

## Site pages

On this `hardcore` tree, `site/known-issues.html` still says Battle.net and Minecraft were fixed in an earlier download. `origin/main` has a newer page titled Testing and known issues. That page lists hardcore testing notes and these known issues:

- The EA App does not finish installing.
- Some trailers in the Linux Epic launcher stay quiet.
- Star Citizen shows two errors that ask if you want to see more information.
- The Rockstar Launcher ends on an error. Click OK. It still works.

`origin/main`'s testing list is also behind this `hardcore` tree. It still names Bazzite 45.20261207 and one PolyMC shaders instance. Hardcore now pins Bazzite 45.20261221 and seeds Shaders (Classic) and Shaders (Realistic).

## Verification

The VM farm is described by the promotion checklist as checking the live ISO. Install to disk, first boot, and the MOK warning are still a separate owner check. This checkout cannot read `/var/lib/wasd-tests/status.json`.

`scripts/check-site.py` checks the `site/` folder in this tree. The published site is served from `main`.

## Channels

A `hardcore` build does not replace the default download. Promotion onto `normal` waits for the checklist in `docs/promotion-checklist.md`.
