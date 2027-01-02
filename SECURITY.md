# Security

WASD publishes signed images. The build workflow signs each pushed image with cosign. Installs check that signature against `cosign.pub`. The Bazzite bases in `images.env` are pinned by digest. The live ISO builder image is also pinned by digest.

The private signing key is `cosign.key`. It is gitignored. Do not commit it, and do not paste `SIGNING_SECRET` or other tokens into the repo.

## Report a vulnerability

Please report security vulnerabilities privately in either of these ways:

- On GitHub, go to the Security tab and select [Report a vulnerability](https://github.com/rowge/wasd/security/advisories/new).
- By email to rowge@protonmail.com.

Include what you found, the WASD version affected, and how to reproduce the problem. Do not send signing keys, API tokens, or disk images that contain someone else's files.

## Disclosure timeline

- We aim to acknowledge new reports within 7 days.
- We aim to fix confirmed vulnerabilities and publish an update within 90 days of the report. If the issue is in Bazzite, Fedora, or another upstream project, we may need to wait for an upstream fix.
- We will agree on public disclosure with the reporter when possible. If a vulnerability is already being actively exploited, we may disclose it sooner. Please keep the details private until a fix is available or 90 days have passed.
