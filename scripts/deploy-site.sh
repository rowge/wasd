#!/usr/bin/env bash
# Publish the WASD site from site/ in the main checkout.
#
# 1. Cloudflare Pages project "wasd" (what https://wasd.run serves today), with
#    the same wrangler command as before.
# 2. Bunny Storage zone "wasd" (served by https://wasd-site.b-cdn.net), then a
#    purge of the wasd-site pull zone cache.
#
# Each *.html page except index.html is also stored as <page>/index.html, so
# the extensionless URL (/about, /usb, ...) works on Bunny like it does on Pages.
# Files in the storage zone that are no longer in site/ are removed.
#
#   scripts/deploy-site.sh              deploy to Cloudflare Pages, then Bunny
#   scripts/deploy-site.sh --bunny-only  update only the Bunny copy
#   scripts/deploy-site.sh --dry-run     show what the Bunny upload would change
#
# Cloudflare is deployed first. A Bunny failure is reported and makes the
# script exit nonzero, but it does not undo the Cloudflare deploy.
set -uo pipefail

repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
site="$repo/site"
storage_password_file="$HOME/.config/bunny/wasd-site.storage-password"
api_key_file="$HOME/.config/bunny/api-key"
storage_url="https://la.storage.bunnycdn.com/wasd"
site_pull_zone=7251597

bunny_only=0
dry=0
for arg in "$@"; do
  case $arg in
    --bunny-only) bunny_only=1 ;;
    --dry-run) dry=1; bunny_only=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

[[ -f $site/index.html ]] || { echo "no $site/index.html" >&2; exit 1; }

cf_status=0
if (( ! bunny_only )); then
  export PATH="$HOME/.deno/bin:$PATH"
  export CLOUDFLARE_API_TOKEN="$(cat "$HOME/.config/cloudflare/api_token")"
  export CLOUDFLARE_ACCOUNT_ID=f194dc8b41b42b51848367c48c5a3999
  (cd "$repo" && deno run -A npm:wrangler@4.45.2 pages deploy site --project-name wasd --branch main) || cf_status=$?
  if (( cf_status )); then
    echo "Cloudflare Pages deploy failed (exit $cf_status); still updating Bunny" >&2
  fi
fi

python3 - "$site" "$storage_password_file" "$api_key_file" "$storage_url" "$site_pull_zone" "$dry" <<'PY'
import hashlib, json, os, sys, urllib.error, urllib.parse, urllib.request

site, pw_file, key_file, base, zone, dry = sys.argv[1:7]
dry = dry == "1"

def secret(path):
    with open(os.path.expanduser(path), encoding="utf-8") as f:
        return f.read().strip()

try:
    pw = secret(pw_file)
except OSError:
    print(f"Bunny storage password {pw_file} is not readable", file=sys.stderr)
    sys.exit(1)

def call(method, url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.status, resp.read()

# Wanted objects: every file in site/, plus <page>/index.html for each page.
want = {}
for root, dirs, files in os.walk(site):
    dirs[:] = [d for d in dirs if not d.startswith(".")]
    for name in files:
        if name.startswith("."):
            continue
        full = os.path.join(root, name)
        rel = os.path.relpath(full, site).replace(os.sep, "/")
        with open(full, "rb") as f:
            body = f.read()
        want[rel] = body
        if rel.endswith(".html") and rel != "index.html" and "/" not in rel:
            want[rel[:-5] + "/index.html"] = body

def listing(path=""):
    out = {}
    _, data = call("GET", f"{base}/{path}", headers={"AccessKey": pw, "Accept": "application/json"})
    for e in json.loads(data):
        p = path + e["ObjectName"]
        if e["IsDirectory"]:
            out.update(listing(p + "/"))
        else:
            out[p] = (e["Checksum"] or "").lower()
    return out

try:
    have = listing()
except Exception as e:
    print(f"Bunny storage listing failed: {e}", file=sys.stderr)
    sys.exit(1)

changed = 0
failed = 0
for rel in sorted(want):
    digest = hashlib.sha256(want[rel]).hexdigest()
    if have.get(rel) == digest:
        continue
    changed += 1
    if dry:
        print(f"would upload {rel}")
        continue
    try:
        call("PUT", f"{base}/{urllib.parse.quote(rel)}", data=want[rel],
             headers={"AccessKey": pw, "Checksum": digest.upper(), "Content-Type": "application/octet-stream"})
        print(f"uploaded {rel}")
    except Exception as e:
        failed += 1
        print(f"FAILED upload {rel}: {e}", file=sys.stderr)

for rel in sorted(set(have) - set(want)):
    changed += 1
    if dry:
        print(f"would delete {rel}")
        continue
    try:
        call("DELETE", f"{base}/{urllib.parse.quote(rel)}", headers={"AccessKey": pw})
        print(f"deleted {rel}")
    except Exception as e:
        failed += 1
        print(f"FAILED delete {rel}: {e}", file=sys.stderr)

if dry:
    print(f"dry run: {changed} Bunny change(s)")
    sys.exit(0)

if failed:
    print(f"Bunny update finished with {failed} failure(s)", file=sys.stderr)
    sys.exit(1)

# Check the stored checksums match site/.
have = listing()
bad = [rel for rel in want if have.get(rel) != hashlib.sha256(want[rel]).hexdigest()]
extra = sorted(set(have) - set(want))
if bad or extra:
    print(f"Bunny storage does not match site/: differs {bad}, extra {extra}", file=sys.stderr)
    sys.exit(1)

if changed:
    try:
        key = secret(key_file)
        call("POST", f"https://api.bunny.net/pullzone/{zone}/purgeCache", data=b"", headers={"AccessKey": key})
        print("purged the wasd-site pull zone cache")
    except Exception as e:
        print(f"FAILED to purge the wasd-site pull zone cache: {e}", file=sys.stderr)
        sys.exit(1)
print(f"Bunny storage matches site/ ({len(want)} objects, {changed} changed)")
PY
bunny_status=$?

if (( cf_status )); then exit "$cf_status"; fi
exit "$bunny_status"
