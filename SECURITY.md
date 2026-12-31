# Security

WASD publishes signed images. The build workflow signs each pushed image with cosign. Installs check that signature against `cosign.pub`. The Bazzite bases in `images.env` are pinned by digest. The live ISO builder image is also pinned by digest.

The private signing key is `cosign.key`. It is gitignored. Do not commit it, and do not paste `SIGNING_SECRET` or other tokens into the repo.

## Report a vulnerability

Use GitHub on [rowge/wasd](https://github.com/rowge/wasd).

Private vulnerability reporting is the preferred path when it is enabled on the repository. If that form is not available, open a [GitHub issue](https://github.com/rowge/wasd/issues) that does not include exploit details, or use the repository Security tab.

Do not send signing keys, API tokens, or disk images that contain someone else's files.
