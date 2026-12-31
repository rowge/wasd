# Promote hardcore to normal

Every line needs pasted command output tied to one `hardcore` commit SHA. Allowed states are `verified`, `failed`, or `N/A (reason)`. A new `hardcore` commit makes earlier checks stale. Do not skip a line.

Record the SHA first:

```bash
git fetch origin normal hardcore
git rev-parse origin/hardcore
```

SHA: ________  Date: ________

## 1. Scope

```bash
git log --oneline origin/normal..origin/hardcore
git diff --stat origin/normal origin/hardcore
```

State: ________

## 2. Build WASD on that SHA

AMD and NVIDIA jobs for **Build WASD** on the SHA above. Record run IDs and conclusions.

State: ________

## 3. Static checks on that SHA

`checks.yml` on the same SHA: `bash -n`, `py_compile`, every `--self-check` suite, `shellcheck`, `actionlint`, and `scripts/check-site.py`.

State: ________

## 4. VM farm

`/var/lib/wasd-tests/status.json` shows `ok` for `amd-hc` and `nvidia-hc`. Each result matches that ISO's `.sha256`.

State: ________

## 5. Install to disk

Install the tested ISO on real hardware or a VM. Confirm first boot and the MOK warning. Record the ISO SHA-256.

State: ________

## 6. Owner runtime checks

Owner-named checks for that build, for example Displays labels, Launchers background, and the display guard when those are in the wave.

State: ________

## 7. Site pages on `main`

`site/known-issues.html` and `site/achievements.html` match the promoted diff. Check the links.

State: ________

## 8. Promotion

One squash commit on top of `origin/normal`. Keep the two `wasd-screenshots/` PNGs. Wait for Ben's explicit sign-off. Never force-push.

State: ________

## 9. After promotion

The `normal` build succeeded. The farm passed for the normal editions. The published ISO `.sha256` matches the ISO that was tested.

State: ________
