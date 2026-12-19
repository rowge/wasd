#!/usr/bin/env python3
"""One library for every launcher, and the ROM folder.

The scan finds games that WASD Launchers installed and ROMs dropped in
/games/roms/<system>. Each one becomes a Steam non-Steam shortcut. A game
starts through its own launcher and prefix, and a ROM starts in its emulator.

Steam reads shortcuts.vdf when it starts and writes it back when it quits, so
the shortcuts are only written while Steam is closed. The menu runs a quick
scan before Steam opens. A login timer, a folder watch, and a launcher that
closes run the full scan, which also fetches cover art.

Only shortcuts tagged "WASD Library" are changed. A shortcut the user made by
hand stays. A game whose launcher or ROM folder is missing, such as an
unmounted games drive, keeps its shortcut until that folder is back.
"""

import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zlib
from pathlib import Path, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import launchers  # noqa: E402

TAG = "WASD Library"
LAUNCHERS_BIN = "/usr/bin/wasd-launchers"
SELF_BIN = "/usr/libexec/wasd-game-library"
STATE_VERSION = 1
ART_BUDGET_SECONDS = 60
ART_MAX_BYTES = 15 * 1024 * 1024
ART_RETRY_SECONDS = 24 * 3600

RETROARCH = "org.libretro.RetroArch"
DOLPHIN = "org.DolphinEmu.dolphin-emu"
PCSX2 = "net.pcsx2.PCSX2"
RPCS3 = "net.rpcs3.RPCS3"
EMULATOR_NAMES = {
    RETROARCH: "RetroArch",
    DOLPHIN: "Dolphin",
    PCSX2: "PCSX2",
    RPCS3: "RPCS3",
}

_CART = ("zip", "7z")
_DISC = ("cue", "chd", "m3u")


class System:
    def __init__(self, label, emulator, exts, cores=()):
        self.label = label
        self.emulator = emulator
        self.exts = tuple(exts)
        self.cores = tuple(cores)


# Folder names follow the usual frontend names. Cores are tried in order.
# A .bin beside a .cue is part of that disc, so disc systems skip .bin.
SYSTEMS = {
    "nes": System("NES", RETROARCH, ("nes", "fds", "unf", "unif") + _CART, ("mesen", "fceumm", "nestopia")),
    "snes": System("SNES", RETROARCH, ("sfc", "smc", "fig", "swc", "bs") + _CART, ("snes9x", "bsnes", "bsnes_hd_beta")),
    "n64": System("Nintendo 64", RETROARCH, ("n64", "z64", "v64") + _CART, ("mupen64plus_next", "parallel_n64")),
    "gb": System("Game Boy", RETROARCH, ("gb",) + _CART, ("gambatte", "sameboy", "mgba")),
    "gbc": System("Game Boy Color", RETROARCH, ("gbc",) + _CART, ("gambatte", "sameboy", "mgba")),
    "gba": System("Game Boy Advance", RETROARCH, ("gba",) + _CART, ("mgba", "vbam", "vba_next", "gpsp")),
    "nds": System("Nintendo DS", RETROARCH, ("nds",) + _CART, ("melondsds", "melonds", "desmume")),
    "genesis": System("Genesis", RETROARCH, ("md", "gen", "smd", "bin", "68k", "sgd") + _CART, ("genesis_plus_gx", "picodrive")),
    "mastersystem": System("Master System", RETROARCH, ("sms",) + _CART, ("genesis_plus_gx", "picodrive")),
    "gamegear": System("Game Gear", RETROARCH, ("gg",) + _CART, ("genesis_plus_gx",)),
    "segacd": System("Sega CD", RETROARCH, ("iso",) + _DISC, ("genesis_plus_gx", "picodrive")),
    "saturn": System("Saturn", RETROARCH, ("ccd",) + _DISC, ("mednafen_saturn", "yabasanshiro", "yabause")),
    "dreamcast": System("Dreamcast", RETROARCH, ("cdi", "gdi") + _DISC, ("flycast",)),
    "psx": System("PlayStation", RETROARCH, ("pbp", "ccd") + _DISC, ("swanstation", "mednafen_psx_hw", "mednafen_psx", "pcsx_rearmed")),
    "psp": System("PSP", RETROARCH, ("iso", "cso", "pbp", "chd"), ("ppsspp",)),
    "pcengine": System("PC Engine", RETROARCH, ("pce", "sgx") + _DISC + _CART, ("mednafen_pce_fast", "mednafen_pce")),
    "atari2600": System("Atari 2600", RETROARCH, ("a26", "bin") + _CART, ("stella",)),
    "arcade": System("Arcade", RETROARCH, _CART, ("fbneo", "mame2003_plus", "mame")),
    "gc": System("GameCube", DOLPHIN, ("iso", "gcm", "gcz", "rvz", "ciso", "wia", "tgc", "dol", "elf")),
    "wii": System("Wii", DOLPHIN, ("iso", "wbfs", "rvz", "gcz", "ciso", "wia", "wad", "dol", "elf")),
    "ps2": System("PlayStation 2", PCSX2, ("iso", "chd", "cso", "zso", "gz", "cue", "img", "mdf", "nrg", "elf")),
    "ps3": System("PlayStation 3", RPCS3, ("iso",)),
}


class Game:
    def __init__(self, key, name, source, exe, args, icon="", art=None, label=""):
        self.key = key
        self.name = name
        self.source = source
        self.exe = exe
        self.args = list(args)
        self.icon = icon
        self.art = dict(art or {})
        self.label = label or source

    def launch_options(self):
        return " ".join(steam_quote(str(item)) for item in self.args)

    def exe_field(self):
        return '"' + self.exe + '"'

    def appid(self):
        return shortcut_appid(self.exe_field(), self.name)


def shortcut_appid(exe_field, name):
    """Steam's id for a non-Steam shortcut. Grid art is named after it."""
    return (zlib.crc32((exe_field + name).encode("utf-8")) & 0xFFFFFFFF) | 0x80000000


# ---------------------------------------------------------------- binary VDF

def vdf_load(data):
    items, pos = _vdf_read(data, 0)
    return items


def _vdf_cstring(data, pos):
    end = data.index(b"\0", pos)
    return data[pos:end].decode("utf-8", "surrogateescape"), end + 1


def _vdf_read(data, pos):
    items = []
    while True:
        if pos >= len(data):
            raise ValueError("the shortcut list ends early")
        kind = data[pos]
        pos += 1
        if kind == 8:
            return items, pos
        key, pos = _vdf_cstring(data, pos)
        if kind == 0:
            value, pos = _vdf_read(data, pos)
        elif kind == 1:
            value, pos = _vdf_cstring(data, pos)
        elif kind == 2:
            value = struct.unpack_from("<i", data, pos)[0]
            pos += 4
        elif kind == 3:
            value = struct.unpack_from("<f", data, pos)[0]
            pos += 4
        elif kind == 7:
            value = struct.unpack_from("<Q", data, pos)[0]
            pos += 8
        else:
            raise ValueError("the shortcut list has a field this does not read")
        items.append([kind, key, value])


def vdf_dump(items):
    out = bytearray()
    _vdf_write(out, items)
    return bytes(out)


def _vdf_write(out, items):
    for kind, key, value in items:
        out.append(kind)
        out += key.encode("utf-8", "surrogateescape") + b"\0"
        if kind == 0:
            _vdf_write(out, value)
        elif kind == 1:
            out += str(value).encode("utf-8", "surrogateescape") + b"\0"
        elif kind == 2:
            out += struct.pack("<i", int(value))
        elif kind == 3:
            out += struct.pack("<f", float(value))
        elif kind == 7:
            out += struct.pack("<Q", int(value))
    out.append(8)


def _field(entry, name):
    lower = name.lower()
    for item in entry:
        if item[1].lower() == lower:
            return item
    return None


def _get(entry, name, default=None):
    item = _field(entry, name)
    return default if item is None else item[2]


def _set(entry, kind, name, value):
    item = _field(entry, name)
    if item is None:
        entry.append([kind, name, value])
        return True
    if item[2] == value:
        return False
    item[0] = kind
    item[2] = value
    return True


def _tags(entry):
    item = _field(entry, "tags")
    if item is None or item[0] != 0:
        return []
    return [str(value) for kind, _key, value in item[2] if kind == 1]


def _entry_appid(entry):
    value = _get(entry, "appid")
    if not isinstance(value, int):
        return None
    return value & 0xFFFFFFFF


def _signed(appid):
    return appid - (1 << 32) if appid >= (1 << 31) else appid


def new_entry(game, home):
    return [
        [2, "appid", _signed(game.appid())],
        [1, "AppName", game.name],
        [1, "Exe", game.exe_field()],
        [1, "StartDir", '"' + str(home) + '"'],
        [1, "icon", game.icon],
        [1, "ShortcutPath", ""],
        [1, "LaunchOptions", game.launch_options()],
        [2, "IsHidden", 0],
        [2, "AllowDesktopConfig", 1],
        [2, "AllowOverlay", 1],
        [2, "OpenVR", 0],
        [2, "Devkit", 0],
        [1, "DevkitGameID", ""],
        [2, "DevkitOverrideAppID", 0],
        [2, "LastPlayTime", 0],
        [1, "FlatpakAppID", ""],
        [0, "tags", [[1, "0", TAG], [1, "1", game.label]]],
    ]


def _update_entry(entry, game):
    changed = _set(entry, 1, "Exe", game.exe_field())
    changed |= _set(entry, 1, "LaunchOptions", game.launch_options())
    if game.icon and not _get(entry, "icon"):
        changed |= _set(entry, 1, "icon", game.icon)
    if TAG not in _tags(entry):
        tags = _field(entry, "tags")
        if tags is None or tags[0] != 0:
            entry.append([0, "tags", [[1, "0", TAG], [1, "1", game.label]]])
        else:
            tags[2].append([1, str(len(tags[2])), TAG])
        changed = True
    return changed


# ---------------------------------------------------------------- helpers

def _read_json(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def _write_bytes(path, data, mode=0o644):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".wasd-tmp")
    temporary.write_bytes(data)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def _clean_name(text):
    text = " ".join(str(text).replace("\x00", "").split())
    return text[:120]


def steam_is_running():
    flag = os.environ.get("WASD_STEAM_RUNNING")
    if flag in ("0", "1"):
        return flag == "1"
    try:
        names = list(Path("/proc").iterdir())
    except OSError:
        return False
    for name in names:
        if not name.name.isdigit():
            continue
        try:
            command = (name / "cmdline").read_bytes()
        except OSError:
            continue
        if b"steamwebhelper" in command or b"ubuntu12_32/steam" in command or b"steam.sh" in command:
            return True
    return False


def steam_root(home):
    return Path(home) / ".local" / "share" / "Steam"


def steam_users(home):
    folder = steam_root(home) / "userdata"
    if folder.is_symlink() or not folder.is_dir():
        return []
    found = []
    for child in sorted(folder.iterdir()):
        if child.name.isdigit() and child.name != "0" and child.is_dir() and not child.is_symlink():
            found.append(child)
    return found


def _launcher_icon(home, launcher):
    icon = Path(home) / ".local/share/icons/wasd" / f"{launcher.launcher_id}.png"
    if icon.is_file() and not icon.is_symlink():
        return str(icon)
    return ""


def _play(name, args=(), program=None):
    argv = ["--play", name]
    if program:
        argv += ["--program", "/".join(program)]
    return argv + list(args)


def _win_parts(text):
    """C:\\Program Files\\x -> ("c", ["Program Files", "x"])."""
    if not isinstance(text, str) or not text or "\x00" in text:
        return None
    path = PureWindowsPath(text.replace("/", "\\"))
    drive = path.drive.rstrip(":").lower()
    if len(drive) != 1:
        return None
    parts = [part for part in path.parts[1:] if part not in ("", "\\")]
    if any(part in (".", "..") for part in parts):
        return None
    return drive, parts


def host_path(prefix, games, launcher, text):
    """Where a Windows path in this prefix lives on the host."""
    found = _win_parts(text)
    if found is None:
        return None
    drive, parts = found
    if drive == "d":
        return Path(games).joinpath(*parts)
    if drive != "c":
        return None
    link = list(launcher.games_link)
    if link and link[0] == "drive_c":
        inner = link[1:]
        if [p.lower() for p in parts[: len(inner)]] == [p.lower() for p in inner]:
            return Path(games).joinpath(*parts[len(inner):])
    return Path(prefix, "drive_c").joinpath(*parts)


def _reg_unescape(text):
    return text.replace("\\\\", "\x00").replace('\\"', '"').replace("\x00", "\\")


_REG_SECTION = re.compile(r"^\[(.+?)\](?:\s+\d+)?\s*$")
_REG_VALUE = re.compile(r'^"((?:[^"\\]|\\.)*)"="((?:[^"\\]|\\.)*)"\s*$')


def read_reg(path):
    """Sections of a Wine .reg file. Keys are lowercase with single backslashes."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    sections = {}
    current = None
    for line in text.splitlines():
        match = _REG_SECTION.match(line)
        if match:
            current = sections.setdefault(_reg_unescape(match.group(1)).lower(), {})
            continue
        if current is None:
            continue
        match = _REG_VALUE.match(line)
        if match:
            current[_reg_unescape(match.group(1)).lower()] = _reg_unescape(match.group(2))
    return sections


class Scan:
    def __init__(self, home, root):
        self.home = Path(home)
        self.root = Path(root)
        self.games = []
        self.seen = set()

    def add(self, game):
        self.games.append(game)

    def launcher(self, name):
        launcher = launchers.CATALOG[name]
        prefix = launchers._prefix(self.root, launcher)
        games = launchers._games(self.root, launcher)
        return launcher, prefix, games

    def installed(self, name):
        try:
            return not launchers.needs_setup(self.home, name, self.root)
        except launchers.LauncherError:
            return False


# ---------------------------------------------------------------- launchers

_LAUNCHER_LABELS = {
    "Epic Games": "Epic Games",
    "Epic Games (Windows)": "Epic Games",
}


def scan_launchers(scan):
    """Every installed launcher gets its own shortcut, so it opens from Steam too."""
    for name, launcher in launchers.CATALOG.items():
        if not scan.installed(name):
            continue
        scan.seen.add("launchers")
        scan.add(
            Game(
                "launcher:" + launcher.launcher_id,
                name,
                "launchers",
                LAUNCHERS_BIN,
                _play(name),
                _launcher_icon(scan.home, launcher),
                label="WASD Launchers",
            )
        )
    for row in launchers.load_custom(scan.home):
        try:
            if launchers.needs_setup(scan.home, row["name"], scan.root):
                continue
        except launchers.LauncherError:
            continue
        scan.seen.add("launchers")
        scan.add(Game("custom:" + row["id"], row["name"], "launchers", LAUNCHERS_BIN, _play(row["name"]), label="WASD Launchers"))


def _epic_art(images):
    art = {}
    if not isinstance(images, list):
        return art
    for image in images:
        if not isinstance(image, dict):
            continue
        kind = image.get("type")
        url = image.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            continue
        if kind == "DieselGameBoxTall":
            art.setdefault("portrait", url)
        elif kind == "DieselGameBox":
            art.setdefault("wide", url)
            art.setdefault("hero", url)
        elif kind == "DieselGameBoxLogo":
            art.setdefault("logo", url)
        elif kind == "Thumbnail":
            art.setdefault("portrait_fallback", url)
    if "portrait" not in art and "portrait_fallback" in art:
        art["portrait"] = art["portrait_fallback"]
    art.pop("portrait_fallback", None)
    return art


def _epic_uri(namespace, item, app):
    ident = ":".join((namespace, item, app))
    return "com.epicgames.launcher://apps/" + urllib.parse.quote(ident, safe="") + "?action=launch&silent=true"


def _epic_ok(*values):
    return all(isinstance(value, str) and launchers._EPIC_ID.fullmatch(value) for value in values)


def scan_epic_linux(scan):
    name = "Epic Games"
    if not scan.installed(name):
        return
    data = launchers._epic_data_home(scan.home, os.environ) / "com.epicgames.eglv2"
    listing = data / "installations.jsonl"
    if listing.is_symlink() or not listing.is_file():
        return
    try:
        lines = listing.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    scan.seen.add("epic-linux")
    latest = {}
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and isinstance(item.get("installationId"), str):
            latest[item["installationId"]] = item
    catalog = _read_json(data / "cache" / "prod" / "catalog-cache.json") or {}
    items = catalog.get("items") if isinstance(catalog, dict) else None
    items = items if isinstance(items, dict) else {}
    titles = {}
    account = data / "cache" / "prod" / "account"
    if account.is_dir() and not account.is_symlink():
        for cache in account.glob("*/library-cache.json"):
            body = _read_json(cache)
            for row in (body or {}).get("items", []) if isinstance(body, dict) else []:
                if isinstance(row, dict) and isinstance(row.get("appId"), dict):
                    titles[row["appId"].get("itemId")] = row.get("title")
    launcher = launchers.CATALOG[name]
    for item in latest.values():
        if item.get("complete") is not True or item.get("parentInstallationId"):
            continue
        if not item.get("launchExecutable"):
            continue
        namespace, item_id, app = item.get("namespace"), item.get("itemId"), item.get("artifactId")
        if not _epic_ok(namespace, item_id, app):
            continue
        folder = item.get("dir")
        if not isinstance(folder, str) or not Path(folder).is_dir():
            continue
        entry = items.get(item_id, {})
        info = entry.get("item", {}) if isinstance(entry, dict) else {}
        title = info.get("title") if isinstance(info, dict) else None
        title = title or titles.get(item_id) or Path(folder).name
        scan.add(
            Game(
                f"epic-linux:{namespace}:{item_id}:{app}",
                _clean_name(title),
                "epic-linux",
                LAUNCHERS_BIN,
                _play(name, [_epic_uri(namespace, item_id, app)]),
                _launcher_icon(scan.home, launcher),
                _epic_art(info.get("keyImages") if isinstance(info, dict) else None),
                label="Epic Games",
            )
        )


def _epic_windows_catalog(prefix):
    """The Windows launcher's catalog cache is base64 JSON."""
    import base64

    found = {}
    users = Path(prefix) / "drive_c" / "users"
    if not users.is_dir() or users.is_symlink():
        return found
    for cache in users.glob("*/AppData/Local/EpicGamesLauncher/Saved/Data/Catalog/catcache.bin"):
        if cache.is_symlink() or not cache.is_file():
            continue
        try:
            data = json.loads(base64.b64decode(cache.read_bytes()))
        except (OSError, ValueError):
            continue
        for item in data if isinstance(data, list) else []:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                found[item["id"]] = item
    return found


def scan_epic_windows(scan):
    name = "Epic Games (Windows)"
    if not scan.installed(name):
        return
    launcher, prefix, _games = scan.launcher(name)
    manifests = prefix / "drive_c" / "ProgramData" / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    if manifests.is_symlink() or not manifests.is_dir():
        return
    scan.seen.add("epic")
    catalog = _epic_windows_catalog(prefix)
    for path in sorted(manifests.glob("*.item")):
        item = _read_json(path)
        if not isinstance(item, dict) or item.get("bIsIncompleteInstall"):
            continue
        app = item.get("AppName")
        main = item.get("MainGameAppName")
        if main and main != app:
            continue
        namespace, item_id = item.get("CatalogNamespace"), item.get("CatalogItemId")
        if not _epic_ok(namespace, item_id, app):
            continue
        info = catalog.get(item_id, {})
        title = item.get("DisplayName") or info.get("title") or app
        scan.add(
            Game(
                f"epic:{namespace}:{item_id}:{app}",
                _clean_name(title),
                "epic",
                LAUNCHERS_BIN,
                _play(name, [_epic_uri(namespace, item_id, app)]),
                _launcher_icon(scan.home, launcher),
                _epic_art(info.get("keyImages")),
                label="Epic Games",
            )
        )


def scan_gog(scan):
    name = "GOG Galaxy"
    if not scan.installed(name):
        return
    launcher, _prefix, games = scan.launcher(name)
    if games.is_symlink() or not games.is_dir():
        return
    scan.seen.add("gog")
    for info_path in sorted(games.glob("*/goggame-*.info")):
        info = _read_json(info_path)
        if not isinstance(info, dict):
            continue
        game_id = str(info.get("gameId", ""))
        root_id = str(info.get("rootGameId", game_id))
        if not game_id.isdigit() or root_id != game_id:
            continue
        tasks = info.get("playTasks")
        if not isinstance(tasks, list) or not any(isinstance(t, dict) and t.get("isPrimary") for t in tasks):
            continue
        folder = info_path.parent.name
        scan.add(
            Game(
                "gog:" + game_id,
                _clean_name(info.get("name") or folder),
                "gog",
                LAUNCHERS_BIN,
                _play(name, ["/command=runGame", "/gameId=" + game_id, "/path=D:\\" + folder]),
                _launcher_icon(scan.home, launcher),
                {"gog": game_id},
                label="GOG",
            )
        )


# Battle.net's --exec switch takes the product code in capitals, except these.
_BNET_CODES = {
    "wow": "WoW",
    "pro": "Pro",
    "fen": "Fen",
    "hero": "Hero",
    "viper": "VIPR",
}
_BNET_SKIP = {"agent", "battle.net", "bna", "bts"}


def _varint(data, pos):
    shift = 0
    value = 0
    while True:
        if pos >= len(data) or shift > 63:
            raise ValueError("bad varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def proto_fields(data):
    """Top-level protobuf fields as (number, bytes or int)."""
    pos = 0
    fields = []
    while pos < len(data):
        key, pos = _varint(data, pos)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _varint(data, pos)
        elif wire == 2:
            size, pos = _varint(data, pos)
            if pos + size > len(data):
                raise ValueError("bad length")
            value = data[pos : pos + size]
            pos += size
        elif wire == 1:
            value = data[pos : pos + 8]
            pos += 8
        elif wire == 5:
            value = data[pos : pos + 4]
            pos += 4
        else:
            raise ValueError("bad wire type")
        fields.append((number, value))
    return fields


def battlenet_products(data):
    """(uid, product code, install path) from Battle.net's product.db."""
    found = []
    try:
        top = proto_fields(data)
    except ValueError:
        return found
    for number, value in top:
        if number != 1 or not isinstance(value, bytes):
            continue
        try:
            fields = proto_fields(value)
        except ValueError:
            continue
        uid = code = path = ""
        for inner, body in fields:
            if not isinstance(body, bytes):
                continue
            if inner == 1:
                uid = body.decode("utf-8", "replace")
            elif inner == 2:
                code = body.decode("utf-8", "replace")
            elif inner == 3:
                try:
                    for key, setting in proto_fields(body):
                        if key == 1 and isinstance(setting, bytes):
                            path = setting.decode("utf-8", "replace")
                except ValueError:
                    pass
        if uid and code and path:
            found.append((uid, code, path))
    return found


def scan_battlenet(scan):
    name = "Battle.net"
    if not scan.installed(name):
        return
    launcher, prefix, games = scan.launcher(name)
    database = prefix / "drive_c" / "ProgramData" / "Battle.net" / "Agent" / "product.db"
    if database.is_symlink() or not database.is_file():
        return
    try:
        data = database.read_bytes()
    except OSError:
        return
    scan.seen.add("battlenet")
    client = ("drive_c", "Program Files (x86)", "Battle.net", "Battle.net.exe")
    program = client if prefix.joinpath(*client).is_file() else None
    seen = set()
    for uid, code, path in battlenet_products(data):
        if uid.lower() in _BNET_SKIP or code.lower() in _BNET_SKIP or code.lower() in seen:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_]{1,40}", code):
            continue
        host = host_path(prefix, games, launcher, path)
        if host is None or not host.is_dir():
            continue
        seen.add(code.lower())
        title = PureWindowsPath(path.replace("/", "\\")).name or code
        exec_code = _BNET_CODES.get(code.lower(), code.upper())
        scan.add(
            Game(
                "battlenet:" + code.lower(),
                _clean_name(title),
                "battlenet",
                LAUNCHERS_BIN,
                _play(name, ["--exec=launch " + exec_code], program),
                _launcher_icon(scan.home, launcher),
                label="Battle.net",
            )
        )


def scan_ubisoft(scan):
    name = "Ubisoft Connect"
    if not scan.installed(name):
        return
    launcher, prefix, games = scan.launcher(name)
    registry = read_reg(prefix / "system.reg")
    if not registry:
        return
    scan.seen.add("ubisoft")
    pattern = re.compile(r"^software\\(?:wow6432node\\)?ubisoft\\launcher\\installs\\(\d+)$")
    seen = set()
    for section, values in sorted(registry.items()):
        match = pattern.match(section)
        if not match or match.group(1) in seen:
            continue
        folder = values.get("installdir", "")
        host = host_path(prefix, games, launcher, folder)
        if host is None or not host.is_dir():
            continue
        seen.add(match.group(1))
        title = PureWindowsPath(folder.replace("/", "\\").rstrip("\\")).name or match.group(1)
        scan.add(
            Game(
                "ubisoft:" + match.group(1),
                _clean_name(title),
                "ubisoft",
                LAUNCHERS_BIN,
                _play(name, [f"uplay://launch/{match.group(1)}/0"]),
                _launcher_icon(scan.home, launcher),
                label="Ubisoft Connect",
            )
        )


_ROCKSTAR_SKIP = {"launcher", "rockstar games social club", "social club", "rockstar games launcher"}


def scan_rockstar(scan):
    name = "Rockstar Launcher"
    if not scan.installed(name):
        return
    launcher, prefix, games = scan.launcher(name)
    registry = read_reg(prefix / "system.reg")
    if not registry:
        return
    scan.seen.add("rockstar")
    pattern = re.compile(r"^software\\(?:wow6432node\\)?rockstar games\\([^\\]+)$")
    seen = set()
    for section, values in sorted(registry.items()):
        match = pattern.match(section)
        if not match:
            continue
        title = match.group(1)
        if title in _ROCKSTAR_SKIP or title in seen:
            continue
        folder = values.get("installfolder", "")
        host = host_path(prefix, games, launcher, folder)
        if host is None or not host.is_dir() or not any(host.glob("*.exe")):
            continue
        seen.add(title)
        display = PureWindowsPath(folder.replace("/", "\\").rstrip("\\")).name or title
        scan.add(
            Game(
                "rockstar:" + title,
                _clean_name(display),
                "rockstar",
                LAUNCHERS_BIN,
                _play(name, ["-launchTitleInFolder", folder]),
                _launcher_icon(scan.home, launcher),
                label="Rockstar",
            )
        )


def scan_minecraft_instances(scan):
    """PolyMC and MultiMC can start one instance with --launch."""
    for name in ("PolyMC (modded Minecraft)", "MultiMC (modded Minecraft)"):
        if not scan.installed(name):
            continue
        launcher, _prefix, games = scan.launcher(name)
        instances = games / "instances"
        if instances.is_symlink() or not instances.is_dir():
            continue
        scan.seen.add(launcher.launcher_id)
        for config in sorted(instances.glob("*/instance.cfg")):
            folder = config.parent.name
            if folder.startswith(".") or folder.startswith("_"):
                continue
            title = launchers._cfg_value(config, "name") or folder
            scan.add(
                Game(
                    f"{launcher.launcher_id}:{folder}",
                    _clean_name(title),
                    launcher.launcher_id,
                    LAUNCHERS_BIN,
                    _play(name, ["--launch", folder]),
                    _launcher_icon(scan.home, launcher),
                    label="Minecraft",
                )
            )


# ---------------------------------------------------------------- ROMs

def rom_root(root):
    return Path(root) / "roms"


_STEAM_PLAIN = re.compile(r"^[A-Za-z0-9_@%+=:,./-]+$")


def steam_quote(item):
    """One launch-option argument.

    Steam splits LaunchOptions on spaces and honors double quotes; a POSIX
    shell does too. Single quotes (shlex.quote) break on a name such as
    "Kirby's Adventure.nes" when Steam does its own split, so double quotes
    are used, with the shell's special characters escaped.
    """
    if item and _STEAM_PLAIN.fullmatch(item):
        return item
    escaped = "".join("\\" + char if char in '\\"$`' else char for char in item)
    return '"' + escaped + '"'


def games_drive_missing(fstab="/etc/fstab", mount="/games"):
    """True when this install has a games drive in fstab that is not mounted.

    Then the library falls back to ~/Games, where the ROM folders are empty,
    and every ROM shortcut would look removed. ROMs are left alone instead.
    """
    try:
        text = Path(fstab).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    listed = any(
        len(parts) >= 2 and not parts[0].startswith("#") and parts[1] == mount
        for parts in (line.split() for line in text.splitlines())
    )
    return listed and not os.path.ismount(mount)


def ensure_rom_folders(root):
    """Make /games/roms/<system>. A link in the way is left alone."""
    roms = rom_root(root)
    if roms.is_symlink() or not Path(root).is_dir():
        return False
    try:
        roms.mkdir(mode=0o755, exist_ok=True)
        for system in SYSTEMS:
            folder = roms / system
            if folder.is_symlink():
                continue
            folder.mkdir(mode=0o755, exist_ok=True)
    except OSError:
        return False
    return True


def _sfo_title(path):
    """TITLE from a PS3 PARAM.SFO."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return ""
    if len(data) < 20 or data[:4] != b"\0PSF":
        return ""
    keys, values, count = struct.unpack_from("<III", data, 8)
    for index in range(min(count, 256)):
        base = 20 + index * 16
        if base + 16 > len(data):
            break
        key_off, _fmt, length, _max, data_off = struct.unpack_from("<HHIII", data, base)
        start = keys + key_off
        end = data.find(b"\0", start)
        if data[start:end] == b"TITLE":
            raw = data[values + data_off : values + data_off + length]
            return raw.split(b"\0", 1)[0].decode("utf-8", "replace")
    return ""


def _walk(folder, depth=3):
    try:
        children = sorted(folder.iterdir())
    except OSError:
        return
    for child in children:
        if child.name.startswith(".") or child.is_symlink():
            continue
        if child.is_dir():
            if depth > 0:
                yield from _walk(child, depth - 1)
        elif child.is_file():
            yield child


def _m3u_members(path):
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return set()
    members = set()
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#"):
            members.add((path.parent / line).resolve())
    return members


def _rom_game(system, key_path, roms, name):
    rel = key_path.relative_to(roms).as_posix()
    return Game(
        f"rom:{rel}",
        _clean_name(name),
        "rom:" + system,
        SELF_BIN,
        ["--play-rom", system, str(key_path)],
        label=SYSTEMS[system].label,
    )


def scan_roms(scan):
    roms = rom_root(scan.root)
    if roms.is_symlink() or not roms.is_dir():
        return
    if not os.environ.get("WASD_GAMES_ROOT") and games_drive_missing():
        return
    for system, info in SYSTEMS.items():
        folder = roms / system
        if folder.is_symlink() or not folder.is_dir():
            continue
        scan.seen.add("rom:" + system)
        if system == "ps3":
            for eboot in sorted(folder.glob("*/PS3_GAME/USRDIR/EBOOT.BIN")) + sorted(folder.glob("*/USRDIR/EBOOT.BIN")):
                game_dir = eboot.parents[2] if eboot.parents[1].name == "PS3_GAME" else eboot.parents[1]
                sfo = eboot.parents[1] / "PARAM.SFO"
                title = _sfo_title(sfo) or game_dir.name
                scan.add(_rom_game(system, eboot, roms, title))
        files = list(_walk(folder))
        skipped = set()
        for path in files:
            if path.suffix.lower() == ".m3u":
                skipped |= _m3u_members(path)
        for path in files:
            ext = path.suffix.lower().lstrip(".")
            if ext not in info.exts or path.resolve() in skipped:
                continue
            if system == "ps3" and path.name.upper() == "EBOOT.BIN":
                continue
            scan.add(_rom_game(system, path, roms, path.stem))


def find_games(home, root):
    scan = Scan(home, root)
    for step in (
        scan_launchers,
        scan_epic_linux,
        scan_epic_windows,
        scan_gog,
        scan_battlenet,
        scan_ubisoft,
        scan_rockstar,
        scan_minecraft_instances,
        scan_roms,
    ):
        try:
            step(scan)
        except (OSError, ValueError, launchers.LauncherError) as exc:
            print(f"{step.__name__}: {exc}", file=sys.stderr)
    _unique_names(scan.games)
    return scan


def _unique_names(games):
    """Two shortcuts with one name would share a Steam id. Add the store, then a number."""
    counts = {}
    for game in games:
        counts[(game.exe, game.name.lower())] = counts.get((game.exe, game.name.lower()), 0) + 1
    used = set()
    for game in games:
        if counts[(game.exe, game.name.lower())] > 1:
            game.name = f"{game.name} ({game.label})"
        base = game.name
        number = 2
        while (game.exe, game.name.lower()) in used:
            game.name = f"{base} {number}"
            number += 1
        used.add((game.exe, game.name.lower()))


# ---------------------------------------------------------------- state

def state_path(home):
    return Path(home) / ".local/share/wasd/library.json"


def load_state(home):
    data = _read_json(state_path(home))
    if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
        data = {"version": STATE_VERSION}
    for key in ("shortcuts", "art"):
        if not isinstance(data.get(key), dict):
            data[key] = {}
    return data


def save_state(home, state):
    path = state_path(home)
    if path.is_symlink():
        return
    _write_bytes(path, (json.dumps(state, indent=2, sort_keys=True) + "\n").encode("utf-8"))


# ---------------------------------------------------------------- Steam

def _load_shortcuts(path):
    if not path.exists():
        return [[0, "shortcuts", []]], True
    if path.is_symlink() or not path.is_file():
        return None, False
    try:
        items = vdf_load(path.read_bytes())
    except (OSError, ValueError, IndexError, struct.error):
        return None, False
    if not items:
        return [[0, "shortcuts", []]], True
    for item in items:
        if item[0] == 0 and item[1].lower() == "shortcuts":
            return items, True
    return None, False


def sync_user(user, games, seen, home, state):
    """Add, update, and drop this account's WASD shortcuts. Returns True when written."""
    path = user / "config" / "shortcuts.vdf"
    items, ok = _load_shortcuts(path)
    if not ok:
        return False
    block = next(item for item in items if item[0] == 0 and item[1].lower() == "shortcuts")
    known = state["shortcuts"].setdefault(user.name, {})
    wanted = {game.appid(): game for game in games}
    placed = set()
    kept = []
    changed = False
    for _kind, _key, entry in block[2]:
        if not isinstance(entry, list):
            kept.append(entry)
            continue
        appid = _entry_appid(entry)
        ours = TAG in _tags(entry) or (appid is not None and str(appid) in known)
        if ours:
            if appid in wanted and appid not in placed:
                changed |= _update_entry(entry, wanted[appid])
                placed.add(appid)
                kept.append(entry)
                continue
            source = known.get(str(appid), {}).get("source", "")
            if source in seen or not source:
                changed = True
                continue
            kept.append(entry)
            continue
        exe = str(_get(entry, "Exe", "")).strip('"')
        options = str(_get(entry, "LaunchOptions", ""))
        for game in games:
            if game.exe == exe and game.launch_options() == options:
                placed.add(game.appid())
        if appid in wanted:
            placed.add(appid)
        kept.append(entry)
    for appid, game in wanted.items():
        if appid in placed:
            continue
        kept.append(new_entry(game, home))
        placed.add(appid)
        changed = True
    block[2] = [[0, str(index), entry] for index, entry in enumerate(kept)]
    known.clear()
    for game in games:
        known[str(game.appid())] = {"key": game.key, "source": game.source}
    if not changed:
        return False
    backup = path.with_name("shortcuts.vdf.wasd-backup")
    if path.is_file() and not backup.exists():
        try:
            shutil.copy2(path, backup)
        except OSError:
            pass
    _write_bytes(path, vdf_dump(items))
    return True


def sync_steam(home, games, seen, state, running):
    users = steam_users(home)
    if not users:
        return "no-steam"
    if running:
        state["pending"] = True
        return "busy"
    written = False
    for user in users:
        written |= sync_user(user, games, seen, home, state)
    state["pending"] = False
    return "written" if written else "current"


# ---------------------------------------------------------------- art

_ART_NAMES = {"portrait": "{id}p", "wide": "{id}", "hero": "{id}_hero", "logo": "{id}_logo"}


def _has_art(grid, base):
    return any(grid.glob(base + ".*"))


def _gog_art(game_id, fetch_json):
    data = fetch_json(f"https://api.gog.com/products/{game_id}?expand=images")
    images = data.get("images") if isinstance(data, dict) else None
    if not isinstance(images, dict):
        return {}
    art = {}
    for kind, key in (("wide", "logo2x"), ("hero", "background")):
        url = images.get(key)
        if isinstance(url, str) and url:
            art[kind] = ("https:" + url) if url.startswith("//") else url
    return {kind: url for kind, url in art.items() if url.startswith("https://")}


def real_fetch_bytes(url):
    request = urllib.request.Request(url, headers={"User-Agent": "WASD-Library/1"})
    with urllib.request.urlopen(request, timeout=10) as response:
        data = response.read(ART_MAX_BYTES + 1)
    if len(data) > ART_MAX_BYTES:
        raise ValueError("too large")
    return data


def _image_ext(data):
    if data.startswith(b"\x89PNG"):
        return "png"
    if data.startswith(b"\xff\xd8"):
        return "jpg"
    return ""


def fetch_art(home, games, state, fetch_bytes=real_fetch_bytes, budget=ART_BUDGET_SECONDS):
    """Copy cover art into each account's grid folder. Art already there stays."""
    users = steam_users(home)
    if not users:
        return 0
    started = time.monotonic()
    cache = Path(home) / ".cache/wasd/library-art"
    tried = state["art"]
    now = int(time.time())
    count = 0

    def fetch_json(url):
        return json.loads(fetch_bytes(url).decode("utf-8"))

    for game in games:
        if not game.art:
            continue
        if time.monotonic() - started > budget:
            break
        appid = game.appid()
        offered = set(game.art) - {"gog"}
        if "gog" in game.art:
            offered |= {"wide", "hero"}
        missing = []
        for kind, pattern in _ART_NAMES.items():
            if kind not in offered:
                continue
            base = pattern.format(id=appid)
            for user in users:
                if not _has_art(user / "config" / "grid", base):
                    missing.append(kind)
                    break
        if not missing:
            continue
        last = tried.get(game.key, 0)
        if isinstance(last, int) and now - last < ART_RETRY_SECONDS:
            continue
        tried[game.key] = now
        art = dict(game.art)
        if "gog" in art:
            try:
                art.update(_gog_art(art.pop("gog"), fetch_json))
            except Exception:
                art.pop("gog", None)
        for kind in missing:
            url = art.get(kind)
            if not url:
                continue
            name = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
            stored = next(iter(cache.glob(name + ".*")), None) if cache.is_dir() else None
            if stored is None:
                try:
                    data = fetch_bytes(url)
                except Exception:
                    continue
                ext = _image_ext(data)
                if not ext:
                    continue
                stored = cache / f"{name}.{ext}"
                _write_bytes(stored, data)
            base = _ART_NAMES[kind].format(id=appid)
            for user in users:
                grid = user / "config" / "grid"
                if grid.is_symlink() or _has_art(grid, base):
                    continue
                _write_bytes(grid / f"{base}{stored.suffix}", stored.read_bytes())
                count += 1
    return count


# ---------------------------------------------------------------- scan

def scan_main(home, root, quick=False, running=None):
    home = Path(home)
    root = Path(root)
    if os.environ.get("WASD_GAMES_ROOT") or not games_drive_missing():
        ensure_rom_folders(root)
    found = find_games(home, root)
    state = load_state(home)
    if running is None:
        running = steam_is_running()
    status = sync_steam(home, found.games, found.seen, state, running)
    art = 0
    if not quick:
        art = fetch_art(home, found.games, state)
    save_state(home, state)
    return status, found, art


# ---------------------------------------------------------------- ROM launch

def _flatpak_installed(app):
    try:
        return subprocess.run(["flatpak", "info", app], capture_output=True).returncode == 0
    except OSError:
        return False


def _flatpak_location(app):
    try:
        result = subprocess.run(["flatpak", "info", "--show-location", app], capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return Path(result.stdout.strip())


def find_core(home, cores, location):
    """The first core that exists, as RetroArch inside its sandbox sees it."""
    user = Path(home) / ".var/app" / RETROARCH / "config/retroarch/cores"
    bundled = {}
    if location is not None:
        files = location / "files"
        for folder in ("lib/retroarch/cores", "lib/libretro", "lib/x86_64-linux-gnu/libretro", "share/libretro/cores"):
            path = files / folder
            if path.is_dir():
                for core in path.glob("*_libretro.so"):
                    bundled.setdefault(core.name, "/app/" + core.relative_to(files).as_posix())
    for core in cores:
        name = f"{core}_libretro.so"
        if (user / name).is_file():
            return str(user / name)
        if name in bundled:
            return bundled[name]
    return None


def _notify(text):
    print(text, file=sys.stderr)
    try:
        subprocess.Popen(["notify-send", "-a", "WASD", "-i", "wasd-logo", "WASD Library", text])
    except OSError:
        pass


def rom_argv(home, system, path, installed=_flatpak_installed, location=_flatpak_location):
    info = SYSTEMS.get(system)
    if info is None:
        raise SystemExit("That system is not in the ROM folder list.")
    app = info.emulator
    if not installed(app):
        return None, f"Install {EMULATOR_NAMES[app]} from WASD Apps to play {info.label} games."
    base = ["flatpak", "run", app]
    if app == RETROARCH:
        core = find_core(home, info.cores, location(app))
        if core is None:
            names = ", ".join(info.cores)
            return base, f"RetroArch has no {info.label} core yet. Add one of these in its Core Downloader: {names}."
        return base + ["--fullscreen", "-L", core, str(path)], ""
    if app == DOLPHIN:
        return base + ["-b", "-e", str(path)], ""
    if app == PCSX2:
        return base + ["-batch", "-fullscreen", "--", str(path)], ""
    return base + ["--no-gui", str(path)], ""


def play_rom(home, system, path):
    path = Path(path)
    if not path.is_file():
        _notify(f"{path.name} is no longer in the ROM folder.")
        return 1
    argv, message = rom_argv(home, system, path)
    if message:
        _notify(message)
    if argv is None:
        return 1
    os.execvp(argv[0], argv)
    return 1


# ---------------------------------------------------------------- self-check

def self_check():
    import tempfile

    os.environ["WASD_SELF_CHECK"] = "1"
    for name in ("Kirby's Adventure.nes", 'Say "hi" $HOME `x`.nes', "/games/roms/nes/plain.nes"):
        echoed = subprocess.run(["sh", "-c", "printf %s " + steam_quote(name)], capture_output=True, text=True).stdout
        if echoed != name or steam_quote(name).startswith("'"):
            raise SystemExit(f"a ROM name was not quoted for Steam: {steam_quote(name)}")
    with tempfile.TemporaryDirectory(prefix="wasd-fstab-") as raw:
        fstab = Path(raw) / "fstab"
        drive = str(Path(raw) / "games")
        fstab.write_text(f"UUID=1 / btrfs defaults 0 0\nUUID=2 {drive} btrfs defaults,nofail 0 0\n")
        if not games_drive_missing(fstab, drive):
            raise SystemExit("an unmounted games drive was not noticed")
        fstab.write_text("UUID=1 / btrfs defaults 0 0\n")
        if games_drive_missing(fstab, drive):
            raise SystemExit("a computer without a games drive skipped its ROMs")
    with tempfile.TemporaryDirectory(prefix="wasd-library-") as raw:
        base = Path(raw)
        home = base / "home"
        root = base / "games"
        home.mkdir()
        root.mkdir()
        os.environ["WASD_GAMES_ROOT"] = str(root)

        def install(name):
            launcher = launchers.CATALOG[name]
            prefix = launchers._prefix(root, launcher)
            program = launchers.program_path(home, name, root)
            program.parent.mkdir(parents=True, exist_ok=True)
            program.write_bytes(b"MZ")
            prefix.mkdir(parents=True, exist_ok=True)
            launchers._games(root, launcher).mkdir(parents=True, exist_ok=True)
            return launcher, prefix, launchers._games(root, launcher)

        # Epic Games, Linux.
        install("Epic Games")
        egl = home / ".local/share/com.epicgames.eglv2"
        (egl / "cache/prod").mkdir(parents=True)
        game_dir = base / "Fortnite"
        game_dir.mkdir()
        rows = [
            {"version": 1},
            {"installationId": "A", "complete": False, "dir": str(game_dir), "namespace": "fn", "itemId": "4fe7", "artifactId": "Fortnite", "launchExecutable": "x.exe"},
            {"installationId": "A", "complete": True, "dir": str(game_dir), "namespace": "fn", "itemId": "4fe7", "artifactId": "Fortnite", "launchExecutable": "x.exe"},
            {"installationId": "B", "complete": True, "dir": str(game_dir), "namespace": "fn", "itemId": "b619", "artifactId": "Lego", "launchExecutable": "", "parentInstallationId": "A"},
            {"installationId": "C", "complete": True, "dir": str(base / "gone"), "namespace": "x", "itemId": "y", "artifactId": "z", "launchExecutable": "g.exe"},
        ]
        (egl / "installations.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        (egl / "cache/prod/catalog-cache.json").write_text(
            json.dumps({"items": {"4fe7": {"item": {"title": "Fortnite", "keyImages": [
                {"type": "DieselGameBoxTall", "url": "https://cdn.example/tall.jpg"},
                {"type": "DieselGameBox", "url": "https://cdn.example/wide.jpg"},
            ]}}}})
        )

        # Epic Games, Windows.
        _l, epic_prefix, _g = install("Epic Games (Windows)")
        manifests = epic_prefix / "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests"
        manifests.mkdir(parents=True)
        (manifests / "a.item").write_text(json.dumps({"DisplayName": "Satisfactory", "AppName": "CrabEA", "CatalogNamespace": "crab", "CatalogItemId": "b915", "MainGameAppName": "CrabEA"}))
        (manifests / "b.item").write_text(json.dumps({"DisplayName": "DLC", "AppName": "Dlc1", "CatalogNamespace": "crab", "CatalogItemId": "c1", "MainGameAppName": "CrabEA"}))
        (manifests / "c.item").write_text(json.dumps({"DisplayName": "Half", "AppName": "Half", "CatalogNamespace": "h", "CatalogItemId": "h1", "bIsIncompleteInstall": True}))

        # GOG Galaxy.
        _l, _p, gog_games = install("GOG Galaxy")
        (gog_games / "Witcher 3").mkdir()
        (gog_games / "Witcher 3/goggame-1207664663.info").write_text(json.dumps({"gameId": "1207664663", "rootGameId": "1207664663", "name": "The Witcher 3", "playTasks": [{"isPrimary": True, "path": "bin/w3.exe"}]}))
        (gog_games / "Witcher 3/goggame-1.info").write_text(json.dumps({"gameId": "1", "rootGameId": "1207664663", "name": "DLC", "playTasks": [{"isPrimary": True}]}))

        # Battle.net.
        bnet, bnet_prefix, bnet_games = install("Battle.net")

        def message(*fields):
            out = bytearray()
            for number, body in fields:
                out += bytes([(number << 3) | 2, len(body)]) + body
            return bytes(out)

        (bnet_games / "Overwatch").mkdir()
        product = message(
            (1, message((1, b"prometheus"), (2, b"pro"), (3, message((1, b"D:/Overwatch"))))),
            (1, message((1, b"diablo3"), (2, b"d3"), (3, message((1, b"C:/Program Files (x86)/Diablo III"))))),
            (1, message((1, b"agent"), (2, b"agent"), (3, message((1, b"C:/ProgramData/Battle.net/Agent"))))),
        )
        agent = bnet_prefix / "drive_c/ProgramData/Battle.net/Agent"
        agent.mkdir(parents=True)
        (agent / "product.db").write_bytes(product)
        found = battlenet_products(product)
        if [code for _u, code, _p in found] != ["pro", "d3", "agent"]:
            raise SystemExit(f"product.db was read wrong: {found}")

        # Ubisoft Connect and Rockstar.
        _l, ubi_prefix, ubi_games = install("Ubisoft Connect")
        (ubi_games / "Far Cry 3").mkdir()
        (ubi_prefix / "system.reg").write_text(
            "WINE REGISTRY Version 2\n\n"
            "[Software\\\\Wow6432Node\\\\Ubisoft\\\\Launcher\\\\Installs\\\\46] 1700000000\n"
            '"InstallDir"="D:\\\\Far Cry 3/"\n\n'
            "[Software\\\\Wow6432Node\\\\Ubisoft\\\\Launcher\\\\Installs\\\\99] 1700000000\n"
            '"InstallDir"="D:\\\\Gone/"\n'
        )
        _l, rock_prefix, _rg = install("Rockstar Launcher")
        gta = rock_prefix / "drive_c/Program Files/Rockstar Games/Grand Theft Auto V"
        gta.mkdir(parents=True)
        (gta / "PlayGTAV.exe").write_bytes(b"MZ")
        (rock_prefix / "system.reg").write_text(
            "[Software\\\\Wow6432Node\\\\Rockstar Games\\\\Grand Theft Auto V] 1\n"
            '"InstallFolder"="C:\\\\Program Files\\\\Rockstar Games\\\\Grand Theft Auto V"\n'
            "[Software\\\\Wow6432Node\\\\Rockstar Games\\\\Launcher] 1\n"
            '"InstallFolder"="C:\\\\Program Files\\\\Rockstar Games\\\\Launcher"\n'
        )

        # ROMs.
        ensure_rom_folders(root)
        roms = root / "roms"
        for system in SYSTEMS:
            if not (roms / system).is_dir():
                raise SystemExit(f"/games/roms/{system} was not made")
        (roms / "snes/Chrono Trigger.sfc").write_bytes(b"x")
        (roms / "snes/notes.txt").write_text("x")
        (roms / "psx/FF7").mkdir()
        for disc in ("FF7 (Disc 1).cue", "FF7 (Disc 1).bin", "FF7 (Disc 2).cue"):
            (roms / "psx/FF7" / disc).write_bytes(b"x")
        (roms / "psx/FF7/FF7.m3u").write_text("FF7 (Disc 1).cue\nFF7 (Disc 2).cue\n")
        (roms / "gc/Melee.rvz").write_bytes(b"x")
        (roms / "nes/Chrono Trigger.nes").write_bytes(b"x")
        usrdir = roms / "ps3/Demon/PS3_GAME/USRDIR"
        usrdir.mkdir(parents=True)
        (usrdir / "EBOOT.BIN").write_bytes(b"x")
        sfo = bytearray(b"\0PSF" + struct.pack("<IIII", 0x101, 20 + 16, 20 + 16 + 8, 1))
        sfo += struct.pack("<HHIII", 0, 0x0204, 14, 16, 0) + b"TITLE\0\0\0" + b"Demon's Souls\0\0\0"
        (usrdir.parent / "PARAM.SFO").write_bytes(bytes(sfo))

        scan = find_games(home, root)
        names = sorted(game.name for game in scan.games)
        expected = {
            "Fortnite", "Satisfactory", "The Witcher 3", "Overwatch", "Far Cry 3",
            "Grand Theft Auto V", "Chrono Trigger (SNES)", "Chrono Trigger (NES)", "FF7",
            "Melee", "Demon's Souls", "Battle.net", "GOG Galaxy", "Epic Games",
        }
        missing = expected - set(names)
        if missing:
            raise SystemExit(f"the scan missed {sorted(missing)}: {names}")
        for bad in ("DLC", "Half", "Diablo III", "Gone", "Launcher", "notes", "FF7 (Disc 1)", "Lego"):
            if any(name == bad or name.startswith(bad + " (") for name in names):
                raise SystemExit(f"the scan added {bad}: {names}")
        by_key = {game.key: game for game in scan.games}
        epic = by_key["epic-linux:fn:4fe7:Fortnite"]
        if epic.args != ["--play", "Epic Games", "com.epicgames.launcher://apps/fn%3A4fe7%3AFortnite?action=launch&silent=true"]:
            raise SystemExit(f"the Epic launch is wrong: {epic.args}")
        if epic.art.get("portrait") != "https://cdn.example/tall.jpg":
            raise SystemExit("the Epic cover was not found")
        gog = by_key["gog:1207664663"]
        if gog.args[-1] != "/path=D:\\Witcher 3":
            raise SystemExit(f"the GOG launch is wrong: {gog.args}")
        ow = by_key["battlenet:pro"]
        if ow.args[-1] != "--exec=launch Pro":
            raise SystemExit(f"the Battle.net launch is wrong: {ow.args}")
        if by_key["ubisoft:46"].args[-1] != "uplay://launch/46/0":
            raise SystemExit("the Ubisoft launch is wrong")
        demon = [g for g in scan.games if g.name == "Demon's Souls"][0]
        if demon.args[:2] != ["--play-rom", "ps3"] or not demon.args[2].endswith("EBOOT.BIN"):
            raise SystemExit(f"the PS3 game launch is wrong: {demon.args}")
        if "rom:psx" not in scan.seen or "epic-linux" not in scan.seen:
            raise SystemExit(f"a source was not marked seen: {scan.seen}")

        # Steam: written while closed, skipped while open, no duplicates.
        user = home / ".local/share/Steam/userdata/123"
        (user / "config").mkdir(parents=True)
        hand = [[0, "shortcuts", [[0, "0", [
            [2, "appid", _signed(shortcut_appid('"/usr/bin/foo"', "Foo"))],
            [1, "AppName", "Foo"], [1, "Exe", '"/usr/bin/foo"'], [1, "LaunchOptions", ""],
        ]]]]]
        vdf = user / "config/shortcuts.vdf"
        vdf.write_bytes(vdf_dump(hand))
        if vdf_load(vdf.read_bytes()) != hand:
            raise SystemExit("the shortcut list does not read back the same")
        status, _found, _art = scan_main(home, root, quick=True, running=True)
        if status != "busy" or vdf_load(vdf.read_bytes()) != hand:
            raise SystemExit("Steam's shortcuts were edited while Steam was open")
        status, _found, _art = scan_main(home, root, quick=True, running=False)
        if status != "written":
            raise SystemExit(f"the shortcuts were not written: {status}")
        block = vdf_load(vdf.read_bytes())[0][2]
        entries = [entry for _k, _n, entry in block]
        if _get(entries[0], "AppName") != "Foo":
            raise SystemExit("a hand-made shortcut was dropped")
        if len(entries) != len(scan.games) + 1:
            raise SystemExit(f"{len(entries)} shortcuts for {len(scan.games)} games")
        ids = [_entry_appid(entry) for entry in entries]
        if len(set(ids)) != len(ids):
            raise SystemExit("two shortcuts share a Steam id")
        if (user / "config/shortcuts.vdf.wasd-backup").read_bytes() != vdf_dump(hand):
            raise SystemExit("the original shortcut list was not kept")
        before = vdf.read_bytes()
        status, _found, _art = scan_main(home, root, quick=True, running=False)
        if status != "current" or vdf.read_bytes() != before:
            raise SystemExit("a second scan changed the shortcut list")
        for entry in entries:
            if _get(entry, "AppName") == "Melee":
                if _get(entry, "Exe") != '"' + SELF_BIN + '"' or "--play-rom gc" not in _get(entry, "LaunchOptions"):
                    raise SystemExit("the GameCube shortcut is wrong")

        # A deleted ROM goes. A launcher whose folder vanished keeps its games.
        (roms / "gc/Melee.rvz").unlink()
        shutil.rmtree(manifests)
        scan_main(home, root, quick=True, running=False)
        names_now = [_get(e, "AppName") for _k, _n, e in vdf_load(vdf.read_bytes())[0][2]]
        if "Melee" in names_now:
            raise SystemExit("a deleted ROM kept its shortcut")
        if "Satisfactory" not in names_now:
            raise SystemExit("a missing launcher folder dropped its games")

        # Art goes in the grid folder once.
        fetched = []

        def fake_fetch(url):
            fetched.append(url)
            if "api.gog.com" in url:
                return json.dumps({"images": {"logo2x": "//images.gog.com/w.jpg", "background": "//images.gog.com/b.jpg"}}).encode()
            return b"\xff\xd8 picture"

        state = load_state(home)
        count = fetch_art(home, find_games(home, root).games, state, fake_fetch)
        grid = user / "config/grid"
        if count < 3 or not list(grid.glob(f"{epic.appid()}p.jpg")) or not list(grid.glob(f"{gog.appid()}.jpg")):
            raise SystemExit(f"cover art was not written: {count} {sorted(p.name for p in grid.iterdir())}")
        fetched.clear()
        state["art"] = {}
        fetch_art(home, find_games(home, root).games, state, fake_fetch)
        if any("cdn.example" in url for url in fetched):
            raise SystemExit("art already in the grid was fetched again")

        # A shortcut opens the launcher with the game's link.
        calls = []

        def runner(argv, env):
            calls.append(list(argv))
            return 0

        name, parts, extra = launchers.play_args(by_key["ubisoft:46"].args)
        launchers.launch_installed(home, name, runner, root, extra=extra, program_parts=parts)
        if calls[-1][-2:] != [str(launchers.program_path(home, "Ubisoft Connect", root)), "uplay://launch/46/0"]:
            raise SystemExit(f"the Ubisoft shortcut opened the wrong thing: {calls[-1]}")
        client = bnet_prefix / "drive_c/Program Files (x86)/Battle.net/Battle.net.exe"
        client.write_bytes(b"MZ")
        game = [g for g in find_games(home, root).games if g.key == "battlenet:pro"][0]
        name, parts, extra = launchers.play_args(game.args)
        launchers.launch_installed(home, name, runner, root, extra=extra, program_parts=parts)
        if calls[-1][-2:] != [str(client), "--exec=launch Pro"]:
            raise SystemExit(f"the Battle.net shortcut opened the wrong thing: {calls[-1]}")
        for bad in (("drive_c", "..", "..", "x"), ("etc", "passwd")):
            try:
                launchers.launch_installed(home, "Battle.net", runner, root, program_parts=bad)
            except launchers.LauncherError:
                continue
            raise SystemExit(f"a program outside the prefix was opened: {bad}")

        # ROM launch commands.
        def yes(_app):
            return True

        cores = base / "loc/files/lib/retroarch/cores"
        cores.mkdir(parents=True)
        (cores / "snes9x_libretro.so").write_bytes(b"x")
        argv, note = rom_argv(home, "snes", "/games/roms/snes/a.sfc", yes, lambda _a: base / "loc")
        if argv[-3:] != ["-L", "/app/lib/retroarch/cores/snes9x_libretro.so", "/games/roms/snes/a.sfc"] or note:
            raise SystemExit(f"the RetroArch command is wrong: {argv}")
        argv, note = rom_argv(home, "n64", "/r/a.z64", yes, lambda _a: base / "loc")
        if argv != ["flatpak", "run", RETROARCH] or "core" not in note:
            raise SystemExit("a missing core did not open RetroArch with a note")
        argv, note = rom_argv(home, "gc", "/r/a.rvz", lambda _a: False, lambda _a: None)
        if argv is not None or "Dolphin" not in note:
            raise SystemExit("a missing emulator was not named")
        argv, _note = rom_argv(home, "ps2", "/r/a.iso", yes, lambda _a: None)
        if argv[:3] != ["flatpak", "run", PCSX2] or argv[-1] != "/r/a.iso":
            raise SystemExit("the PCSX2 command is wrong")
    unit = Path("/usr/lib/systemd/user/wasd-game-library.path")
    if os.environ.get("WASD_LIBRARY_UNIT"):
        unit = Path(os.environ["WASD_LIBRARY_UNIT"])
    if unit.is_file():
        watched = [
            line.strip().rsplit("/", 1)[1]
            for line in unit.read_text(encoding="utf-8").splitlines()
            if line.startswith("PathChanged=/games/roms/")
        ]
        if watched != list(SYSTEMS):
            raise SystemExit(f"the folder watch does not match the ROM folders: {watched}")
    print("game library self-check ok")


def main(argv):
    if "--self-check" in argv:
        self_check()
        return 0
    if os.environ.get("WASD_SELF_CHECK") == "1":
        print("self-check tried to scan", file=sys.stderr)
        return 2
    home = Path(os.environ.get("WASD_LAUNCHER_HOME") or Path.home())
    if "--play-rom" in argv:
        index = argv.index("--play-rom")
        if index + 2 >= len(argv):
            print("Use --play-rom SYSTEM FILE.", file=sys.stderr)
            return 2
        return play_rom(home, argv[index + 1], argv[index + 2])
    if "--scan" in argv:
        root = launchers.games_root(home)
        status, found, art = scan_main(home, root, quick="--quick" in argv)
        print(f"{len(found.games)} games, Steam {status}, {art} pictures")
        return 0
    if "--list" in argv:
        root = launchers.games_root(home)
        for game in find_games(home, root).games:
            print(f"{game.label}\t{game.name}\t{game.launch_options()}")
        return 0
    print("Use --scan, --list, or --play-rom SYSTEM FILE.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
