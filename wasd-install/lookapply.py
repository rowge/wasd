#!/usr/bin/env python3
"""Apply the Look step on the installed system.

The loading picture, the login picture, the theme, and the wallpaper are
the ones chosen in WASD Install. The lock screen uses the login picture.
The session splash stays the WASD W. A theme wallpaper is not applied.

--rebuild asks rpm-ostree to include the loading picture. It does that only
when the root is / and this is not a self-check. It does not reboot.
A rebuild that cannot run still leaves the other choices in place.
"""

import argparse
import hashlib
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

FILE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
USER_NAME = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
PACKAGE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
SPLASH = "com.valve.vapor.desktop"
SKIP_FILES = {"kcminputrc"}
# Package id, Kvantum skin, widget style. A missing skin is not guessed.
THEMES = {
    "Sweet KDE": ("Sweet", "Sweet-Ambar-Blue", "kvantum"),
    "Layan": ("com.github.vinceliuice.Layan", "Layan-solid", "kvantum-dark"),
    "We10XOS-dark": ("com.github.yeyushengfan258.We10XOS-dark", "We10XOS-dark", "kvantum"),
    "Ant-Dark": ("Ant-Dark", "Ant-Dark", "kvantum"),
    "Nordic": ("Nordic", "Nordic-Darker-Solid", "kvantum"),
    "ChromeOS": ("com.github.vinceliuice.ChromeOS-dark", "ChromeOS-dark", "kvantum-dark"),
    "Otto": ("Otto", "Otto", "kvantum-dark"),
    "Carl": ("Carl", "Carl", "kvantum-dark"),
    "WhiteSur-Dark": ("com.github.vinceliuice.WhiteSur-dark", "WhiteSurDark", "kvantum-dark"),
    "Edna-Light": ("Edna-Light", "Edna-Light", "kvantum"),
    "Expose Blue": ("org.magpie.exblue.desktop", None, "Breeze"),
    "Expose Metallic": ("org.magpie.exmetal.desktop", "ExposeMetallic", "kvantum"),
    "Expose Dark": ("org.magpie.exdark.desktop", "ExposeDark", "kvantum"),
}
LOOK_MESSAGES = {
    "The desktop was not set.",
    "Choose a picture from the list.",
    "Choose a theme from the list.",
    "That picture is not installed.",
    "The wallpaper did not change.",
    "Could not prepare the loading picture.",
    "Choose the look again.",
    "The desktop was already set.",
}


class LookError(Exception):
    pass


def safe_file(name):
    return (
        isinstance(name, str)
        and name not in {".", ".."}
        and not name.startswith(".")
        and FILE_NAME.fullmatch(name) is not None
    )


def look_from(data):
    """Return the look dict, or None when the installer did not save one."""
    keys = ("loading", "login", "theme", "wallpaper")
    if not any(key in data for key in keys):
        return None
    if not all(key in data for key in keys):
        raise LookError("Choose the look again.")
    loading = data.get("loading")
    login = data.get("login")
    theme = data.get("theme")
    wallpaper = data.get("wallpaper")
    if not safe_file(loading) or not safe_file(login) or not safe_file(wallpaper):
        raise LookError("Choose a picture from the list.")
    if not isinstance(theme, str) or theme not in THEMES:
        raise LookError("Choose a theme from the list.")
    package, skin, widget = THEMES[theme]
    if PACKAGE_NAME.fullmatch(package) is None:
        raise LookError("Choose a theme from the list.")
    if skin is not None and PACKAGE_NAME.fullmatch(skin) is None:
        raise LookError("Choose a theme from the list.")
    return {
        "loading": loading,
        "login": login,
        "theme": theme,
        "package": package,
        "skin": skin,
        "widget": widget,
        "wallpaper": wallpaper,
    }


def look_problem(data):
    if not isinstance(data, dict):
        return "Choose the look again. Nothing was erased."
    try:
        look_from(data)
    except LookError:
        return "Choose the look again. Nothing was erased."
    return ""


def _live(root):
    return root.resolve() == Path("/").resolve() and os.environ.get("WASD_SELF_CHECK") != "1"


def _inside(folder, name):
    folder = folder.resolve()
    candidate = (folder / name).resolve()
    if not candidate.is_file() or folder not in candidate.parents:
        raise LookError("That picture is not installed.")
    return candidate


def parse_defaults(text):
    sections = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]") and "][" in line:
            file_name, group = line[1:-1].split("][", 1)
            current = [file_name, group, []]
            sections.append(current)
            continue
        if current and line and not line.startswith(("#", ";")) and "=" in line:
            key, value = line.split("=", 1)
            current[2].append((key.strip(), value.strip()))
    return sections


# Root writes never follow a link. Each path is opened one name at a time
# from a trusted base: the target root, or the user's home. A link, or a
# file that is not a regular file, is refused. Files under the home are
# owned by that user; files under the root stay root's.
_BASES = []
CHOICES_FILE = Path("/etc/wasd/choices.json")


def trust_bases(root, home, user):
    del _BASES[:]
    uid = gid = None
    if os.geteuid() == 0 and user:
        try:
            record = pwd.getpwnam(user)
        except KeyError as exc:
            raise LookError("The desktop was not set.") from exc
        uid, gid = record.pw_uid, record.pw_gid
    if home is not None:
        _BASES.append((Path(os.path.abspath(str(home))), uid, gid))
    _BASES.append((Path(os.path.abspath(str(root))), None, None))


def _target(path):
    raw = Path(os.path.abspath(str(path)))
    best = None
    for base, uid, gid in _BASES:
        if base in raw.parents and (best is None or len(base.parts) > len(best[0].parts)):
            best = (base, uid, gid)
    if best is None:
        # Only the self-check calls the writers without apply_look.
        return raw.parent, (raw.name,), None, None
    base, uid, gid = best
    parts = raw.relative_to(base).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise LookError("The desktop was not set.")
    return base, parts, uid, gid


def _open_dir(base, parts, create, uid, gid):
    if create:
        Path(base).mkdir(parents=True, exist_ok=True)
    fd = os.open(str(base), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        for part in parts:
            try:
                nxt = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, 0o755, dir_fd=fd)
                    nxt = os.open(part, flags, dir_fd=fd)
                    if uid is not None:
                        os.fchown(nxt, uid, gid)
                except OSError as exc:
                    raise LookError("The desktop was not set.") from exc
            except OSError as exc:
                raise LookError("The desktop was not set.") from exc
            os.close(fd)
            fd = nxt
        return fd
    except BaseException:
        os.close(fd)
        raise


def safe_read_text(path, limit=4 * 1024 * 1024):
    base, parts, uid, _gid = _target(path)
    try:
        parent = _open_dir(base, parts[:-1], False, None, None)
    except FileNotFoundError:
        return ""
    try:
        try:
            info = os.lstat(parts[-1], dir_fd=parent)
        except FileNotFoundError:
            return ""
        if not stat.S_ISREG(info.st_mode):
            raise LookError("The desktop was not set.")
        if uid is not None and info.st_nlink > 1:
            raise LookError("The desktop was not set.")
        if info.st_size > limit:
            raise LookError("The desktop was not set.")
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        try:
            return os.read(fd, limit).decode("utf-8", "replace")
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def safe_write(path, data, mode=0o644, exclusive=False):
    base, parts, uid, gid = _target(path)
    parent = _open_dir(base, parts[:-1], True, uid, gid)
    name = parts[-1]
    temporary = None
    fd = None
    try:
        try:
            info = os.lstat(name, dir_fd=parent)
        except FileNotFoundError:
            info = None
        if info is not None and (exclusive or not stat.S_ISREG(info.st_mode)):
            raise LookError("The desktop was not set.")
        temporary = f".{name}.{os.getpid()}.wasd"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(temporary, flags, 0o600, dir_fd=parent)
        view = bytes(data)
        while view:
            view = view[os.write(fd, view):]
        os.fchmod(fd, mode)
        if uid is not None:
            os.fchown(fd, uid, gid)
        os.fsync(fd)
        os.close(fd)
        fd = None
        if exclusive:
            os.link(temporary, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
            os.unlink(temporary, dir_fd=parent)
        else:
            os.rename(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
        temporary = None
    except OSError as exc:
        raise LookError("The desktop was not set.") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary, dir_fd=parent)
            except OSError:
                pass
        os.close(parent)


def read_config(path):
    groups = {}
    order = []
    current = None
    text = safe_read_text(path)
    if text:
        for raw in text.splitlines():
            line = raw.strip()
            if line.startswith("[") and line.endswith("]") and "][" not in line:
                current = line[1:-1]
                if current not in groups:
                    groups[current] = []
                    order.append(current)
                continue
            if current and line and not line.startswith(("#", ";")) and "=" in line:
                key, value = line.split("=", 1)
                groups[current].append((key.strip(), value))
    return groups, order


def write_config(path, groups, order):
    lines = []
    seen = set()
    for group in order + [name for name in groups if name not in order]:
        if group in seen:
            continue
        seen.add(group)
        if lines:
            lines.append("")
        lines.append(f"[{group}]")
        for key, value in groups.get(group, []):
            lines.append(f"{key}={value}")
    safe_write(path, ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8"))


def set_keys(path, group, updates):
    groups, order = read_config(path)
    rows = [(key, value) for key, value in groups.get(group, []) if key not in updates]
    for key, value in updates.items():
        rows.append((key, value))
    groups[group] = rows
    if group not in order:
        order.append(group)
    write_config(path, groups, order)


def skipped_pair(group, key, value):
    if key in {"cursorTheme", "cursorSize"}:
        return True
    low = key.lower()
    if "wallpaper" in low or "wallpaper" in group.lower():
        return True
    if low in {"image", "previewimage"} and "wallpaper" in value.lower():
        return True
    return False


def write_text(path, text, user, home, mode=0o644):
    """Write one file. Ownership follows the trusted base (see safe_write)."""
    safe_write(path, text.encode("utf-8"), mode)


def config_bases(root, home):
    return [root / "etc/xdg", root / "etc/skel/.config", home / ".config"]


def apply_theme_files(root, home, user, look):
    package = root / "usr/share/plasma/look-and-feel" / look["package"]
    if not package.is_dir():
        raise LookError("Choose a theme from the list.")
    defaults = package / "contents/defaults"
    sections = []
    if defaults.is_file():
        sections = parse_defaults(defaults.read_text(encoding="utf-8", errors="replace"))
    for base in config_bases(root, home):
        for file_name, group, pairs in sections:
            if file_name in SKIP_FILES or not safe_file(file_name):
                continue
            updates = {
                key: value
                for key, value in pairs
                if not skipped_pair(group, key, value)
            }
            if updates:
                set_keys(base / file_name, group, updates)
        set_keys(
            base / "kdeglobals",
            "KDE",
            {"LookAndFeelPackage": look["package"], "widgetStyle": look["widget"]},
        )
        set_keys(
            base / "ksplashrc",
            "KSplash",
            {"Engine": "KSplashQML", "Theme": SPLASH},
        )
        if look["skin"]:
            kvantum = base / "Kvantum/kvantum.kvconfig"
            set_keys(kvantum, "General", {"theme": look["skin"]})


def set_header(text, header, updates):
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() == header:
            start = index
            break
    if start is None:
        if lines and lines[-1] != "":
            lines.append("")
        lines.append(header)
        for key, value in updates.items():
            lines.append(f"{key}={value}")
        return "\n".join(lines).rstrip() + "\n"
    end = len(lines)
    for index in range(start + 1, len(lines)):
        stripped = lines[index].strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            end = index
            break
    body = lines[start + 1:end]
    for key, value in updates.items():
        prefix = key + "="
        found = False
        for index, line in enumerate(body):
            if line.startswith(prefix):
                body[index] = prefix + value
                found = True
                break
        if not found:
            body.append(prefix + value)
    return "\n".join(lines[: start + 1] + body + lines[end:]).rstrip() + "\n"


def write_lock(path, url, user, home):
    text = safe_read_text(path)
    text = set_header(text, "[Greeter]", {"WallpaperPlugin": "org.kde.image"})
    text = set_header(
        text,
        "[Greeter][Wallpaper][org.kde.image][General]",
        {"Image": url, "PreviewImage": url},
    )
    write_text(path, text, user, home)


def apply_login(root, home, user, login_name):
    url = f"file:///usr/share/wasd/login/{login_name}"
    for path in (
        root / "etc/xdg/kscreenlockerrc",
        root / "etc/skel/.config/kscreenlockerrc",
        home / ".config/kscreenlockerrc",
    ):
        write_lock(path, url, user, home)
    drop = root / "etc/plasmalogin.conf.d/zz-wasd-login.conf"
    text = (
        "[Greeter]\n"
        "WallpaperPlugin=org.kde.image\n"
        "\n"
        "[Greeter][Wallpaper][org.kde.image][General]\n"
        f"Image={url}\n"
        f"PreviewImage={url}\n"
    )
    write_text(drop, text, user, None)
    main = root / "etc/plasmalogin.conf"
    write_lock(main, url, user, None)


def apply_wallpaper_script(root, home, user, wallpaper_name):
    """Save the chosen picture for the system desktop script.

    That script lives with the real shell. A script-only directory under
    the home directory replaces the whole shell, so the desktop stays black.
    Plasma also skips update scripts that live in the home directory.
    """
    if not safe_file(wallpaper_name):
        raise LookError("Choose a picture from the list.")
    url = f"file:///usr/share/wallpapers/wasd/{wallpaper_name}"
    text = f"[Wallpaper]\nImage={url}\n"
    for path, owner_home in (
        (root / "etc/xdg/wasd-wallpaperrc", None),
        (root / "etc/skel/.config/wasd-wallpaperrc", None),
        (home / ".config/wasd-wallpaperrc", home),
    ):
        write_text(path, text, user, owner_home)


def record_loading_name(root, source):
    name = Path(source).name
    if not safe_file(name):
        raise LookError("Could not prepare the loading picture.")
    path = Path(root) / "etc/wasd/loading-name"
    safe_write(path, (name + "\n").encode("utf-8"))
    return path


SHUTDOWN_MOUNT = "usr-share-plymouth-themes-wasd-background.png.mount"


def shutdown_picture_ready(png):
    """The shutdown splash can use this file. A link is refused."""
    png = Path(png)
    try:
        return not png.is_symlink() and png.is_file() and png.stat().st_size > 0
    except OSError:
        return False


def show_shutdown_picture(root):
    """Put the chosen picture where shutdown Plymouth reads it.

    Startup reads a copy inside the initramfs. Shutdown starts Plymouth
    again from the installed system and reads the theme file under /usr,
    which stays the stained-glass picture shipped in the image.
    """
    if not _live(root):
        return
    png = Path(root) / "etc/wasd/loading-background.png"
    if not shutdown_picture_ready(png):
        return
    subprocess.run(["systemctl", "restart", SHUTDOWN_MOUNT], capture_output=True)


def prepare_loading(root, source):
    dest = root / "etc/wasd/loading-background.png"
    if source.suffix.lower() == ".png":
        safe_write(dest, source.read_bytes())
        record_loading_name(root, source)
        return dest
    with tempfile.TemporaryDirectory(prefix="wasd-look-") as scratch:
        out = Path(scratch) / "loading.png"
        converters = []
        if shutil.which("ffmpeg"):
            converters.append(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), str(out)])
        if shutil.which("magick"):
            converters.append(["magick", str(source), str(out)])
        if shutil.which("convert"):
            converters.append(["convert", str(source), str(out)])
        for command in converters:
            proc = subprocess.run(command, capture_output=True)
            if proc.returncode == 0 and out.is_file() and not out.is_symlink() and out.stat().st_size > 0:
                safe_write(dest, out.read_bytes())
                record_loading_name(root, source)
                return dest
            out.unlink(missing_ok=True)
    raise LookError("Could not prepare the loading picture.")


def apply_files(root, home, user, look):
    _inside(root / "usr/share/wasd/loading", look["loading"])
    _inside(root / "usr/share/wasd/login", look["login"])
    _inside(root / "usr/share/wallpapers/wasd", look["wallpaper"])
    apply_theme_files(root, home, user, look)
    apply_login(root, home, user, look["login"])
    apply_wallpaper_script(root, home, user, look["wallpaper"])
    prepare_loading(root, root / "usr/share/wasd/loading" / look["loading"])


SESSION_KEYS = (
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "WAYLAND_DISPLAY",
    "DISPLAY",
    "XAUTHORITY",
    "XDG_CURRENT_DESKTOP",
)


def look_sentence(text):
    """The last line of a look failure, when it is one this window can show."""
    line = ""
    if text:
        lines = str(text).strip().splitlines()
        line = lines[-1].strip() if lines else ""
    if line in LOOK_MESSAGES:
        return line
    return "The desktop was not set."


def _runtime_uid(runtime):
    match = re.fullmatch(r"/run/user/([0-9]+)", runtime or "")
    if not match:
        return None
    return int(match.group(1))


def _accept_session_value(key, value, runtime):
    if key == "XDG_RUNTIME_DIR":
        return value == runtime and _runtime_uid(runtime) is not None
    if key == "DBUS_SESSION_BUS_ADDRESS":
        return value == f"unix:path={runtime}/bus"
    if key == "WAYLAND_DISPLAY":
        return re.fullmatch(r"wayland-[0-9]+", value or "") is not None
    if key == "DISPLAY":
        return re.fullmatch(r":[0-9]+(\.[0-9]+)?", value or "") is not None
    if key == "XAUTHORITY":
        path = Path(value)
        return value.startswith(runtime + "/") and ".." not in path.parts and "\n" not in value and "\0" not in value
    if key == "XDG_CURRENT_DESKTOP":
        return value == "KDE"
    return False


def session_values(uid, present, found):
    """Session variables for one user. This does not read the process table.

    present names entries under /run/user/<uid>, such as bus and wayland-0.
    found is that session's environment. Other variables are ignored.
    """
    if isinstance(uid, bool) or not isinstance(uid, int) or uid < 0:
        raise LookError("The desktop was not set.")
    runtime = f"/run/user/{uid}"
    names = set(present or ())
    found = found if isinstance(found, dict) else {}
    env = {}
    if "bus" in names:
        env["XDG_RUNTIME_DIR"] = runtime
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
    wayland = found.get("WAYLAND_DISPLAY") or ""
    if re.fullmatch(r"wayland-[0-9]+", wayland) and wayland in names:
        env["WAYLAND_DISPLAY"] = wayland
    elif "wayland-0" in names:
        env["WAYLAND_DISPLAY"] = "wayland-0"
    display = found.get("DISPLAY") or ""
    if _accept_session_value("DISPLAY", display, runtime):
        env["DISPLAY"] = display
    auth = found.get("XAUTHORITY") or ""
    if _accept_session_value("XAUTHORITY", auth, runtime):
        env["XAUTHORITY"] = auth
    if found.get("XDG_CURRENT_DESKTOP") == "KDE":
        env["XDG_CURRENT_DESKTOP"] = "KDE"
    if "DBUS_SESSION_BUS_ADDRESS" not in env:
        raise LookError("The wallpaper did not change.")
    return env


def parse_environ(blob):
    env = {}
    if isinstance(blob, str):
        blob = blob.encode()
    for part in blob.split(b"\0"):
        if b"=" not in part:
            continue
        key, value = part.split(b"=", 1)
        try:
            env[key.decode("utf-8")] = value.decode("utf-8")
        except UnicodeError:
            continue
    return env


def live_session_env(user):
    """The Plasma session for this user. The tools do nothing without its bus."""
    if USER_NAME.fullmatch(user) is None or user == "root":
        raise LookError("The desktop was not set.")
    try:
        uid = pwd.getpwnam(user).pw_uid
    except KeyError as exc:
        raise LookError("The desktop was not set.") from exc
    runtime = Path(f"/run/user/{uid}")
    if runtime.is_symlink() or not runtime.is_dir():
        raise LookError("The wallpaper did not change.")
    present = set()
    bus = runtime / "bus"
    if bus.exists() and not bus.is_symlink():
        present.add("bus")
    try:
        children = list(runtime.iterdir())
    except OSError as exc:
        raise LookError("The wallpaper did not change.") from exc
    for child in children:
        if re.fullmatch(r"wayland-[0-9]+", child.name) and not child.is_symlink():
            present.add(child.name)
    found = {}
    proc = Path("/proc")
    if proc.is_dir() and not proc.is_symlink():
        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if entry.stat().st_uid != uid:
                    continue
                command = (entry / "cmdline").read_bytes().split(b"\0", 1)[0]
                if command != b"plasmashell" and not command.endswith(b"/plasmashell"):
                    continue
                found = parse_environ((entry / "environ").read_bytes())
                break
            except OSError:
                continue
    return session_values(uid, present, found)


def session_command(user, env, argv):
    """runuser plus the session variables, then the tool. The bus is required."""
    if USER_NAME.fullmatch(user) is None or user == "root":
        raise LookError("The desktop was not set.")
    if not isinstance(env, dict) or not argv or any(not isinstance(item, str) or item == "" for item in argv):
        raise LookError("The desktop was not set.")
    runtime = env.get("XDG_RUNTIME_DIR") or ""
    if _runtime_uid(runtime) is None:
        raise LookError("The wallpaper did not change.")
    if any(char in item for item in argv for char in ("\n", "\0")):
        raise LookError("The desktop was not set.")
    command = ["runuser", "-u", user, "--", "env"]
    for key in SESSION_KEYS:
        value = env.get(key)
        if not isinstance(value, str) or not _accept_session_value(key, value, runtime):
            continue
        command.append(f"{key}={value}")
    if not any(item.startswith("DBUS_SESSION_BUS_ADDRESS=") for item in command):
        raise LookError("The wallpaper did not change.")
    return command + list(argv)


def run_session(user, look):
    env = live_session_env(user)
    theme = session_command(user, env, ["lookandfeeltool", "--apply", look["package"]])
    if not safe_file(look["wallpaper"]):
        raise LookError("The wallpaper did not change.")
    wall_cmd = session_command(
        user,
        env,
        ["/usr/libexec/wasd-apply-wallpaper", f"/usr/share/wallpapers/wasd/{look['wallpaper']}"],
    )
    theme_proc = subprocess.run(theme, capture_output=True)
    if theme_proc.returncode != 0:
        err = (theme_proc.stderr or b"").decode("utf-8", "replace")
        raise LookError(look_sentence(err))
    wall = subprocess.run(wall_cmd, capture_output=True)
    if wall.returncode != 0:
        raise LookError("The wallpaper did not change.")


def rebuild_initramfs(png):
    """Include the loading picture. Never called from a self-check or a temp root."""
    if not shutil.which("rpm-ostree"):
        return "The loading screen waits for the next system update, then a restart."
    stamp = Path("/etc/wasd/loading-rebuilt")
    digest = hashlib.sha256(png.read_bytes()).hexdigest()
    if stamp.is_file() and stamp.read_text(encoding="utf-8", errors="replace").strip() == digest:
        return ""
    command = [
        "rpm-ostree",
        "initramfs",
        "--enable",
        "--arg=-I",
        "--arg=/etc/wasd/loading-background.png",
    ]
    proc = subprocess.run(command, capture_output=True, text=True)
    output = ((proc.stdout or "") + (proc.stderr or "")).lower()
    if proc.returncode != 0 and "already enabled" in output:
        off = subprocess.run(["rpm-ostree", "initramfs", "--disable"], capture_output=True, text=True)
        proc = subprocess.run(command, capture_output=True, text=True) if off.returncode == 0 else off
    if proc.returncode != 0:
        return "The loading screen waits for the next system update, then a restart."
    safe_write(stamp, (digest + "\n").encode("utf-8"))
    return ""


def apply_look(root, home, user, look, session=False, rebuild=False):
    if USER_NAME.fullmatch(user) is None or user == "root":
        raise LookError("The desktop was not set.")
    root = Path(root)
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    trust_bases(root, home, user)
    apply_files(root, home, user, look)
    if session and _live(root):
        try:
            run_session(user, look)
        finally:
            # The theme tool can put its own splash and wallpaper back.
            apply_files(root, home, user, look)
    show_shutdown_picture(root)
    note = ""
    if rebuild and _live(root):
        note = rebuild_initramfs(root / "etc/wasd/loading-background.png")
    return note


def picture_name(value, prefix, folder):
    """A picture file name from one config value, or empty when it is not one."""
    if not isinstance(value, str) or not value.startswith(prefix):
        return ""
    name = value[len(prefix):]
    if not safe_file(name):
        return ""
    path = Path(folder) / name
    if path.is_symlink() or not path.is_file():
        return ""
    return name


def image_name(path, prefix, folder):
    file_path = Path(path)
    if file_path.is_symlink() or not file_path.is_file():
        return ""
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if len(text) > 1_000_000:
        text = text[:1_000_000]
    section = ""
    found = ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line
            continue
        if not line.startswith("Image="):
            continue
        # The desktop file uses [Wallpaper]. Plasma's own files name the plugin too.
        plain = section.strip("[]")
        if "Wallpaper" not in section:
            continue
        if "org.kde.image" not in section and plain != "Wallpaper":
            continue
        name = picture_name(line.split("=", 1)[1].strip(), prefix, folder)
        if name:
            found = name
    return found


def saved_name(path, key, folder):
    file_path = Path(path)
    if file_path.is_symlink() or not file_path.is_file():
        return ""
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return ""
    if not isinstance(data, dict):
        return ""
    name = data.get(key)
    if not safe_file(name):
        return ""
    picture = Path(folder) / name
    if picture.is_symlink() or not picture.is_file():
        return ""
    return name


def loading_name(root):
    path = Path(root) / "etc/wasd/loading-name"
    folder = Path(root) / "usr/share/wasd/loading"
    if path.is_symlink() or not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    name = text.strip()
    if not safe_file(name):
        return ""
    picture = folder / name
    if picture.is_symlink() or not picture.is_file():
        return ""
    return name


def current_choices(root, home):
    """The three pictures WASD Look should open on. This only reads."""
    root = Path(root)
    home = Path(home)
    loading_dir = root / "usr/share/wasd/loading"
    login_dir = root / "usr/share/wasd/login"
    wall_dir = root / "usr/share/wallpapers/wasd"
    login_prefix = "file:///usr/share/wasd/login/"
    wall_prefix = "file:///usr/share/wallpapers/wasd/"
    choices = root / "etc/wasd/choices.json"
    loading = loading_name(root) or saved_name(choices, "loading", loading_dir)
    login = (
        image_name(home / ".config/kscreenlockerrc", login_prefix, login_dir)
        or image_name(root / "etc/xdg/kscreenlockerrc", login_prefix, login_dir)
        or image_name(root / "etc/plasmalogin.conf", login_prefix, login_dir)
        or saved_name(choices, "login", login_dir)
    )
    wallpaper = (
        image_name(home / ".config/plasma-org.kde.plasma.desktop-appletsrc", wall_prefix, wall_dir)
        or image_name(home / ".config/wasd-wallpaperrc", wall_prefix, wall_dir)
        or image_name(root / "etc/xdg/wasd-wallpaperrc", wall_prefix, wall_dir)
        or saved_name(choices, "wallpaper", wall_dir)
    )
    return {"loading": loading, "login": login, "wallpaper": wallpaper}


def marker_path(root):
    override = os.environ.get("WASD_LOOK_MARK")
    if override and "PKEXEC_UID" not in os.environ:
        return Path(override)
    return Path(root) / "etc/wasd/look-set"


def write_marker(root):
    path = marker_path(root)
    if path.is_symlink():
        raise LookError("The desktop was not set.")
    safe_write(path, b"ok\n")


def home_for(root, user, home):
    if home:
        return Path(home)
    if _live(Path(root)):
        try:
            return Path(pwd.getpwnam(user).pw_dir)
        except KeyError as exc:
            raise LookError("The desktop was not set.") from exc
    return Path(root) / "home" / user


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--choices")
    parser.add_argument("--user")
    parser.add_argument("--home")
    parser.add_argument("--root", default="/")
    parser.add_argument("--session", action="store_true")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--no-mark", action="store_true")
    parser.add_argument("--current", action="store_true")
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args(argv)
    if args.self_check:
        self_check()
        return 0
    if args.current:
        if os.environ.get("WASD_SELF_CHECK") == "1":
            print("This computer was not changed.", file=sys.stderr)
            return 2
        try:
            home = Path.home()
        except RuntimeError:
            home = Path("/var/empty")
        print(json.dumps(current_choices(Path("/"), home), separators=(",", ":")))
        return 0
    pkexec_uid = os.environ.get("PKEXEC_UID")
    if pkexec_uid is not None:
        # Called through polkit by a desktop user. Only that user's own
        # first-boot look is applied, from the saved install choices, to
        # the running system, once.
        try:
            record = pwd.getpwuid(int(pkexec_uid))
        except (KeyError, ValueError):
            print("The desktop was not set.", file=sys.stderr)
            return 2
        if record.pw_uid == 0 or USER_NAME.fullmatch(record.pw_name) is None:
            print("The desktop was not set.", file=sys.stderr)
            return 2
        if args.root != "/" or args.home or (args.user and args.user != record.pw_name):
            print("The desktop was not set.", file=sys.stderr)
            return 2
        if args.choices and os.path.abspath(args.choices) != str(CHOICES_FILE):
            print("Choose the look again.", file=sys.stderr)
            return 2
        if os.path.lexists(marker_path("/")):
            print("The desktop was already set.", file=sys.stderr)
            return 1
        args.choices = str(CHOICES_FILE)
        args.user = record.pw_name
        args.home = record.pw_dir
        args.no_mark = False
    if not args.choices or not args.user:
        print("Choose the look again.", file=sys.stderr)
        return 2
    if os.environ.get("WASD_SELF_CHECK") == "1" and (args.session or args.rebuild) and args.root == "/":
        print("This computer was not changed.", file=sys.stderr)
        return 2
    try:
        if pkexec_uid is not None:
            del _BASES[:]
            _BASES.append((Path("/etc/wasd"), None, None))
            data = json.loads(safe_read_text(CHOICES_FILE) or "null")
        else:
            data = json.loads(Path(args.choices).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise LookError("Choose the look again.")
        look = look_from(data)
        if look is None:
            return 0
        home = home_for(args.root, args.user, args.home)
        note = apply_look(
            Path(args.root),
            home,
            args.user,
            look,
            session=args.session,
            rebuild=args.rebuild,
        )
    except (OSError, json.JSONDecodeError, LookError) as exc:
        message = str(exc) if str(exc) in LOOK_MESSAGES else "The desktop was not set."
        print(message, file=sys.stderr)
        return 1
    if not args.no_mark:
        try:
            write_marker(args.root)
        except LookError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    if note:
        print(note, file=sys.stderr)
    return 0


def _sample_root(root, package, defaults):
    package_dir = root / "usr/share/plasma/look-and-feel" / package
    package_dir.mkdir(parents=True)
    (package_dir / "contents").mkdir()
    (package_dir / "contents/defaults").write_text(defaults, encoding="utf-8")
    for folder, name in (
        ("usr/share/wasd/loading", "stained-glass.png"),
        ("usr/share/wasd/login", "throne.png"),
        ("usr/share/wallpapers/wasd", "camp.png"),
    ):
        path = root / folder
        path.mkdir(parents=True, exist_ok=True)
        (path / name).write_bytes(b"\x89PNG\r\n\x1a\nwasd")


def self_check():
    import inspect
    import tempfile

    os.environ["WASD_SELF_CHECK"] = "1"
    defaults = """[kdeglobals][General]
ColorScheme=Sweet

[kdeglobals][Icons]
Theme=candy-icons

[kdeglobals][KDE]
widgetStyle=kvantum

[kwinrc][org.kde.kdecoration2]
library=org.kde.kwin.aurorae
theme=Sweet-Dark

[plasmarc][Theme]
name=Sweet

[kcminputrc][Mouse]
cursorTheme=breeze_cursors

[plasmarc][Wallpapers]
Image=file:///usr/share/wallpapers/Next/contents/images/Sweet.jpg
"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _sample_root(root, "Sweet", defaults)
        home = root / "home/alex"
        look = look_from(
            {
                "loading": "stained-glass.png",
                "login": "throne.png",
                "theme": "Sweet KDE",
                "wallpaper": "camp.png",
            }
        )
        note = apply_look(root, home, "alex", look, session=True, rebuild=True)
        if note:
            raise SystemExit(f"a temp root tried to rebuild ({note})")
        kde = (home / ".config/kdeglobals").read_text(encoding="utf-8")
        if "ColorScheme=Sweet" not in kde or "LookAndFeelPackage=Sweet" not in kde:
            raise SystemExit("the theme was not written")
        if "widgetStyle=kvantum" not in kde or "cursorTheme" in kde:
            raise SystemExit("the theme kept a cursor or dropped the widget style")
        if "Sweet.jpg" in kde:
            raise SystemExit("the theme wallpaper was applied")
        splash = (home / ".config/ksplashrc").read_text(encoding="utf-8")
        if f"Theme={SPLASH}" not in splash:
            raise SystemExit("the session splash was replaced")
        skin = (home / ".config/Kvantum/kvantum.kvconfig").read_text(encoding="utf-8")
        if "theme=Sweet-Ambar-Blue" not in skin:
            raise SystemExit("the Kvantum skin was not the one for this theme")
        xdg = (root / "etc/xdg/kdeglobals").read_text(encoding="utf-8")
        if "LookAndFeelPackage=Sweet" not in xdg:
            raise SystemExit("the system theme was not written")
        lock = (home / ".config/kscreenlockerrc").read_text(encoding="utf-8")
        image_lines = [line for line in lock.splitlines() if line.startswith("Image=")]
        if image_lines != ["Image=file:///usr/share/wasd/login/throne.png"]:
            raise SystemExit("the lock screen picture was wrong")
        if "PreviewImage=file:///usr/share/wasd/login/throne.png" not in lock:
            raise SystemExit("the lock screen preview was wrong")
        if "WallpaperPlugin=org.kde.image" not in lock:
            raise SystemExit("the lock screen plugin was wrong")
        choice = "Image=file:///usr/share/wallpapers/wasd/camp.png\n"
        rc = (home / ".config/wasd-wallpaperrc").read_text(encoding="utf-8")
        if rc != "[Wallpaper]\n" + choice or "stained-glass" in rc:
            raise SystemExit("the wallpaper choice was wrong")
        if (root / "etc/xdg/wasd-wallpaperrc").read_text(encoding="utf-8") != rc:
            raise SystemExit("the system wallpaper choice differs")
        if (root / "etc/skel/.config/wasd-wallpaperrc").read_text(encoding="utf-8") != rc:
            raise SystemExit("the new-account wallpaper choice differs")
        if (home / ".local/share/plasma/shells").exists():
            raise SystemExit("a desktop shell was written over the system one")
        if (root / "etc/skel/.local/share/plasma/shells").exists():
            raise SystemExit("a desktop shell was written for new accounts")
        desktop_script = (
            Path(__file__).resolve().parents[1]
            / "system_files/usr/share/plasma/shells/org.kde.plasma.desktop/contents/updates/zz-wasd-wallpaper-screen.js"
        ).read_text(encoding="utf-8")
        if "wasd-wallpaperrc" not in desktop_script or "ConfigFile" not in desktop_script:
            raise SystemExit("the desktop script does not read the wallpaper choice")
        if "stained-glass.jpg" not in desktop_script:
            raise SystemExit("the desktop script lost the default picture")
        if "desktopForScreen" not in desktop_script or "desktops()" in desktop_script:
            raise SystemExit("the desktop script still walks the empty desktop list")
        if "shells/org.kde.plasma.desktop" in inspect.getsource(apply_wallpaper_script):
            raise SystemExit("the wallpaper choice is written as a desktop shell")
        png = root / "etc/wasd/loading-background.png"
        if png.read_bytes() != b"\x89PNG\r\n\x1a\nwasd":
            raise SystemExit("the loading picture was not copied")
        if (root / "etc/wasd/loading-name").read_text(encoding="utf-8") != "stained-glass.png\n":
            raise SystemExit("the loading picture name was not saved")
        if (root / "etc/wasd/loading-rebuilt").exists():
            raise SystemExit("a temp root rebuilt the startup picture")
        blue_dir = root / "usr/share/plasma/look-and-feel/org.magpie.exblue.desktop/contents"
        blue_dir.mkdir(parents=True)
        (blue_dir / "defaults").write_text("[kdeglobals][KDE]\nwidgetStyle=Breeze\n", encoding="utf-8")
        blue = look_from(
            {
                "loading": "stained-glass.png",
                "login": "throne.png",
                "theme": "Expose Blue",
                "wallpaper": "camp.png",
            }
        )
        apply_look(root, home, "alex", blue)
        blue_text = (home / ".config/kdeglobals").read_text(encoding="utf-8")
        if "widgetStyle=Breeze" not in blue_text:
            raise SystemExit("Expose Blue was forced onto Kvantum")
        if "LookAndFeelPackage=org.magpie.exblue.desktop" not in blue_text:
            raise SystemExit("Expose Blue was not selected")
        if (home / ".config/wasd-wallpaperrc").read_text(encoding="utf-8") != rc:
            raise SystemExit("a second theme replaced the wallpaper choice")
        if (home / ".local/share/plasma/shells").exists() or (root / "etc/skel/.local/share/plasma/shells").exists():
            raise SystemExit("a second theme wrote a desktop shell")
        for bad in (
            {"loading": "..", "login": "throne.png", "theme": "Sweet KDE", "wallpaper": "camp.png"},
            {"loading": "stained-glass.png", "login": "throne.png", "theme": "No Such Theme", "wallpaper": "camp.png"},
            {"loading": "stained-glass.png"},
        ):
            try:
                look_from(bad)
            except LookError:
                pass
            else:
                raise SystemExit(f"a bad look was accepted {bad}")
        if look_from({"password": False}) is not None:
            raise SystemExit("a choice file without a look was treated as one")
    env = session_values(
        1000,
        {"bus", "wayland-0"},
        {
            "WAYLAND_DISPLAY": "wayland-0",
            "DISPLAY": ":0",
            "XAUTHORITY": "/run/user/1000/.Xauthority",
            "XDG_CURRENT_DESKTOP": "KDE",
            "SECRET": "nope",
        },
    )
    wall = session_command("alex", env, ["/usr/libexec/wasd-apply-wallpaper", "/usr/share/wallpapers/wasd/camp.png"])
    if wall[:5] != ["runuser", "-u", "alex", "--", "env"]:
        raise SystemExit(f"the session command was {wall[:5]}")
    if "XDG_RUNTIME_DIR=/run/user/1000" not in wall:
        raise SystemExit("the wallpaper command had no runtime dir")
    if "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus" not in wall:
        raise SystemExit("the wallpaper command had no session bus")
    if "WAYLAND_DISPLAY=wayland-0" not in wall or "DISPLAY=:0" not in wall:
        raise SystemExit("the wallpaper command had no display")
    if "XAUTHORITY=/run/user/1000/.Xauthority" not in wall or "XDG_CURRENT_DESKTOP=KDE" not in wall:
        raise SystemExit("the wallpaper command dropped the session")
    if any("SECRET" in item or "nope" in item for item in wall):
        raise SystemExit("the session command kept another variable")
    if wall[-2:] != ["/usr/libexec/wasd-apply-wallpaper", "/usr/share/wallpapers/wasd/camp.png"]:
        raise SystemExit("the wallpaper tool was not the command")
    theme = session_command("alex", env, ["lookandfeeltool", "--apply", "com.github.yeyushengfan258.We10XOS-dark"])
    if theme[-2:] != ["--apply", "com.github.yeyushengfan258.We10XOS-dark"]:
        raise SystemExit("the theme command was wrong")
    if "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus" not in theme:
        raise SystemExit("the theme command had no session bus")
    try:
        bare = session_values(1000, set(), {})
    except LookError as exc:
        if str(exc) != "The wallpaper did not change.":
            raise SystemExit(f"a missing bus said {exc}") from exc
    else:
        raise SystemExit(f"a missing session bus was accepted: {bare}")
    try:
        session_command("root", env, ["/usr/libexec/wasd-apply-wallpaper", "x"])
    except LookError:
        pass
    else:
        raise SystemExit("root was given the session")
    rejected = session_values(1000, {"bus"}, {"DISPLAY": "not-a-display", "XAUTHORITY": "/etc/shadow"})
    if "DISPLAY" in rejected or "XAUTHORITY" in rejected:
        raise SystemExit(f"a bad session value was kept: {rejected}")
    body = inspect.getsource(run_session)
    if "live_session_env" not in body or "session_command" not in body or "returncode" not in body:
        raise SystemExit("the desktop tools do not use the session bus")
    if look_sentence("The wallpaper did not change.\n") != "The wallpaper did not change.":
        raise SystemExit("the wallpaper sentence was replaced")
    if look_sentence("traceback") != "The desktop was not set.":
        raise SystemExit("an unknown look failure was shown")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = root / "home/alex"
        home.mkdir(parents=True)
        for folder, name in (
            ("usr/share/wasd/loading", "stained-glass.png"),
            ("usr/share/wasd/loading", "camp.png"),
            ("usr/share/wasd/login", "throne.png"),
            ("usr/share/wallpapers/wasd", "camp.png"),
            ("usr/share/wallpapers/wasd", "quantum.jpeg"),
        ):
            path = root / folder
            path.mkdir(parents=True, exist_ok=True)
            (path / name).write_bytes(b"picture")
        (root / "usr/share/wasd/loading/link.png").symlink_to(root / "etc")
        config = home / ".config"
        config.mkdir()
        (config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(
            "[Containments][1][Wallpaper][org.kde.image][General]\n"
            "Image=file:///usr/share/wallpapers/wasd/quantum.jpeg\n"
            "[Other]\n"
            "Image=file:///usr/share/wallpapers/wasd/camp.png\n"
            "Image=file:///etc/passwd\n",
            encoding="utf-8",
        )
        (config / "kscreenlockerrc").write_text(
            "[Greeter][Wallpaper][org.kde.image][General]\n"
            "Image=file:///usr/share/wasd/login/throne.png\n",
            encoding="utf-8",
        )
        (config / "wasd-wallpaperrc").write_text(
            "[Wallpaper]\nImage=file:///usr/share/wallpapers/wasd/camp.png\n",
            encoding="utf-8",
        )
        wasd = root / "etc/wasd"
        wasd.mkdir(parents=True)
        (wasd / "loading-name").write_text("stained-glass.png\n", encoding="utf-8")
        (wasd / "choices.json").write_text(
            json.dumps(
                {
                    "loading": "camp.png",
                    "login": "camp.png",
                    "wallpaper": "camp.png",
                    "password": "secret",
                }
            ),
            encoding="utf-8",
        )
        found = current_choices(root, home)
        if found != {
            "loading": "stained-glass.png",
            "login": "throne.png",
            "wallpaper": "quantum.jpeg",
        }:
            raise SystemExit(f"the open choices were {found}")
        if "secret" in json.dumps(found):
            raise SystemExit("a saved secret was shown")
        (wasd / "loading-name").write_text("link.png\n", encoding="utf-8")
        if current_choices(root, home)["loading"] != "camp.png":
            raise SystemExit("a linked loading picture was accepted")
        (wasd / "loading-name").write_text("../throne.png\n", encoding="utf-8")
        if current_choices(root, home)["loading"] != "camp.png":
            raise SystemExit("a loading path was accepted")
        (wasd / "loading-name").unlink()
        if current_choices(root, home)["loading"] != "camp.png":
            raise SystemExit("the saved loading picture was ignored")
        (config / "plasma-org.kde.plasma.desktop-appletsrc").unlink()
        if current_choices(root, home)["wallpaper"] != "camp.png":
            raise SystemExit("the saved wallpaper was ignored")
    look_qml = Path(__file__).resolve().parent / "Look.qml"
    window = look_qml.read_text(encoding="utf-8")
    if 'source: "ChosenProbe.qml"' not in window or "chosenProbe.active = true" not in window:
        raise SystemExit("WASD Look does not open on the current pictures")
    installed = (Path(__file__).resolve().parents[1] / "build_files" / "build.sh").read_text(encoding="utf-8")
    if "ChosenProbe.qml" not in installed:
        raise SystemExit("the image does not install the current-picture probe")
    page = (Path(__file__).resolve().parent / "LookPage.qml").read_text(encoding="utf-8")
    if "themeChoice" in page or 'text: "Theme"' in page:
        raise SystemExit("the installer still offers a theme")
    installer = (Path(__file__).resolve().parent / "Main.qml").read_text(encoding="utf-8")
    if 'themeChoice: "We10XOS-dark"' not in installer or "Sweet KDE" in installer:
        raise SystemExit("the installer did not keep We10XOS-dark")
    if "themeChoice" in window:
        raise SystemExit("WASD Look still keeps a theme choice")
    host_qml = (Path(__file__).resolve().parent / "ApplyHost.qml").read_text(encoding="utf-8")
    if "writeSystem" not in host_qml or 'host.finished("The wallpaper is changed.", true)' not in host_qml:
        raise SystemExit("a wallpaper change still waits on the login helper")
    if "Shutdown uses the loading picture now." not in host_qml:
        raise SystemExit("WASD Look does not say that shutdown uses the picture")
    if "/usr/libexec/wasd-apply-wallpaper" not in host_qml or "plasma-apply-wallpaperimage" in host_qml:
        raise SystemExit("WASD Look still uses the Plasma wallpaper tool")
    if "needsSystem" not in window:
        raise SystemExit("WASD Look does not skip the login helper for a wallpaper")
    if "host.loadingDirty = true" not in page or "host.loginDirty = true" not in page:
        raise SystemExit("a login or loading change is not sent to the helper")
    if "Shutdown uses this picture when you apply it." not in page:
        raise SystemExit("WASD Look does not say when shutdown changes")
    if "show_shutdown_picture" not in inspect.getsource(apply_look):
        raise SystemExit("the chosen picture is not used while shutting down")
    theme = Path(__file__).resolve().parents[1] / "system_files/usr/share/plymouth/themes/wasd/background.png"
    mount_unit = (
        Path(__file__).resolve().parents[1]
        / "system_files/usr/lib/systemd/system"
        / SHUTDOWN_MOUNT
    )
    mount_text = mount_unit.read_text(encoding="utf-8")
    if (
        "What=/etc/wasd/loading-background.png\n" not in mount_text
        or "Where=/usr/share/plymouth/themes/wasd/background.png\n" not in mount_text
        or "Options=bind\n" not in mount_text
        or "DefaultDependencies=no\n" not in mount_text
        or "plymouth-reboot.service" not in mount_text
        or "ConditionPathExists=/etc/wasd/loading-background.png\n" not in mount_text
        or "ConditionPathIsSymbolicLink=!/etc/wasd/loading-background.png\n" not in mount_text
    ):
        raise SystemExit("shutdown still uses the picture shipped in the image")
    wants = mount_unit.parent / "local-fs.target.wants" / SHUTDOWN_MOUNT
    if not wants.is_symlink() or os.readlink(wants) != f"../{SHUTDOWN_MOUNT}":
        raise SystemExit("the shutdown picture is not mounted at boot")
    for mode in ("reboot", "poweroff", "halt"):
        drop = mount_unit.parent / f"plymouth-{mode}.service.d" / "wasd-loading.conf"
        drop_text = drop.read_text(encoding="utf-8")
        if SHUTDOWN_MOUNT not in drop_text or "Before=umount.target\n" not in drop_text:
            raise SystemExit(f"shutdown {mode} can unmount the chosen picture first")
    if not theme.is_file() or theme.is_symlink() or theme.stat().st_size == 0:
        raise SystemExit("the shipped loading picture is missing")
    with tempfile.TemporaryDirectory() as tmp:
        picture = Path(tmp) / "loading-background.png"
        picture.write_bytes(b"png")
        if not shutdown_picture_ready(picture):
            raise SystemExit("the chosen picture was refused")
        link = Path(tmp) / "linked.png"
        link.symlink_to(picture)
        if shutdown_picture_ready(link) or shutdown_picture_ready(Path(tmp) / "missing.png"):
            raise SystemExit("a linked loading picture was accepted")
        empty = Path(tmp) / "empty.png"
        empty.write_bytes(b"")
        if shutdown_picture_ready(empty):
            raise SystemExit("an empty loading picture was accepted")
    helper = Path(__file__).resolve().parent / "wallpaper.py"
    checked = subprocess.run([sys.executable, str(helper), "--self-check"])
    if checked.returncode != 0:
        raise SystemExit("the wallpaper tool failed its check")
    _self_check_links(defaults)
    print("look self-check ok")


def _self_check_links(defaults):
    """A link in the home or the root is refused, and its target is unchanged."""
    look = look_from(
        {
            "loading": "stained-glass.png",
            "login": "throne.png",
            "theme": "Sweet KDE",
            "wallpaper": "camp.png",
        }
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "root"
        _sample_root(root, "Sweet", defaults)
        secret = Path(tmp) / "shadow"
        secret.write_text("root:hash\n", encoding="utf-8")
        os.chmod(secret, 0o600)
        home = root / "home/alex"
        (home / ".config").mkdir(parents=True)
        (home / ".config/kscreenlockerrc").symlink_to(secret)
        try:
            apply_look(root, home, "alex", look)
        except LookError:
            pass
        else:
            raise SystemExit("a linked kscreenlockerrc was written")
        if secret.read_text(encoding="utf-8") != "root:hash\n" or (secret.stat().st_mode & 0o777) != 0o600:
            raise SystemExit("a link target was changed")
        outside = Path(tmp) / "outside"
        outside.mkdir()
        root2 = Path(tmp) / "root2"
        _sample_root(root2, "Sweet", defaults)
        (root2 / "etc").mkdir(exist_ok=True)
        (root2 / "etc/xdg").symlink_to(outside)
        try:
            apply_look(root2, root2 / "home/alex", "alex", look)
        except LookError:
            pass
        else:
            raise SystemExit("a linked /etc/xdg was written")
        if any(outside.iterdir()):
            raise SystemExit("a file was written through a linked folder")
    saved = os.environ.get("PKEXEC_UID")
    os.environ["PKEXEC_UID"] = "0"
    try:
        if main(["--choices", "/tmp/c.json", "--user", "alex"]) == 0:
            raise SystemExit("root through pkexec applied a look")
        os.environ["PKEXEC_UID"] = str(os.getuid() or 65534)
        for argv in (
            ["--root", "/tmp", "--choices", str(CHOICES_FILE)],
            ["--home", "/tmp", "--choices", str(CHOICES_FILE)],
            ["--choices", "/tmp/c.json"],
            ["--user", "someone-else", "--choices", str(CHOICES_FILE)],
        ):
            if main(argv) == 0:
                raise SystemExit("pkexec accepted " + " ".join(argv))
    finally:
        if saved is None:
            os.environ.pop("PKEXEC_UID", None)
        else:
            os.environ["PKEXEC_UID"] = saved


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
