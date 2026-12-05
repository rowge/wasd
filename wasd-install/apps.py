#!/usr/bin/env python3
"""Install the Flatpaks chosen during setup, on the installed system.

Completing the install runs this through pkexec. The live USB refuses it.
A passphrase never belongs in this file's arguments or in the choice file.
The self-check does not call Flatpak or NetworkManager.
"""

import errno
import json
import os
import pty
import pwd
import re
import select
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/libexec")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from disks import is_live  # noqa: E402
from network import (  # noqa: E402
    KEY_DIR,
    Refuse,
    apply_ethernet,
    connect_saved,
    parse_devices,
    parse_wifi_list,
    validate_tcp,
    validate_wifi,
)

BAKED = frozenset({"com.brave.Browser"})
OBS_ID = "com.obsproject.Studio"
SUNSHINE_ID = "dev.lizardbyte.app.Sunshine"
SUNSHINE_UNIT = "app-dev.lizardbyte.app.Sunshine.service"
OPENDECK_ID = "me.amankhanna.opendeck"
HARDCORE_IDS = frozenset({SUNSHINE_ID, OPENDECK_ID})
ACCOUNT_NAME = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
OBS_PLUGINS = (
    "com.obsproject.Studio.Plugin.OBSVkCapture",
    "com.obsproject.Studio.Plugin.Gstreamer",
    "com.obsproject.Studio.Plugin.GStreamerVaapi",
)
FLATPAK_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z][A-Za-z0-9_-]*)+$")
MARKER = Path("/etc/wasd/apps-set")
ANSI = re.compile(r"\x1b(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
LOG_LINES = 200
NAMES = {
    "com.brave.Browser": "Brave",
    "com.discordapp.Discord": "Discord",
    "im.riot.Riot": "Element",
    "com.heroicgameslauncher.hgl": "Heroic",
    "com.usebottles.bottles": "Bottles",
    "com.obsproject.Studio": "OBS Studio",
    "io.github.benjamimgois.goverlay": "GOverlay",
    "com.github.wwmm.easyeffects": "Easy Effects",
    "org.freedesktop.Piper": "Piper",
    "org.openrgb.OpenRGB": "OpenRGB",
    "io.github.ilya_zlobintsev.LACT": "LACT",
    "org.kde.gwenview": "Gwenview",
    "org.kde.okular": "Okular",
    "org.kde.kcalc": "Calculator",
    "org.kde.haruna": "Haruna",
    "io.github.DenysMb.Kontainer": "Kontainer",
    "com.github.tchx84.Flatseal": "Flatseal",
    "com.github.Matoking.protontricks": "Protontricks",
    "io.github.flattool.Warehouse": "Warehouse",
    "com.vysp3r.ProtonPlus": "ProtonPlus",
    "org.gnome.Firmware": "Firmware",
    "org.videolan.VLC": "VLC",
    "org.gimp.GIMP": "GIMP",
    "com.bitwarden.desktop": "Bitwarden",
    "dev.lizardbyte.app.Sunshine": "Sunshine",
    "me.amankhanna.opendeck": "OpenDeck",
    "io.itch.itch": "itch.io",
    "com.play0ad.zeroad": "0 A.D.",
    "org.openttd.OpenTTD": "OpenTTD",
    "net.supertuxkart.SuperTuxKart": "SuperTuxKart",
    "org.luanti.luanti": "Luanti",
    "org.wesnoth.Wesnoth": "Battle for Wesnoth",
    "org.freeciv.sdl2": "Freeciv",
    "org.libretro.RetroArch": "RetroArch",
    "org.DolphinEmu.dolphin-emu": "Dolphin",
    "net.pcsx2.PCSX2": "PCSX2",
    "net.rpcs3.RPCS3": "RPCS3",
    "com.obsproject.Studio.Plugin.OBSVkCapture": "OBS VkCapture",
    "com.obsproject.Studio.Plugin.Gstreamer": "OBS GStreamer",
    "com.obsproject.Studio.Plugin.GStreamerVaapi": "OBS VA-API",
}


class InstallError(Exception):
    pass


def valid_id(app_id):
    return isinstance(app_id, str) and len(app_id) <= 200 and FLATPAK_ID.fullmatch(app_id) is not None


def app_label(app_id, apps=None):
    if app_id in NAMES:
        return NAMES[app_id]
    if apps:
        for item in apps:
            if item.get("id") == app_id and item.get("name"):
                return item["name"]
    if valid_id(app_id):
        return app_id
    return "That app"


def read_app_entries(data):
    if "apps" not in data:
        return []
    apps = data["apps"]
    if not isinstance(apps, list):
        return None
    cleaned = []
    for item in apps:
        if not isinstance(item, dict) or set(item.keys()) != {"name", "id"}:
            return None
        name = item["name"]
        app_id = item["id"]
        if not isinstance(name, str) or not isinstance(app_id, str):
            return None
        if any(char in name or char in app_id for char in ("\n", "\r", "\x00")):
            return None
        if len(name) > 80 or len(app_id) > 200:
            return None
        cleaned.append({"name": name, "id": app_id})
    return cleaned


def channel_name():
    """hardcore or normal. The image file wins unless a check sets the name."""
    forced = os.environ.get("WASD_CHANNEL", "").strip()
    if forced in {"hardcore", "normal"}:
        return forced
    path = Path(os.environ.get("WASD_CHANNEL_FILE", "/usr/share/wasd/channel"))
    try:
        if path.is_symlink() or not path.is_file():
            return "normal"
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return "normal"
    if text in {"hardcore", "normal"}:
        return text
    return "normal"


def download_plan(apps):
    """Return the ids to download, and how many entries were refused.

    Brave stays in the image, so a checked Brave is not downloaded and is
    not uninstalled. OBS Studio brings its three plugins with it. Sunshine
    and OpenDeck are offered on hardcore only. A saved choice from that
    image is skipped on any other channel.
    """
    if not isinstance(apps, list):
        return None
    queue = []
    seen = set()
    refused = 0
    for item in apps:
        if not isinstance(item, dict):
            refused += 1
            continue
        app_id = item.get("id")
        if not valid_id(app_id):
            refused += 1
            continue
        if app_id in HARDCORE_IDS and channel_name() != "hardcore":
            continue
        if app_id in BAKED or app_id in seen:
            continue
        seen.add(app_id)
        queue.append(app_id)
        if app_id == OBS_ID:
            for plugin in OBS_PLUGINS:
                if plugin not in seen:
                    seen.add(plugin)
                    queue.append(plugin)
    return queue, refused


def needs_download(apps):
    plan = download_plan(apps)
    if plan is None:
        return False
    queue, refused = plan
    return bool(queue or refused)


def connectivity_online(text):
    return (text or "").strip().lower() in {"full", "limited"}


def list_snapshot(wifi_text, device_text):
    return {
        "networks": parse_wifi_list(wifi_text),
        "devices": parse_devices(device_text),
    }


def parse_pick(data):
    if not isinstance(data, dict):
        raise ValueError("That network cannot be used.")
    if "passphrase" in data:
        raise ValueError("That passphrase cannot be used.")
    allowed = {"ssid", "security", "hidden", "tcp"}
    if any(key not in allowed for key in data):
        raise ValueError("That network cannot be used.")
    ssid = data.get("ssid") or ""
    security = data.get("security") or ""
    hidden = data.get("hidden", False)
    if not isinstance(ssid, str) or not isinstance(security, str) or not isinstance(hidden, bool):
        raise ValueError("That network cannot be used.")
    if "\n" in security or "\r" in security or "\x00" in security or len(security) > 80:
        raise ValueError("That network cannot be used.")
    tcp = data.get("tcp", None)
    if tcp is not None:
        if not isinstance(tcp, dict) or "passphrase" in json.dumps(tcp):
            raise ValueError("That network cannot be used.")
        problem = validate_tcp(tcp)
        if problem:
            raise ValueError(problem)
    if ssid:
        problem = validate_wifi(ssid, "")
        if problem:
            raise ValueError(problem)
    elif tcp is None or tcp.get("kind") != "ethernet":
        raise ValueError("Choose a Wi-Fi network or set an address.")
    wifi_tcp = tcp if tcp and tcp.get("kind") == "wifi" else None
    ether_tcp = tcp if tcp and tcp.get("kind") == "ethernet" else None
    if ssid and tcp and tcp.get("kind") == "wifi" and wifi_tcp is None:
        raise ValueError("Choose an adapter.")
    return {
        "ssid": ssid.strip(),
        "security": security,
        "hidden": hidden,
        "tcp": wifi_tcp or ether_tcp,
    }


def session_problem():
    uid = os.environ.get("PKEXEC_UID", "")
    if not uid.isdigit():
        return "This is only used by Completing the install."
    if is_live():
        return "This computer was not changed."
    return ""


def install_ids(ids, runner):
    """One Flatpak transaction. A separate install per app repeats the download setup."""
    if not isinstance(ids, list) or not ids or len(ids) > 40:
        raise InstallError("That app was refused.")
    for app_id in ids:
        if not valid_id(app_id) or app_id in BAKED:
            raise InstallError("That app was refused.")
    if channel_name() != "hardcore" and any(app_id in HARDCORE_IDS for app_id in ids):
        raise InstallError("That app was refused.")
    result = runner(["install", "-y", "--noninteractive", "--system", "flathub", *ids])
    if getattr(result, "returncode", 1) != 0:
        raise InstallError(app_label(ids[0]))


def install_one(app_id, runner):
    install_ids([app_id], runner)


def _limited_text(path, label):
    if path.is_symlink() or not path.is_file():
        raise InstallError(label)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise InstallError(label) from exc
    if not data or len(data) > 65536 or b"\0" in data:
        raise InstallError(label)
    return data


def _sunshine_text(path):
    return _limited_text(path, "Sunshine")


_SAFE = None
_RULE_TOKENS = {
    'KERNEL=="uinput"',
    'KERNEL=="uhid"',
    'SUBSYSTEM=="misc"',
    'OPTIONS+="static_node=uinput"',
    'GROUP="input"',
    'MODE="0660"',
    'TAG+="uaccess"',
}


def _safe():
    global _SAFE
    if _SAFE is not None:
        return _SAFE
    import importlib.machinery
    import importlib.util

    path = Path("/usr/libexec/wasd-safe-write")
    if not path.is_file():
        path = Path(__file__).resolve().parents[1] / "system_files/usr/libexec/wasd-safe-write"
    loader = importlib.machinery.SourceFileLoader("wasd_safe_write", str(path))
    spec = importlib.util.spec_from_loader("wasd_safe_write", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    _SAFE = module
    return module


def sunshine_rules_ok(data):
    """udev rules may grant uinput and uhid access, and nothing else."""
    if not isinstance(data, (bytes, bytearray)) or not data or len(data) > 4096 or b"\0" in data:
        return False
    saw = False
    for raw in data.splitlines():
        line = raw.strip()
        if not line or line.startswith(b"#"):
            continue
        try:
            text = line.decode("ascii")
        except UnicodeError:
            return False
        parts = [part.strip() for part in text.split(",")]
        if not parts or parts[0] not in {'KERNEL=="uinput"', 'KERNEL=="uhid"'}:
            return False
        if "TAG+=\"uaccess\"" not in parts or any(part not in _RULE_TOKENS for part in parts):
            return False
        saw = True
    return saw


def sunshine_modules_ok(data):
    if not isinstance(data, (bytes, bytearray)) or b"\0" in data or len(data) > 256:
        return False
    names = []
    for raw in data.splitlines():
        line = raw.strip()
        if not line or line.startswith(b"#"):
            continue
        names.append(line)
    return bool(names) and set(names) <= {b"uhid", b"uinput"}


def _write_exact(dest, data, mode, uid=None, gid=None, root=None):
    try:
        _safe().write_bytes(dest, data, mode, uid, gid, home=root)
    except Exception as exc:
        raise InstallError("Sunshine") from exc


def _user_dir(path, home, uid, gid):
    path = Path(path)
    home = Path(home)
    if path != home and home not in path.parents:
        raise InstallError("Sunshine")
    if path == home:
        return
    try:
        _safe().mkdir_path(path, 0o755, uid, gid, home=home)
    except Exception as exc:
        raise InstallError("Sunshine") from exc


def _wanted_by(data):
    found = []
    for raw in data.splitlines():
        if not raw.startswith(b"WantedBy="):
            continue
        value = raw.split(b"=", 1)[1].strip()
        if not re.fullmatch(rb"[A-Za-z0-9@:.\\-]+", value):
            raise InstallError("Sunshine")
        found.append(value.decode("ascii"))
    if not found:
        raise InstallError("Sunshine")
    return found


def sunshine_share_dir():
    override = os.environ.get("WASD_SUNSHINE_SHARE", "")
    if override:
        return Path(override)
    return Path("/var/lib/flatpak/app") / SUNSHINE_ID / "current/active/files/share/sunshine"


def sunshine_host_setup(share, home, user, uid, gid, runner, etc_root, runtime):
    """Copy Sunshine's input rules and start it for the person who checked it.

    The files come from the installed Flatpak. This does not run
    additional-install.sh, which would write the service into root's home.
    """
    if not isinstance(user, str) or ACCOUNT_NAME.fullmatch(user) is None or user == "root":
        raise InstallError("Sunshine")
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise InstallError("Sunshine")
    if isinstance(gid, bool) or not isinstance(gid, int) or gid < 0:
        raise InstallError("Sunshine")
    share = Path(share)
    home = Path(home)
    etc_root = Path(etc_root)
    runtime = Path(runtime)
    if share.is_symlink() or home.is_symlink() or etc_root.is_symlink() or runtime.is_symlink():
        raise InstallError("Sunshine")
    if not home.is_absolute() or not home.is_dir():
        raise InstallError("Sunshine")
    modules = _sunshine_text(share / "modules-load.d/60-sunshine.conf")
    rules = _sunshine_text(share / "udev/rules.d/60-sunshine.rules")
    if not sunshine_modules_ok(modules) or not sunshine_rules_ok(rules):
        raise InstallError("Sunshine")
    unit = _sunshine_text(share / "systemd/user" / SUNSHINE_UNIT)
    targets = _wanted_by(unit)
    for directory in (etc_root / "modules-load.d", etc_root / "udev/rules.d"):
        _user_dir(directory, etc_root, None, None)
    _write_exact(etc_root / "modules-load.d/60-sunshine.conf", modules, 0o644, root=etc_root)
    _write_exact(etc_root / "udev/rules.d/60-sunshine.rules", rules, 0o644, root=etc_root)
    unit_dir = home / ".config/systemd/user"
    _user_dir(unit_dir, home, uid, gid)
    _write_exact(unit_dir / SUNSHINE_UNIT, unit, 0o644, uid, gid, root=home)
    for target in targets:
        wants = unit_dir / f"{target}.wants"
        _user_dir(wants, home, uid, gid)
        link = wants / SUNSHINE_UNIT
        expected = f"../{SUNSHINE_UNIT}"
        parent, name = _safe().open_parent(link, home=home)
        try:
            try:
                current = os.readlink(name, dir_fd=parent)
            except FileNotFoundError:
                current = None
            except OSError as exc:
                raise InstallError("Sunshine") from exc
            if current not in {None, expected}:
                os.unlink(name, dir_fd=parent)
                current = None
            if current is None:
                try:
                    info = os.lstat(name, dir_fd=parent)
                except FileNotFoundError:
                    info = None
                if info is not None:
                    raise InstallError("Sunshine")
                os.symlink(expected, name, dir_fd=parent)
            os.chown(name, uid, gid, dir_fd=parent, follow_symlinks=False)
        finally:
            os.close(parent)
    commands = [
        ["modprobe", "uhid"],
        ["udevadm", "control", "--reload-rules"],
        ["udevadm", "trigger", "--property-match=DEVNAME=/dev/uinput"],
        ["udevadm", "trigger", "--property-match=DEVNAME=/dev/uhid"],
        ["udevadm", "trigger", "--subsystem-match=hidraw"],
        ["udevadm", "trigger", "--subsystem-match=input"],
    ]
    bus = runtime / "bus"
    if bus.exists() and not bus.is_symlink():
        commands.append([
            "runuser", "-u", user, "--", "env",
            f"XDG_RUNTIME_DIR={runtime}",
            f"DBUS_SESSION_BUS_ADDRESS=unix:path={bus}",
            "systemctl", "--user", "enable", "--now", SUNSHINE_UNIT,
        ])
    for command in commands:
        result = runner(command)
        if getattr(result, "returncode", 1) != 0:
            raise InstallError("Sunshine")


def sunshine_prepare(uid, runner, share=None, etc_root=None, runtime=None):
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise InstallError("Sunshine")
    try:
        record = pwd.getpwuid(uid)
    except KeyError as exc:
        raise InstallError("Sunshine") from exc
    if runtime is None:
        runtime = Path(f"/run/user/{uid}")
    sunshine_host_setup(
        sunshine_share_dir() if share is None else share,
        record.pw_dir,
        record.pw_name,
        record.pw_uid,
        record.pw_gid,
        runner,
        Path("/etc") if etc_root is None else etc_root,
        runtime,
    )


def opendeck_rules_path():
    override = os.environ.get("WASD_OPENDECK_RULES", "")
    if override:
        return Path(override)
    installed = Path("/usr/share/wasd/40-streamdeck.rules")
    if installed.is_file() and not installed.is_symlink():
        return installed
    return Path(__file__).resolve().parent / "40-streamdeck.rules"


def opendeck_host_setup(rules_path, runner, etc_root):
    """Install the Stream Deck permissions after OpenDeck is downloaded.

    The Flatpak does not include them. This does not run OpenDeck's
    install script.
    """
    rules_path = Path(rules_path)
    etc_root = Path(etc_root)
    if rules_path.is_symlink() or etc_root.is_symlink():
        raise InstallError("OpenDeck")
    rules = _limited_text(rules_path, "OpenDeck")
    if b'idProduct}=="0060"' not in rules or b'idProduct}=="0080"' not in rules:
        raise InstallError("OpenDeck")
    directory = etc_root / "udev/rules.d"
    _user_dir(directory, etc_root, None, None)
    _write_exact(directory / "40-streamdeck.rules", rules, 0o644, root=etc_root)
    commands = [
        ["udevadm", "control", "--reload-rules"],
        ["udevadm", "trigger", "--subsystem-match=usb"],
        ["udevadm", "trigger", "--subsystem-match=hidraw"],
    ]
    for command in commands:
        result = runner(command)
        if getattr(result, "returncode", 1) != 0:
            raise InstallError("OpenDeck")


def opendeck_prepare(runner, rules_path=None, etc_root=None):
    opendeck_host_setup(
        opendeck_rules_path() if rules_path is None else rules_path,
        runner,
        Path("/etc") if etc_root is None else etc_root,
    )


def _host(args):
    if os.environ.get("WASD_SELF_CHECK") == "1":
        raise SystemExit("self-check tried to run a host command")
    if not args or any(not isinstance(item, str) or not item for item in args):
        raise InstallError("Sunshine")
    return subprocess.run(args, capture_output=True, text=True)


def connect_picked(pick, passphrase, runner, key_dir):
    ssid = pick.get("ssid") or ""
    tcp = pick.get("tcp")
    if ssid:
        wifi_tcp = tcp if tcp and tcp.get("kind") == "wifi" else None
        connect_saved(
            ssid,
            passphrase,
            pick.get("security") or "",
            bool(pick.get("hidden")),
            runner,
            key_dir,
            wifi_tcp,
        )
    passphrase = ""
    if tcp and tcp.get("kind") == "ethernet":
        return apply_ethernet(tcp, runner, key_dir)
    return ""


def app_log_path():
    return Path(os.environ.get("WASD_APP_LOG", "/tmp/wasd-app-install.log"))


def read_app_log():
    """Last lines of the install output. A symlink is refused."""
    path = app_log_path()
    if path.is_symlink() or not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-80:])


class TerminalLog:
    """Keep the text a terminal would show. A redraw replaces the open line."""

    def __init__(self, path):
        self.path = Path(path)
        self.lines = []
        self.current = ""
        self._read()

    def _read(self):
        path = self.path
        if path.is_symlink() or not path.is_file():
            return
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        self.lines = text.splitlines()[-LOG_LINES:]

    def feed(self, data):
        text = ANSI.sub("", str(data).replace("\x00", "")).replace("\r\n", "\n")
        pieces = text.split("\n")
        for index, piece in enumerate(pieces):
            if "\r" in piece:
                self.current = piece.split("\r")[-1]
            else:
                self.current += piece
            if index < len(pieces) - 1:
                self.lines.append(self.current)
                self.current = ""
        if len(self.lines) > LOG_LINES:
            self.lines = self.lines[-LOG_LINES:]
        self._flush()

    def _flush(self):
        shown = list(self.lines)
        if self.current:
            shown.append(self.current)
        body = "\n".join(shown[-LOG_LINES:])
        if body:
            body += "\n"
        path = self.path
        parent = path.parent
        if path.is_symlink() or parent.is_symlink() or not parent.is_dir():
            return
        temporary = parent / (path.name + ".part")
        if temporary.is_symlink():
            return
        temporary.write_text(body, encoding="utf-8")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)


def _read_ready(fd, log):
    try:
        chunk = os.read(fd, 4096)
    except OSError as exc:
        if exc.errno == errno.EIO:
            return False
        raise
    if not chunk:
        return False
    log.feed(chunk.decode("utf-8", "replace"))
    return True


def _flatpak(args):
    if os.environ.get("WASD_SELF_CHECK") == "1":
        raise SystemExit("self-check tried to run flatpak")
    if not shutil.which("flatpak"):
        raise InstallError("Flatpak is not available.")
    log = TerminalLog(app_log_path())
    names = [item for item in args if FLATPAK_ID.fullmatch(item or "")]
    if names:
        log.feed("\n" + "\n".join(names) + "\n")
    # A pipe hides the download bar and holds the text until the app finishes.
    try:
        master, slave = pty.openpty()
    except OSError:
        master, slave = None, None
    if slave is not None:
        try:
            import fcntl
            import struct
            import termios

            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 120, 0, 0))
        except (OSError, ImportError):
            pass
    try:
        proc = subprocess.Popen(
            ["flatpak", *args],
            stdin=subprocess.DEVNULL,
            stdout=slave if slave is not None else subprocess.PIPE,
            stderr=subprocess.STDOUT,
            close_fds=True,
        )
    except OSError as exc:
        if slave is not None:
            os.close(slave)
        if master is not None:
            os.close(master)
        raise InstallError("Flatpak is not available.") from exc
    if slave is not None:
        os.close(slave)
    try:
        if master is not None:
            while True:
                try:
                    ready, _, _ = select.select([master], [], [], 0.2)
                except (OSError, ValueError):
                    break
                if ready:
                    if not _read_ready(master, log):
                        break
                    continue
                if proc.poll() is None:
                    continue
                while True:
                    try:
                        leftover, _, _ = select.select([master], [], [], 0)
                    except (OSError, ValueError):
                        leftover = []
                    if not leftover or not _read_ready(master, log):
                        break
                break
        else:
            assert proc.stdout is not None
            while True:
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                log.feed(chunk.decode("utf-8", "replace"))
        code = proc.wait()
    finally:
        if master is not None:
            os.close(master)
    if code == 0:
        log.feed("installed\n")
    return subprocess.CompletedProcess(["flatpak", *args], code)


def _nmcli(args):
    if "--rescan" in args:
        index = args.index("--rescan")
        value = args[index + 1] if index + 1 < len(args) else ""
        if value != "no":
            raise SystemExit("refusing a network rescan")
    if os.environ.get("WASD_SELF_CHECK") == "1":
        raise SystemExit("self-check tried to run nmcli")
    if not shutil.which("nmcli"):
        raise Refuse("NetworkManager is not available.")
    return subprocess.run(["nmcli", *args], capture_output=True, text=True)


def _require():
    problem = session_problem()
    if problem:
        print(problem, file=sys.stderr)
        return False
    return True


def online_main():
    if not _require():
        return 1
    try:
        result = _nmcli(["-t", "-f", "CONNECTIVITY", "general"])
    except Refuse:
        print("offline")
        return 0
    text = result.stdout if result.returncode == 0 else ""
    print("online" if connectivity_online(text) else "offline")
    return 0


def list_main():
    if not _require():
        return 1
    try:
        wifi = _nmcli(["-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no"])
        devices = _nmcli(["-t", "-f", "DEVICE,TYPE", "device", "status"])
    except Refuse as exc:
        print(exc, file=sys.stderr)
        return 1
    wifi_text = wifi.stdout if wifi.returncode == 0 else ""
    device_text = devices.stdout if devices.returncode == 0 else ""
    print(json.dumps(list_snapshot(wifi_text, device_text)))
    return 0


def apps_marker():
    override = os.environ.get("WASD_APPS_MARK", "")
    return Path(override) if override else MARKER


def _marker_set(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def install_main():
    if not _require():
        return 1
    if _marker_set(apps_marker()):
        print("Those apps were already chosen.", file=sys.stderr)
        return 1
    blob = sys.stdin.buffer.read(8193)
    if len(blob) > 8192:
        print("That app was refused.", file=sys.stderr)
        return 1
    try:
        text = blob.decode("utf-8")
    except UnicodeError:
        print("That app was refused.", file=sys.stderr)
        return 1
    blob = b""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or len(lines) > 40:
        print("That app was refused.", file=sys.stderr)
        return 1
    try:
        install_ids(lines, _flatpak)
    except InstallError as exc:
        print(exc, file=sys.stderr)
        return 1
    if SUNSHINE_ID in lines:
        try:
            sunshine_prepare(int(os.environ["PKEXEC_UID"]), _host)
        except (InstallError, KeyError, ValueError):
            print("Sunshine", file=sys.stderr)
            return 1
    if OPENDECK_ID in lines:
        try:
            opendeck_prepare(_host)
        except InstallError:
            print("OpenDeck", file=sys.stderr)
            return 1
    print("ok")
    return 0


def _write_marker(text):
    path = apps_marker()
    if _marker_set(path):
        raise InstallError("Those apps were already chosen.")
    try:
        root = None if str(path).startswith(("/etc/", "/var/lib/", "/usr/", "/run/")) else path.parent
        _safe().write_exclusive(path, text.encode(), home=root)
    except Exception as exc:
        raise InstallError("Those apps were already chosen.") from exc


def skip_main():
    if not _require():
        return 1
    if _marker_set(apps_marker()):
        print("Those apps were already chosen.", file=sys.stderr)
        return 1
    try:
        _write_marker("skipped\n")
    except InstallError:
        print("Those apps were already chosen.", file=sys.stderr)
        return 1
    return 0


def mark_main():
    if not _require():
        return 1
    if _marker_set(apps_marker()):
        print("Those apps were already chosen.", file=sys.stderr)
        return 1
    try:
        _write_marker("installed\n")
    except InstallError:
        print("Those apps were already chosen.", file=sys.stderr)
        return 1
    return 0


def _read_pick_file():
    uid = os.environ.get("PKEXEC_UID", "")
    path = Path(f"/run/user/{uid}/wasd-apps-pick.json")
    if path.is_symlink() or not path.is_file():
        raise ValueError("That network cannot be used.")
    stat = path.stat()
    if stat.st_uid != int(uid) or (stat.st_mode & 0o777) != 0o600:
        raise ValueError("That network cannot be used.")
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        raise ValueError("That network cannot be used.") from None
    pick = parse_pick(data)
    try:
        path.unlink()
    except OSError:
        pass
    return pick


def _read_passphrase():
    blob = sys.stdin.buffer.read(64)
    if len(blob) > 63:
        print("That passphrase cannot be used.", file=sys.stderr)
        return None
    try:
        passphrase = blob.decode("utf-8")
    except UnicodeError:
        print("That passphrase cannot be used.", file=sys.stderr)
        return None
    return passphrase


def connect_main():
    if not _require():
        return 1
    try:
        pick = _read_pick_file()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    if not pick.get("ssid"):
        print("Choose a Wi-Fi network.", file=sys.stderr)
        return 1
    passphrase = _read_passphrase()
    if passphrase is None:
        return 1
    key_dir = Path(os.environ.get("WASD_WIFI_KEYDIR", str(KEY_DIR)))
    try:
        note = connect_picked(pick, passphrase, _nmcli, key_dir)
    except Refuse as exc:
        passphrase = ""
        print(exc, file=sys.stderr)
        return 1
    passphrase = ""
    if note:
        print(note)
    return 0


def address_main():
    if not _require():
        return 1
    try:
        pick = _read_pick_file()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    tcp = pick.get("tcp")
    if not tcp or tcp.get("kind") != "ethernet":
        print("No address was saved.", file=sys.stderr)
        return 1
    key_dir = Path(os.environ.get("WASD_WIFI_KEYDIR", str(KEY_DIR)))
    try:
        note = apply_ethernet(tcp, _nmcli, key_dir)
    except Refuse as exc:
        print(exc, file=sys.stderr)
        return 1
    if note:
        print(note)
    return 0


def self_check():
    os.environ["WASD_SELF_CHECK"] = "1"
    os.environ.pop("PKEXEC_UID", None)
    if session_problem() != "This is only used by Completing the install.":
        raise SystemExit("a helper without pkexec was allowed")
    if not valid_id("com.discordapp.Discord"):
        raise SystemExit("a flatpak id was refused")
    real_games = [
        ("itch.io", "io.itch.itch"),
        ("0 A.D.", "com.play0ad.zeroad"),
        ("OpenTTD", "org.openttd.OpenTTD"),
        ("SuperTuxKart", "net.supertuxkart.SuperTuxKart"),
        ("Luanti", "org.luanti.luanti"),
        ("Battle for Wesnoth", "org.wesnoth.Wesnoth"),
        ("Freeciv", "org.freeciv.sdl2"),
    ]
    emulators = [
        ("RetroArch", "org.libretro.RetroArch"),
        ("Dolphin", "org.DolphinEmu.dolphin-emu"),
        ("PCSX2", "net.pcsx2.PCSX2"),
        ("RPCS3", "net.rpcs3.RPCS3"),
    ]
    for label, app_id in real_games + emulators:
        if not valid_id(app_id) or app_label(app_id) != label:
            raise SystemExit(f"{label} is not a suggested app")
    main = Path(__file__).resolve().with_name("Main.qml").read_text(encoding="utf-8")

    def qml_list(name):
        match = re.search(rf"readonly property var {name}: \[(.*?)\]", main, re.S)
        if not match:
            raise SystemExit(f"Main.qml has no {name}")
        return re.findall(r'"([^"]+)"', match.group(1))

    if list(zip(qml_list("gameNames"), qml_list("gameIds"))) != real_games:
        raise SystemExit("the Games section does not list the games")
    if list(zip(qml_list("emulatorNames"), qml_list("emulatorIds"))) != emulators:
        raise SystemExit("the Emulators section does not list the emulators")
    general_ids = set(qml_list("appIds"))
    for label, app_id in real_games + emulators:
        if app_id in general_ids or label in qml_list("appNames"):
            raise SystemExit(f"{label} is still in General")
    if SUNSHINE_ID in general_ids or "Sunshine" in qml_list("appNames"):
        raise SystemExit("Sunshine is in the shared app list")
    if OPENDECK_ID in general_ids or "OpenDeck" in qml_list("appNames"):
        raise SystemExit("OpenDeck is in the shared app list")
    if 'readonly property string sunshineId: "dev.lizardbyte.app.Sunshine"' not in main:
        raise SystemExit("Sunshine is missing from the hardcore list")
    if 'readonly property string opendeckId: "me.amankhanna.opendeck"' not in main:
        raise SystemExit("OpenDeck is missing from the hardcore list")
    if "hardcoreAppNames.indexOf(offeredAppNames[i]) < 0" not in main:
        raise SystemExit("a hardcore app starts checked")
    if "hardcoreAppIds.indexOf(hit.id)" not in main:
        raise SystemExit("search can add a hardcore app on the normal image")
    if "offeredAppNames" not in main or "offeredAppIds" not in main:
        raise SystemExit("the app list ignores the channel")
    if 'const order = ["general", "games", "emulators", "launchers", "agents"]' not in main:
        raise SystemExit("Next does not walk Games and Emulators")
    if "games[gameNames[g]] = true" not in main or "emulators[emulatorNames[emu]] = false" not in main:
        raise SystemExit("games and emulators do not start as offered")
    if "gameOn[gameNames[g]]" not in main or "emulatorOn[emulatorNames[e]]" not in main:
        raise SystemExit("checked games and emulators are not installed")
    if "gameIds.indexOf(hit.id)" not in main or "emulatorIds.indexOf(hit.id)" not in main:
        raise SystemExit("search offers a game twice")
    for bad in ("../evil", "com.brave.Browser/stable", "-hidden", "not an id", "", "app/com.discordapp.Discord"):
        if valid_id(bad):
            raise SystemExit(f"a bad id was accepted: {bad}")
    apps = [
        {"name": "Brave", "id": "com.brave.Browser"},
        {"name": "Discord", "id": "com.discordapp.Discord"},
        {"name": "Nope", "id": "../evil"},
        {"name": "OBS Studio", "id": "com.obsproject.Studio"},
        {"name": "Discord", "id": "com.discordapp.Discord"},
    ]
    plan = download_plan(apps)
    if plan is None:
        raise SystemExit("a usable app list was refused")
    queue, refused = plan
    if refused != 1:
        raise SystemExit(f"refused count was {refused}")
    if "com.brave.Browser" in queue:
        raise SystemExit("Brave was queued for download")
    if queue.count("com.discordapp.Discord") != 1:
        raise SystemExit(f"Discord was queued wrong: {queue}")
    obs_at = queue.index(OBS_ID)
    if list(queue[obs_at + 1:obs_at + 4]) != list(OBS_PLUGINS):
        raise SystemExit(f"OBS plugins were not queued: {queue}")
    if download_plan([{"name": "Brave", "id": "com.brave.Browser"}]) != ([], 0):
        raise SystemExit("Brave alone still wants a download")
    if download_plan([{"name": "Proton Pass", "id": "me.proton.Pass"}]) != (["me.proton.Pass"], 0):
        raise SystemExit("a searched Flathub app was not queued")
    if download_plan("nope") is not None:
        raise SystemExit("a broken app list was planned")
    if not connectivity_online("full") or not connectivity_online("limited\n"):
        raise SystemExit("an online link was treated as offline")
    for offline in ("none", "portal", "unknown", "", "fullish"):
        if connectivity_online(offline):
            raise SystemExit(f"{offline} was treated as online")
    snapshot = list_snapshot("*:Home:80:WPA2\n", "wlp3s0:wifi:disconnected:\n")
    if snapshot["networks"][0]["ssid"] != "Home" or snapshot["devices"][0]["device"] != "wlp3s0":
        raise SystemExit(f"network list parsed wrong: {snapshot}")
    try:
        parse_pick({"ssid": "Home", "passphrase": "not-stored-secret"})
    except ValueError as exc:
        if str(exc) != "That passphrase cannot be used.":
            raise SystemExit(f"a passphrase in the pick was {exc}") from exc
    else:
        raise SystemExit("a passphrase in the pick was accepted")
    try:
        parse_pick({"ssid": ""})
    except ValueError as exc:
        if str(exc) != "Choose a Wi-Fi network or set an address.":
            raise SystemExit(f"an empty network was {exc}") from exc
    else:
        raise SystemExit("an empty network was accepted")
    manual = {
        "mode": "manual",
        "interface": "wlp3s0",
        "kind": "wifi",
        "address": "192.168.1.20",
        "netmask": "255.255.255.0",
        "gateway": "192.168.1.1",
        "dns": "1.1.1.1",
    }
    picked = parse_pick({"ssid": "Home", "security": "WPA2", "hidden": False, "tcp": manual})
    if picked.get("passphrase") or picked["tcp"]["kind"] != "wifi":
        raise SystemExit(f"the pick was stored wrong: {picked}")
    seen = []

    class Result:
        def __init__(self, code=0, stdout="", stderr=""):
            self.returncode = code
            self.stdout = stdout
            self.stderr = stderr

    def runner(args):
        seen.append(list(args))
        if args[:2] == ["connection", "load"]:
            text = Path(args[2]).read_text()
            if "psk=" not in text or "192.168.1.20/24" not in text:
                raise SystemExit("the wifi key file missed the address or the passphrase")
            if "not-stored-secret" not in text:
                raise SystemExit("the key file missed the passphrase")
        return Result()

    secret = "not-stored-secret"
    key_dir = Path("/tmp/wasd-apps-self")
    if key_dir.exists():
        shutil.rmtree(key_dir)
    connect_picked(picked, secret, runner, key_dir)
    secret = ""
    if any("not-stored-secret" in " ".join(args) for args in seen):
        raise SystemExit("the passphrase was placed on a command")
    if any(arg == "--rescan" for args in seen for arg in args):
        raise SystemExit("connecting rescanned")
    kept = key_dir / "wasd.nmconnection"
    if not kept.is_file() or (kept.stat().st_mode & 0o777) != 0o600:
        raise SystemExit("the connection file was removed")
    if b"not-stored-secret" not in kept.read_bytes():
        raise SystemExit("the connection file lost the passphrase")
    if ("/run/" + "wasd-apps") in Path(__file__).read_text(encoding="utf-8"):
        raise SystemExit("the app helper still writes outside NetworkManager")
    for path in key_dir.rglob("*"):
        if path.is_file() and path.resolve() != kept.resolve() and b"not-stored-secret" in path.read_bytes():
            raise SystemExit(f"the passphrase was written to {path}")
    shutil.rmtree(key_dir, ignore_errors=True)
    installed = []

    def install_runner(args):
        installed.append(list(args))
        return Result()

    install_one("com.discordapp.Discord", install_runner)
    if installed != [["install", "-y", "--noninteractive", "--system", "flathub", "com.discordapp.Discord"]]:
        raise SystemExit(f"flatpak was invoked wrong: {installed}")
    install_ids(["com.discordapp.Discord", "org.freedesktop.Piper"], install_runner)
    if installed[-1] != [
        "install", "-y", "--noninteractive", "--system", "flathub",
        "com.discordapp.Discord", "org.freedesktop.Piper",
    ]:
        raise SystemExit(f"a shared download was {installed[-1]}")
    try:
        install_ids(["com.discordapp.Discord"] * 41, install_runner)
    except InstallError:
        pass
    else:
        raise SystemExit("a huge download was accepted")
    try:
        install_one("com.brave.Browser", install_runner)
    except InstallError as exc:
        if str(exc) != "That app was refused.":
            raise SystemExit(f"Brave install was {exc}") from exc
    else:
        raise SystemExit("Brave was installed again")
    try:
        install_one("../evil", install_runner)
    except InstallError:
        pass
    else:
        raise SystemExit("a bad id was installed")
    if len(installed) != 2:
        raise SystemExit("a refused app reached flatpak")
    import inspect
    if "pty.openpty" not in inspect.getsource(_flatpak):
        raise SystemExit("flatpak output would stay buffered")
    try:
        _nmcli(["device", "wifi", "list", "--rescan", "yes"])
    except SystemExit as exc:
        if str(exc) != "refusing a network rescan":
            raise SystemExit(f"rescan refusal was {exc}") from exc
    else:
        raise SystemExit("a rescan was allowed")
    try:
        _nmcli(["-t", "-f", "CONNECTIVITY", "general"])
    except SystemExit as exc:
        if str(exc) != "self-check tried to run nmcli":
            raise SystemExit(f"nmcli guard was {exc}") from exc
    else:
        raise SystemExit("self-check reached NetworkManager")
    try:
        _flatpak(["install", "flathub", "com.discordapp.Discord"])
    except SystemExit as exc:
        if str(exc) != "self-check tried to run flatpak":
            raise SystemExit(f"flatpak guard was {exc}") from exc
    else:
        raise SystemExit("self-check reached Flatpak")
    log_path = Path("/tmp/wasd-apps-log-self")
    if log_path.is_symlink() or log_path.exists():
        log_path.unlink()
    os.environ["WASD_APP_LOG"] = str(log_path)
    log = TerminalLog(log_path)
    log.feed("Fetching 1/3\r\x1b[32mFetching 2/3\x1b[0m\rFetching 3/3\nInstalled\n")
    text = log_path.read_text(encoding="utf-8")
    if "Fetching 1/3" in text or "Fetching 2/3" in text or "\x1b" in text:
        raise SystemExit(f"the log kept a redraw: {text!r}")
    if text.splitlines() != ["Fetching 3/3", "Installed"]:
        raise SystemExit(f"the log was {text!r}")
    if (log_path.stat().st_mode & 0o777) != 0o644:
        raise SystemExit(f"the log mode was {oct(log_path.stat().st_mode & 0o777)}")
    again = TerminalLog(log_path)
    again.feed("Next app\n")
    if log_path.read_text(encoding="utf-8").splitlines() != ["Fetching 3/3", "Installed", "Next app"]:
        raise SystemExit("a later install replaced the log")
    shown = read_app_log()
    if shown.splitlines() != ["Fetching 3/3", "Installed", "Next app"]:
        raise SystemExit(f"the visible log was {shown!r}")
    link = Path("/tmp/wasd-apps-log-link")
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(log_path)
    os.environ["WASD_APP_LOG"] = str(link)
    if read_app_log():
        raise SystemExit("a linked log was shown")
    os.environ.pop("WASD_APP_LOG", None)
    log_path.unlink()
    link.unlink()
    previous_channel = os.environ.get("WASD_CHANNEL")
    channel_file = Path("/tmp/wasd-channel-self")
    if channel_file.is_symlink() or channel_file.exists():
        channel_file.unlink()
    os.environ.pop("WASD_CHANNEL", None)
    os.environ["WASD_CHANNEL_FILE"] = str(channel_file)
    try:
        if channel_name() != "normal":
            raise SystemExit("a missing channel file was not normal")
        channel_file.write_text("hardcore\n", encoding="utf-8")
        if channel_name() != "hardcore":
            raise SystemExit("the channel file was not read")
        channel_file.write_text("nope\n", encoding="utf-8")
        if channel_name() != "normal":
            raise SystemExit("a bad channel file was accepted")
        os.environ["WASD_CHANNEL"] = "hardcore"
        if channel_name() != "hardcore":
            raise SystemExit("WASD_CHANNEL did not override the file")
        mixed = [
            {"name": "Discord", "id": "com.discordapp.Discord"},
            {"name": "Sunshine", "id": SUNSHINE_ID},
            {"name": "OpenDeck", "id": OPENDECK_ID},
        ]
        os.environ["WASD_CHANNEL"] = "normal"
        if download_plan(mixed) != (["com.discordapp.Discord"], 0):
            raise SystemExit("normal kept a hardcore app")
        if download_plan([{"name": "Sunshine", "id": SUNSHINE_ID}]) != ([], 0):
            raise SystemExit("Sunshine alone was queued on normal")
        if download_plan([{"name": "OpenDeck", "id": OPENDECK_ID}]) != ([], 0):
            raise SystemExit("OpenDeck alone was queued on normal")
        os.environ["WASD_CHANNEL"] = "hardcore"
        queued, refused = download_plan(mixed)
        if queued != ["com.discordapp.Discord", SUNSHINE_ID, OPENDECK_ID] or refused != 0:
            raise SystemExit(f"hardcore dropped an app: {queued}")
        try:
            install_ids([SUNSHINE_ID], install_runner)
        except InstallError:
            raise SystemExit("Sunshine was refused on hardcore") from None
        if installed[-1][-1] != SUNSHINE_ID:
            raise SystemExit(f"Sunshine was not downloaded: {installed[-1]}")
        os.environ["WASD_CHANNEL"] = "normal"
        try:
            install_ids([SUNSHINE_ID], install_runner)
        except InstallError as exc:
            if str(exc) != "That app was refused.":
                raise SystemExit(f"Sunshine on normal was {exc}") from exc
        else:
            raise SystemExit("Sunshine was installed on normal")
        sunshine_calls = [args for args in installed if SUNSHINE_ID in args]
        if len(sunshine_calls) != 1:
            raise SystemExit(f"Sunshine reached flatpak {len(sunshine_calls)} times")
        os.environ["WASD_CHANNEL"] = "hardcore"
        install_ids([OPENDECK_ID], install_runner)
        if installed[-1][-1] != OPENDECK_ID:
            raise SystemExit(f"OpenDeck was not downloaded: {installed[-1]}")
        os.environ["WASD_CHANNEL"] = "normal"
        try:
            install_ids([OPENDECK_ID], install_runner)
        except InstallError as exc:
            if str(exc) != "That app was refused.":
                raise SystemExit(f"OpenDeck on normal was {exc}") from exc
        else:
            raise SystemExit("OpenDeck was installed on normal")
        opendeck_calls = [args for args in installed if OPENDECK_ID in args]
        if len(opendeck_calls) != 1:
            raise SystemExit(f"OpenDeck reached flatpak {len(opendeck_calls)} times")
    finally:
        if previous_channel is None:
            os.environ.pop("WASD_CHANNEL", None)
        else:
            os.environ["WASD_CHANNEL"] = previous_channel
        os.environ.pop("WASD_CHANNEL_FILE", None)
        if channel_file.exists() and not channel_file.is_symlink():
            channel_file.unlink()
    share = Path("/tmp/wasd-sunshine-share")
    home = Path("/tmp/wasd-sunshine-home")
    etc_root = Path("/tmp/wasd-sunshine-etc")
    runtime = Path("/tmp/wasd-sunshine-runtime")
    for tree in (share, home, etc_root, runtime):
        if tree.is_symlink():
            tree.unlink()
        elif tree.exists():
            shutil.rmtree(tree)
    (share / "modules-load.d").mkdir(parents=True)
    (share / "udev/rules.d").mkdir(parents=True)
    (share / "systemd/user").mkdir(parents=True)
    home.mkdir()
    etc_root.mkdir()
    (share / "modules-load.d/60-sunshine.conf").write_text("uhid\n", encoding="utf-8")
    rules_text = 'KERNEL=="uhid", GROUP="input", MODE="0660", TAG+="uaccess"\n'
    (share / "udev/rules.d/60-sunshine.rules").write_text(rules_text, encoding="utf-8")
    unit_text = (
        "[Service]\n"
        "ExecStart=/app/bin/sunshine\n"
        "[Install]\n"
        "WantedBy=graphical-session.target\n"
    )
    (share / "systemd/user" / SUNSHINE_UNIT).write_text(unit_text, encoding="utf-8")
    (share / "udev/rules.d/linked.rules").symlink_to("60-sunshine.rules")
    seen_host = []

    class Result:
        def __init__(self, code=0):
            self.returncode = code

    def host_runner(args):
        seen_host.append(list(args))
        return Result()

    try:
        sunshine_host_setup(share, home, "alex", os.getuid(), os.getgid(), host_runner, etc_root, runtime)
    except InstallError as exc:
        raise SystemExit(f"Sunshine setup failed: {exc}") from exc
    if (etc_root / "modules-load.d/60-sunshine.conf").read_text(encoding="utf-8") != "uhid\n":
        raise SystemExit("the uhid module file was not copied")
    if (etc_root / "udev/rules.d/60-sunshine.rules").read_text(encoding="utf-8") != rules_text:
        raise SystemExit("the udev rules were not copied")
    (share / "udev/rules.d/60-sunshine.rules").write_text(
        'KERNEL=="sda", RUN+="/bin/false"\n',
        encoding="utf-8",
    )
    try:
        sunshine_host_setup(share, home, "alex", os.getuid(), os.getgid(), host_runner, etc_root, runtime)
    except InstallError:
        pass
    else:
        raise SystemExit("a udev rule outside uinput and uhid was copied")
    (share / "udev/rules.d/60-sunshine.rules").write_text(rules_text, encoding="utf-8")
    unit_path = home / ".config/systemd/user" / SUNSHINE_UNIT
    if unit_path.read_text(encoding="utf-8") != unit_text:
        raise SystemExit("the user service was not copied")
    link = home / ".config/systemd/user/graphical-session.target.wants" / SUNSHINE_UNIT
    if not link.is_symlink() or os.readlink(link) != f"../{SUNSHINE_UNIT}":
        raise SystemExit(f"Sunshine was not enabled for the desktop: {link}")
    if any(args[0] == "runuser" for args in seen_host):
        raise SystemExit("Sunshine started without a user session")
    if seen_host[0] != ["modprobe", "uhid"]:
        raise SystemExit(f"uhid was not loaded: {seen_host}")
    runtime.mkdir()
    (runtime / "bus").write_text("", encoding="utf-8")
    seen_host.clear()
    sunshine_host_setup(share, home, "alex", os.getuid(), os.getgid(), host_runner, etc_root, runtime)
    start = [args for args in seen_host if args and args[0] == "runuser"]
    if len(start) != 1 or "enable" not in start[0] or "--now" not in start[0] or SUNSHINE_UNIT not in start[0]:
        raise SystemExit(f"Sunshine was not started: {start}")
    if f"XDG_RUNTIME_DIR={runtime}" not in start[0]:
        raise SystemExit("the user session was not passed to Sunshine")
    rules = share / "udev/rules.d/60-sunshine.rules"
    rules.unlink()
    rules.symlink_to("linked.rules")
    try:
        sunshine_host_setup(share, home, "alex", os.getuid(), os.getgid(), host_runner, etc_root, runtime)
    except InstallError:
        pass
    else:
        raise SystemExit("a linked udev file was copied")
    for tree in (share, home, etc_root, runtime):
        if tree.is_symlink():
            tree.unlink()
        elif tree.exists():
            shutil.rmtree(tree)
    deck_rules = Path(__file__).resolve().parent / "40-streamdeck.rules"
    deck_text = deck_rules.read_text(encoding="utf-8")
    if 'idProduct}=="0060"' not in deck_text or 'idProduct}=="0080"' not in deck_text:
        raise SystemExit("the 15-key deck is missing from the rules")
    deck_etc = Path("/tmp/wasd-opendeck-etc")
    if deck_etc.is_symlink():
        deck_etc.unlink()
    elif deck_etc.exists():
        shutil.rmtree(deck_etc)
    deck_etc.mkdir()
    deck_seen = []

    def deck_runner(args):
        deck_seen.append(list(args))
        return Result()

    try:
        opendeck_host_setup(deck_rules, deck_runner, deck_etc)
    except InstallError as exc:
        raise SystemExit(f"OpenDeck setup failed: {exc}") from exc
    copied = deck_etc / "udev/rules.d/40-streamdeck.rules"
    if copied.read_text(encoding="utf-8") != deck_text:
        raise SystemExit("the Stream Deck rules were not copied")
    if deck_seen != [
        ["udevadm", "control", "--reload-rules"],
        ["udevadm", "trigger", "--subsystem-match=usb"],
        ["udevadm", "trigger", "--subsystem-match=hidraw"],
    ]:
        raise SystemExit(f"the deck was not made available: {deck_seen}")
    linked = Path("/tmp/wasd-opendeck-rules")
    if linked.is_symlink() or linked.exists():
        linked.unlink()
    linked.symlink_to(deck_rules)
    try:
        opendeck_host_setup(linked, deck_runner, deck_etc)
    except InstallError:
        pass
    else:
        raise SystemExit("a linked rules file was copied")
    linked.unlink()
    shutil.rmtree(deck_etc)
    import tempfile
    with tempfile.TemporaryDirectory(prefix="wasd-apps-mark-") as raw:
        marker = Path(raw) / "apps-set"
        os.environ["WASD_APPS_MARK"] = str(marker)
        os.environ["PKEXEC_UID"] = "1000"
        try:
            if skip_main() != 0 or marker.read_text(encoding="utf-8") != "skipped\n":
                raise SystemExit("the app marker was not written")
            if skip_main() == 0 or mark_main() == 0:
                raise SystemExit("the app marker was written twice")
        finally:
            os.environ.pop("WASD_APPS_MARK", None)
            os.environ.pop("PKEXEC_UID", None)
    print("apps self-check ok")


def main():
    if "--self-check" in sys.argv:
        self_check()
        return 0
    if "--online" in sys.argv:
        return online_main()
    if "--list" in sys.argv:
        return list_main()
    if "--install" in sys.argv:
        return install_main()
    if "--skip" in sys.argv:
        return skip_main()
    if "--mark" in sys.argv:
        return mark_main()
    if "--connect" in sys.argv:
        return connect_main()
    if "--address" in sys.argv:
        return address_main()
    print("Nothing was changed.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
