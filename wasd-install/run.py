#!/usr/bin/env python3
"""Open WASD Install.

The window is Qt 6 QML. This launcher is how it runs on a machine whose
qml command is not wired to Qt 6. The erase button writes a choice file.
On this preview it does not partition, format, or erase a disk.
"""

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from disks import default_disk, live_payload, parse_disks

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def _shown(item):
    while item is not None:
        if item.property("visible") is False:
            return False
        item = item.parent()
    return True
FIXTURE = {
    "blockdevices": [
        {
            "name": "nvme0n1",
            "type": "disk",
            "size": "1.8T",
            "model": "Samsung SSD 990 PRO",
            "children": [
                {"name": "nvme0n1p1", "fstype": "vfat", "label": "EFI"},
                {"name": "nvme0n1p2", "fstype": "BitLocker"},
            ],
        },
        {
            "name": "nvme1n1",
            "type": "disk",
            "size": "931.5G",
            "model": "WD_BLACK SN850X",
            "children": [{"name": "nvme1n1p1", "fstype": "ext4", "label": "fedora"}],
        },
        {
            "name": "sda",
            "type": "disk",
            "size": "4T",
            "model": "Empty Shelf",
            "children": [],
        },
        {"name": "loop0", "type": "loop", "size": "1G"},
        {"name": "sr0", "type": "rom", "size": "2G"},
    ]
}

ICON_ORDER = [
    "knight.jpg",
    "superhero-female.jpg",
    "pilot.jpg",
    "fox.jpg",
    "wizard.jpg",
    "soldier.jpg",
    "gunslinger.jpg",
    "archer.jpg",
    "wolf-brawler.jpg",
    "superhero.jpg",
]
LOADING_ORDER = [
    "stained-glass.jpg",
    "keysketch.jpg",
    "throne.jpg",
    "space.jpg",
    "cell-shaded.jpg",
    "crystal-energy-veins.jpg",
    "ornate-golden-vine-and-leaf.jpg",
    "steampunk-glowing-green-vines.jpg",
    "torn-paper.jpg",
    "zerog.jpg",
]
LOGIN_ORDER = ["throne.jpg", "camp.png"]
WALL_ORDER = ["stained-glass.jpg"]
def ordered(folder, preferred, skip=()):
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    found = []
    for path in Path(folder).iterdir():
        if path.name in skip or not path.is_file():
            continue
        if path.suffix.lower() not in exts:
            continue
        found.append(path.name)
    rank = {name: index for index, name in enumerate(preferred)}
    return sorted(found, key=lambda name: (rank.get(name, 1000), name.lower()))


def wasd_hardcore():
    """True only for the hardcore image. A check can set WASD_CHANNEL."""
    channel = os.environ.get("WASD_CHANNEL", "").strip()
    if channel == "hardcore":
        return True
    if channel == "normal":
        return False
    path = Path(os.environ.get("WASD_CHANNEL_FILE", "/usr/share/wasd/channel"))
    try:
        if path.is_symlink() or not path.is_file():
            return False
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    return text.strip() == "hardcore"


def file_lists():
    return {
        "icons": ordered(REPO / "wasd-icons", ICON_ORDER, skip={"wasd-logo.png"}),
        "loading": ordered(REPO / "wasd-loading-screens", LOADING_ORDER),
        "login": ordered(REPO / "wasd-login-screens", LOGIN_ORDER),
        "wallpapers": ordered(REPO / "wasd-wallpapers", WALL_ORDER),
    }


def search_flathub(query):
    query = query.strip()
    if len(query) < 2:
        return []
    req = urllib.request.Request(
        "https://flathub.org/api/v2/search",
        data=json.dumps({"query": query}).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "wasd-install"},
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as res:
            data = json.load(res)
    except Exception:
        return []
    found = []
    for hit in data.get("hits") or []:
        if hit.get("type") != "desktop-application":
            continue
        app_id = hit.get("app_id") or ""
        name = hit.get("name") or app_id
        if not app_id or not name:
            continue
        found.append({"name": name, "id": app_id})
        if len(found) >= 12:
            break
    return found


def check_parser():
    disks = parse_disks(FIXTURE)
    names = [disk["name"] for disk in disks]
    if names != ["Samsung SSD 990 PRO", "WD BLACK SN850X", "Empty Shelf"]:
        raise SystemExit(f"disk names {names}")
    if [disk["device"] for disk in disks] != ["nvme0n1", "nvme1n1", "sda"]:
        raise SystemExit(f"disk devices {[disk['device'] for disk in disks]}")
    if not (disks[0]["windows"] and disks[0]["occupied"]):
        raise SystemExit("bitlocker disk was not marked Windows")
    if disks[1]["windows"] or not disks[1]["occupied"]:
        raise SystemExit("linux disk was classified wrong")
    if disks[2]["occupied"] or disks[2]["windows"]:
        raise SystemExit("empty disk was classified wrong")
    if default_disk(disks) != 2:
        raise SystemExit("default disk was not the empty one")
    if any(disk["games"] for disk in disks) or disks[0]["part"] or disks[0]["uuid"]:
        raise SystemExit(f"windows disk looked like a games drive {disks[0]}")
    if disks[1]["part"] != "nvme1n1p1" or disks[1]["fstype"] != "ext4":
        raise SystemExit(f"linux disk kept no partition {disks[1]}")
    if disks[2]["part"] or disks[2]["fstype"]:
        raise SystemExit(f"empty disk kept a partition {disks[2]}")


def qml_app(save_path, shot_dir, live):
    if shot_dir:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        os.environ.setdefault("QSG_RHI_BACKEND", "sw")
    from PySide6.QtCore import QEventLoop, QMetaObject, QObject, Qt, QTimer, QUrl, Q_ARG, Signal, Slot
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    import shiboken6

    class Bridge(QObject):
        found = Signal(str)

        def __init__(self, path):
            super().__init__()
            self.path = Path(path)

        @Slot(str)
        def save(self, text):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text)
            os.chmod(self.path, 0o600)

        @Slot(str)
        def search(self, query):
            self.found.emit(json.dumps(search_flathub(query)))

    app = QGuiApplication(sys.argv)
    bridge = Bridge(save_path)
    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda warning: print("\n".join(item.toString() for item in warning) if isinstance(warning, list) else warning, file=sys.stderr))
    context = engine.rootContext()
    context.setContextProperty("WasdRepo", str(REPO))
    context.setContextProperty("WasdFilesJson", json.dumps(file_lists()))
    context.setContextProperty("WasdHardcore", wasd_hardcore())
    context.setContextProperty("WasdBridge", bridge)
    engine.load(QUrl.fromLocalFile(str(HERE / "Main.qml")))
    if not engine.rootObjects():
        raise SystemExit("WASD Install failed to open")
    window = engine.rootObjects()[0]
    quick = shiboken6.wrapInstance(shiboken6.getCppPointer(window)[0], QQuickWindow)

    def pump(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def grab(path):
        app.processEvents()
        pump(400)
        image = quick.grabWindow()
        if image.isNull() or image.width() < 100:
            raise SystemExit(f"could not capture {path}")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if not image.save(str(path)):
            raise SystemExit(f"could not write {path}")

    if live:
        window.applyLive(json.dumps(live_payload()))
    window.show()
    pump(300)

    if shot_dir:
        shot = Path(shot_dir)
        quick.requestActivate()
        app.processEvents()
        opened_name = quick.findChild(QQuickItem, "userNameField")
        if opened_name is None or opened_name.property("activeFocus") is not True:
            focused = None if opened_name is None else opened_name.property("activeFocus")
            raise SystemExit(f"username field did not take focus: {focused}")
        if window.property("hostname") != "wasd":
            raise SystemExit("hostname did not start as wasd")
        if window.property("userName") not in ("", None):
            raise SystemExit("username did not start empty")
        if window.property("setPassword"):
            raise SystemExit("password checkbox did not start off")
        pages = [
            ("user", {"page": 0}),
            ("look", {"page": 1, "lookOpen": ""}),
            ("look-open", {"page": 1, "lookOpen": "loading"}),
            ("apps", {"page": 2, "appsOpen": "general"}),
            ("games", {"page": 2, "appsOpen": "games"}),
            ("emulators", {"page": 2, "appsOpen": "emulators"}),
            ("launchers", {"page": 2, "appsOpen": "launchers"}),
            ("agents", {"page": 2, "appsOpen": "agents"}),
            ("system", {"page": 3, "networkOpen": False}),
            ("displays", {"page": 4}),
            ("disk", {"page": 5}),
        ]
        for name, props in pages:
            for key, value in props.items():
                window.setProperty(key, value)
            if name == "user":
                window.setProperty("userName", "rowge")
                name_field = quick.findChild(QQuickItem, "userNameField")
                if name_field is None:
                    raise SystemExit("username field is missing")
                name_field.setProperty("text", "rowge")
                expected_lines = {
                    "passwordCheckedLine": "CHECKING this means you will have to type your password sometimes.",
                    "passwordOpenLine": "NOT checking this means hitting enter instead of typing a password AND",
                    "passwordAccessLine": "anyone with physical access to this computer is YOU",
                }
                for object_name, expected in expected_lines.items():
                    item = quick.findChild(QQuickItem, object_name)
                    if item is None or item.property("text") != expected:
                        actual = None if item is None else item.property("text")
                        raise SystemExit(f"{object_name} was {actual}")
                grab(shot / f"{name}.png")
                window.setProperty("userName", "alex")
                continue
            grab(shot / f"{name}.png")
        window.setProperty("page", 5)
        window.setProperty("gamesOpen", False)
        pump(50)
        games_head = quick.findChild(QQuickItem, "gamesDrive")
        if games_head is None or games_head.property("text") != "/games":
            raise SystemExit(f"/games is missing from Disk: {None if games_head is None else games_head.property('text')}")
        if quick.findChild(QQuickItem, "gamesPartition") is not None:
            raise SystemExit("the /games checkbox is still on the page")
        if window.property("gamesMode") != "split" or int(window.property("gamesDiskIndex")) != -1:
            raise SystemExit(f"the sample drive was not split: {window.property('gamesMode')}")
        if window.property("showEraseButton") is not True:
            raise SystemExit("the install button was hidden")
        if window.property("eraseLabel") != "Install WASD":
            raise SystemExit(f"the install button was {window.property('eraseLabel')}")
        choose = quick.findChild(QQuickItem, "chooseGamesButton")
        choose_label = quick.findChild(QQuickItem, "chooseGamesLabel")
        if not _shown(choose) or choose_label is None or choose_label.property("text") != "Choose drives":
            actual = None if choose_label is None else choose_label.property("text")
            raise SystemExit(f"Choose drives was {actual}")
        if not QMetaObject.invokeMethod(window, "chooseDrives"):
            raise SystemExit("chooseDrives did not run")
        pump(50)
        if window.property("gamesMode") != "split" or int(window.property("diskIndex")) != 0:
            raise SystemExit("Choose drives changed the suggested drives")

        def open_order():
            if not QMetaObject.invokeMethod(window, "installOrConfirm"):
                raise SystemExit("installOrConfirm did not run")
            pump(50)
            if int(window.property("confirmStep") or 0) != 1:
                raise SystemExit("the install order did not open")
            if window.confirmTitle() != "Install WASD":
                raise SystemExit(f"the install title was {window.confirmTitle()}")
            return str(window.confirmBody())

        def close_order():
            if not QMetaObject.invokeMethod(window, "confirmNo"):
                raise SystemExit("confirmNo did not close the order")
            pump(50)
            if int(window.property("confirmStep") or 0) != 0 or window.property("orderRead") is not False:
                raise SystemExit("the install order stayed open")

        split_order = open_order()
        os_gb = int(window.property("osGb") or 0)
        games_gb = int(window.property("gamesGb") or 0)
        expected_split = (
            f"Samsung 990 2TB will be wiped. WASD uses the first {os_gb} GB. "
            f"The rest, {games_gb} GB, is wiped and used for /games."
        )
        if split_order != expected_split:
            raise SystemExit(f"the split order was {split_order}")
        order_box = quick.findChild(QQuickItem, "orderReadBox")
        order_label = quick.findChild(QQuickItem, "orderReadLabel")
        order_yes = quick.findChild(QQuickItem, "confirmYes")
        if not _shown(order_box) or order_label is None or order_label.property("text") != "I read the order":
            raise SystemExit("I read the order is missing")
        if window.property("orderRead") is not False or order_yes is None or order_yes.property("enabled") is not False:
            raise SystemExit("Yes was available before the order was read")
        if not QMetaObject.invokeMethod(window, "confirmYes"):
            raise SystemExit("confirmYes did not run")
        pump(50)
        if int(window.property("confirmStep") or 0) != 1:
            raise SystemExit("Yes continued before the order was read")
        window.setProperty("orderRead", True)
        pump(50)
        if order_yes.property("enabled") is not True:
            raise SystemExit("Yes stayed off after the order was read")
        grab(shot / "disk-order.png")
        close_order()
        slider = quick.findChild(QQuickItem, "osGbBox")
        if slider is None or not _shown(slider):
            raise SystemExit("the slider stayed hidden on the split drive")
        disk_scroll = quick.findChild(QQuickItem, "diskScroll")
        if disk_scroll is None:
            raise SystemExit("the disk page does not scroll")
        disk_scroll.setProperty("contentY", max(0, games_head.property("y") - 12))
        grab(shot / "disk-games-split.png")
        if not QMetaObject.invokeMethod(window, "pickGamesDrive", Qt.ConnectionType.DirectConnection, Q_ARG("QVariant", 1)):
            raise SystemExit("pickGamesDrive did not run")
        pump(50)
        if int(window.property("confirmStep") or 0) != 0 or window.property("gamesMode") != "split":
            raise SystemExit("a locked Windows drive opened a choice")
        if not QMetaObject.invokeMethod(window, "clearGames"):
            raise SystemExit("clearGames did not run")
        pump(50)
        if window.property("gamesMode") != "off":
            raise SystemExit("games choice stayed on")
        disk_scroll.setProperty("contentY", max(0, games_head.property("y") - 12))
        grab(shot / "disk-games.png")
        if not QMetaObject.invokeMethod(
            window,
            "beginConfirm",
            Qt.ConnectionType.DirectConnection,
            Q_ARG("QVariant", "gamesWipe"),
            Q_ARG("QVariant", 1),
            Q_ARG("QVariant", False),
        ):
            raise SystemExit("beginConfirm did not run")
        pump(50)
        if int(window.property("confirmStep") or 0) != 1:
            raise SystemExit("the wipe question did not open")
        if "Windows is on this drive." not in str(window.confirmTitle()):
            raise SystemExit(f"windows question was {window.confirmTitle()}")
        if _shown(quick.findChild(QQuickItem, "orderReadBox")):
            raise SystemExit("the games question asked for the install order")
        if not QMetaObject.invokeMethod(window, "confirmNo"):
            raise SystemExit("confirmNo did not run")
        pump(50)
        if int(window.property("confirmStep") or 0) != 0 or window.property("gamesMode") != "off":
            raise SystemExit("no did not cancel the wipe")
        if not QMetaObject.invokeMethod(
            window,
            "beginConfirm",
            Qt.ConnectionType.DirectConnection,
            Q_ARG("QVariant", "gamesWipe"),
            Q_ARG("QVariant", 1),
            Q_ARG("QVariant", False),
        ):
            raise SystemExit("beginConfirm did not run again")
        if not QMetaObject.invokeMethod(window, "confirmYes"):
            raise SystemExit("the yes click did not run")
        pump(50)
        if window.property("gamesMode") != "format" or int(window.property("gamesDiskIndex") or -1) != 1:
            raise SystemExit(f"windows drive was not accepted for games: {window.property('gamesMode')}")
        if window.property("gamesConfirmed") is not True:
            raise SystemExit("the games wipe was not confirmed")
        two_drive = quick.findChild(QQuickItem, "eraseButtonLabel")
        if two_drive is None or two_drive.property("text") != "Install WASD":
            actual = None if two_drive is None else two_drive.property("text")
            raise SystemExit(f"the two-drive wipe button was {actual}")
        format_order = open_order()
        expected_format = (
            "Samsung 990 2TB will be wiped and used for WASD. "
            "WD Black 1TB will be wiped and used for /games. Windows is on it."
        )
        if format_order != expected_format:
            raise SystemExit(f"the format order was {format_order}")
        close_order()
        window.setProperty("gamesMode", "keep")
        pump(50)
        if two_drive.property("text") != "Install WASD":
            raise SystemExit(f"the two-drive keep button was {two_drive.property('text')}")
        keep_order = open_order()
        expected_keep = (
            "Samsung 990 2TB will be wiped and used for WASD. "
            "WD Black 1TB will be used for /games. It will not be wiped, and the files stay. "
            "Windows is on it."
        )
        if keep_order != expected_keep:
            raise SystemExit(f"the keep order was {keep_order}")
        close_order()
        window.setProperty("confirmAction", "gamesKeep")
        window.setProperty("confirmIndex", 1)
        if window.confirmBody() != "WASD will use this drive and will NOT wipe it. Are you sure?":
            raise SystemExit(f"the keep question was {window.confirmBody()}")
        window.setProperty("confirmAction", "")
        window.setProperty("gamesMode", "format")
        if int(window.property("diskIndex")) != 0:
            raise SystemExit(f"choosing /games cleared the WASD drive: {window.property('diskIndex')}")
        if not QMetaObject.invokeMethod(window, "clearGames"):
            raise SystemExit("clearGames did not run after the questions")
        window.setProperty("diskIndex", 0)
        window.setProperty("gamesOpen", False)
        disk_scroll.setProperty("contentY", 0)
        window.setProperty("page", 2)
        window.setProperty("appsOpen", "agents")
        pump(50)
        scroll = quick.findChild(QQuickItem, "pageScroll")
        if scroll is not None:
            height = scroll.property("height") or 0
            content = scroll.property("contentHeight") or 0
            scroll.setProperty("contentY", max(0, content - height))
            grab(shot / "agents-end.png")
        window.saveChoices()
        pump(100)
        text = Path(save_path).read_text()
        data = json.loads(text)
        if data["hostname"] != "wasd" or data["user"] != "alex" or data["password"] is not False:
            raise SystemExit(f"unexpected choices {data}")
        saved_ids = [app.get("id") for app in data.get("apps") or []]
        expected_ids = [
            "com.discordapp.Discord", "im.riot.Riot", "com.heroicgameslauncher.hgl",
            "com.usebottles.bottles", "com.obsproject.Studio", "io.github.benjamimgois.goverlay",
            "com.github.wwmm.easyeffects", "org.freedesktop.Piper", "org.openrgb.OpenRGB",
            "io.github.ilya_zlobintsev.LACT", "org.kde.gwenview", "org.kde.okular",
            "org.kde.kcalc", "org.kde.haruna", "io.github.DenysMb.Kontainer",
            "com.github.tchx84.Flatseal", "com.github.Matoking.protontricks",
            "io.github.flattool.Warehouse", "com.vysp3r.ProtonPlus", "org.gnome.Firmware",
            "org.videolan.VLC", "org.gimp.GIMP", "com.bitwarden.desktop",
            "io.itch.itch", "com.play0ad.zeroad", "org.openttd.OpenTTD",
            "net.supertuxkart.SuperTuxKart", "org.luanti.luanti", "org.wesnoth.Wesnoth",
            "org.freeciv.sdl2", "org.libretro.RetroArch", "org.DolphinEmu.dolphin-emu",
            "net.pcsx2.PCSX2", "net.rpcs3.RPCS3",
        ]
        if "com.brave.Browser" in saved_ids or saved_ids != expected_ids:
            raise SystemExit(f"the app list was {saved_ids}")
        if data.get("login") != "throne.jpg":
            raise SystemExit(f"login default was {data.get('login')}")
        if data.get("avatar") != "knight.jpg":
            raise SystemExit(f"avatar default was {data.get('avatar')}")
        if data.get("theme") != "We10XOS-dark":
            raise SystemExit(f"theme was {data.get('theme')}")
        if data.get("device") != "":
            raise SystemExit(f"sample disk stored a device {data.get('device')}")
        if "not-stored" in text or "passwordAgain" in text or "passphrase" in text or "wpakey" in text:
            raise SystemExit("choice file kept a secret")
        if not str(window.property("networkStatus") or "").startswith("Connected."):
            raise SystemExit(f"network status was {window.property('networkStatus')}")
        window.setProperty("setPassword", True)
        window.setProperty("password", "not-stored")
        window.setProperty("passwordAgain", "not-stored")
        window.setProperty("page", 5)
        window.saveChoices()
        pump(100)
        secret_text = Path(save_path).read_text()
        if "not-stored" in secret_text:
            raise SystemExit("password was written to the choice file")
        secret = json.loads(secret_text)
        if secret["password"] is not True:
            raise SystemExit("password flag was not recorded")
        window.setProperty("page", 0)
        grab(shot / "user-checked.png")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run")
        pump(50)
        import base64

        encoded = window.property("encodedChoices") or ""
        try:
            raw = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise SystemExit(f"choices were not encoded: {exc}") from exc
        if b"not-stored" in raw:
            raise SystemExit("encoded choices kept a secret")
        coded = json.loads(raw)
        if coded.get("password") is not True or coded.get("device") != "":
            raise SystemExit(f"encoded choices {coded}")
        window.applyLive(json.dumps({
            "warnings": [],
            "blocked": False,
            "disks": [{
                "name": "Samsung 990",
                "size": "2 TB",
                "windows": False,
                "occupied": False,
                "device": "",
                "bytes": 2000000000000,
                "games": False,
            }],
        }))
        window.setProperty("gamesOpen", False)
        window.setProperty("page", 5)
        pump(50)
        if quick.findChild(QQuickItem, "gamesPartition") is not None:
            raise SystemExit("the /games checkbox showed on the only drive")
        configure = quick.findChild(QQuickItem, "configureGamesButton")
        one_part = quick.findChild(QQuickItem, "onePartitionButton")
        configure_label = quick.findChild(QQuickItem, "configureGamesLabel")
        one_label = quick.findChild(QQuickItem, "onePartitionLabel")
        if not _shown(configure) or configure_label is None or configure_label.property("text") != "Configure /games":
            raise SystemExit("Configure /games is missing")
        if not _shown(one_part) or one_label is None or one_label.property("text") != "Use one partition":
            raise SystemExit("Use one partition is missing")
        plan = quick.findChild(QQuickItem, "gamesPlan")
        if plan is None or not _shown(plan) or "will be split" not in str(plan.property("text")):
            actual = None if plan is None else plan.property("text")
            raise SystemExit(f"the plan was {actual}")
        if window.property("gamesMode") != "split" or window.property("gamesOpen") is not False:
            raise SystemExit(f"the only drive did not start split: {window.property('gamesMode')}")
        one_slider = quick.findChild(QQuickItem, "osGbBox")
        if one_slider is not None and _shown(one_slider):
            raise SystemExit("the slider showed before Configure /games")
        if not QMetaObject.invokeMethod(window, "configureGames"):
            raise SystemExit("configureGames did not run")
        pump(50)
        if window.property("gamesMode") != "split" or window.property("gamesOpen") is not True:
            raise SystemExit(f"the only drive did not open the slider: {window.property('gamesMode')}")
        if one_slider is None or not _shown(one_slider):
            raise SystemExit("the slider stayed hidden on the only drive")
        os_gb = int(window.property("osGb") or 0)
        games_gb = int(window.property("gamesGb") or 0)
        if os_gb < 64 or games_gb < 32:
            raise SystemExit(f"split sizes {os_gb} {games_gb}")
        if not QMetaObject.invokeMethod(window, "setOsGb", Qt.ConnectionType.DirectConnection, Q_ARG("QVariant", 200)):
            raise SystemExit("setOsGb did not run")
        pump(50)
        if int(window.property("osGb") or 0) != 200:
            raise SystemExit(f"the WASD size did not move: {window.property('osGb')}")
        if int(window.property("gamesGb") or 0) >= games_gb:
            raise SystemExit(f"the games size did not shrink: {window.property('gamesGb')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for games")
        pump(50)
        games_raw = base64.b64decode(window.property("encodedChoices") or "", validate=True)
        games_data = json.loads(games_raw)
        if games_data.get("games", {}).get("mode") != "split" or games_data["games"].get("osGb") != 200:
            raise SystemExit(f"games choice {games_data.get('games')}")
        if b"passphrase" in games_raw or b"wpakey" in games_raw:
            raise SystemExit("the games choice kept a secret")
        erase_label = quick.findChild(QQuickItem, "eraseButtonLabel")
        if erase_label is None or not _shown(erase_label) or erase_label.property("text") != "Install WASD":
            actual = None if erase_label is None else erase_label.property("text")
            raise SystemExit(f"the games install button was {actual}")
        one_order = open_order()
        one_games = int(window.property("gamesGb") or 0)
        expected_one = (
            "Samsung 990 2TB will be wiped. WASD uses the first 200 GB. "
            f"The rest, {one_games} GB, is wiped and used for /games."
        )
        if one_order != expected_one:
            raise SystemExit(f"the one-drive order was {one_order}")
        close_order()
        grab(shot / "disk-one.png")
        if not QMetaObject.invokeMethod(window, "configureGames"):
            raise SystemExit("Configure /games did not run again")
        pump(50)
        if window.property("gamesMode") != "split" or window.property("gamesOpen") is not True:
            raise SystemExit("Configure /games cleared the games partition")
        if not QMetaObject.invokeMethod(window, "useOnePartition"):
            raise SystemExit("useOnePartition did not run")
        pump(50)
        if window.property("gamesMode") != "off" or window.property("gamesOpen") is not False:
            raise SystemExit("Use one partition did not clear games")
        if window.property("eraseLabel") != "Install WASD":
            raise SystemExit(f"the whole-disk button was {window.property('eraseLabel')}")
        if not _shown(erase_label) or erase_label.property("text") != "Install WASD":
            raise SystemExit(f"the whole-disk button text was {erase_label.property('text')}")
        whole_order = open_order()
        if whole_order != "Samsung 990 2TB will be wiped and used for WASD.":
            raise SystemExit(f"the one-partition order was {whole_order}")
        close_order()
        if "one partition" not in str(plan.property("text")):
            raise SystemExit(f"the one-partition plan was {plan.property('text')}")
        if not QMetaObject.invokeMethod(window, "configureGames"):
            raise SystemExit("Configure /games did not restore the split")
        pump(50)
        if window.property("gamesMode") != "split" or window.property("gamesOpen") is not True:
            raise SystemExit("Configure /games did not restore the split")

        def live_rows(rows):
            window.applyLive(json.dumps({"warnings": [], "blocked": False, "disks": rows}))
            pump(50)

        live_rows([
            {"name": "Small", "device": "nvme0n1", "bytes": 1_000_000_000_000, "occupied": False, "solid": True},
            {"name": "Big", "device": "nvme1n1", "bytes": 4_000_000_000_000, "occupied": False, "solid": True},
        ])
        if int(window.property("diskIndex")) != 0 or int(window.property("gamesDiskIndex")) != 1 or window.property("gamesMode") != "format":
            raise SystemExit(
                f"the larger blank disk was not /games: {window.property('diskIndex')} {window.property('gamesDiskIndex')} {window.property('gamesMode')}"
            )
        if window.property("gamesConfirmed") is not False:
            raise SystemExit("an empty games drive asked for confirmation")
        live_rows([
            {"name": "HDD", "device": "sda", "bytes": 4_000_000_000_000, "occupied": False, "rotational": True, "solid": False},
            {"name": "NVMe", "device": "nvme0n1", "bytes": 1_000_000_000_000, "occupied": False, "solid": True},
        ])
        if int(window.property("diskIndex")) != 1 or window.property("gamesMode") != "split" or int(window.property("gamesDiskIndex")) != -1:
            raise SystemExit(
                f"a spinning disk was used for games: {window.property('diskIndex')} {window.property('gamesMode')}"
            )
        live_rows([
            {"name": "Blank", "device": "nvme0n1", "bytes": 1_000_000_000_000, "occupied": False, "solid": True},
            {
                "name": "Windows",
                "device": "nvme1n1",
                "bytes": 2_000_000_000_000,
                "windows": True,
                "occupied": True,
                "steam": True,
                "part": "nvme1n1p3",
                "fstype": "ntfs",
                "uuid": "abcdefab-1234-1234-1234-123456789abc",
                "libraries": ["Program Files (x86)/Steam"],
                "free": 20 * 1024 ** 3,
                "solid": True,
            },
        ])
        if window.property("gamesMode") != "keep" or int(window.property("diskIndex")) != 0 or int(window.property("gamesDiskIndex")) != 1:
            raise SystemExit(
                f"a Windows Steam library was not kept: {window.property('gamesMode')} {window.property('diskIndex')}"
            )
        if window.property("gamesConfirmed") is not True:
            raise SystemExit("the Windows library was not already confirmed")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for the Windows library")
        pump(50)
        library_raw = base64.b64decode(window.property("encodedChoices") or "", validate=True)
        library_data = json.loads(library_raw)
        if library_data.get("games", {}).get("libraries") != ["Program Files (x86)/Steam"]:
            raise SystemExit(f"the Windows library was not saved {library_data.get('games')}")
        library_order = open_order()
        expected_library = (
            "Blank will be wiped and used for WASD. "
            "Windows will be used for /games. It will not be wiped, and the files stay. "
            "Windows is on it."
        )
        if library_order != expected_library:
            raise SystemExit(f"the Windows library order was {library_order}")
        close_order()
        live_rows([
            {"name": "Blank", "device": "nvme0n1", "bytes": 1_000_000_000_000, "occupied": False, "solid": True},
            {
                "name": "Windows",
                "device": "nvme1n1",
                "bytes": 2_000_000_000_000,
                "windows": True,
                "occupied": True,
                "steam": True,
                "hibernated": True,
                "part": "nvme1n1p3",
                "fstype": "ntfs",
                "uuid": "abcdefab-1234-1234-1234-123456789abc",
                "libraries": ["Program Files (x86)/Steam"],
                "free": 400 * 1024 ** 3,
                "solid": True,
            },
        ])
        if window.property("gamesMode") != "split" or int(window.property("gamesDiskIndex")) != -1 or int(window.property("diskIndex")) != 0:
            raise SystemExit("a hibernated Windows drive was mounted")
        if not QMetaObject.invokeMethod(window, "pickGamesDrive", Qt.ConnectionType.DirectConnection, Q_ARG("QVariant", 1)):
            raise SystemExit("pickGamesDrive did not run for the hibernated drive")
        pump(50)
        if int(window.property("confirmStep") or 0) != 0:
            raise SystemExit("a hibernated Windows drive opened a choice")
        live_rows([
            {"name": "Blank", "device": "nvme0n1", "bytes": 1_000_000_000_000, "occupied": False, "solid": True},
            {
                "name": "Windows",
                "device": "nvme1n1",
                "bytes": 2_000_000_000_000,
                "windows": True,
                "occupied": True,
                "part": "nvme1n1p3",
                "fstype": "ntfs",
                "uuid": "abcdefab-1234-1234-1234-123456789abc",
                "free": 10 * 1024 ** 3,
                "solid": True,
            },
        ])
        if window.property("gamesMode") != "split" or int(window.property("diskIndex")) != 0 or int(window.property("gamesDiskIndex")) != -1:
            raise SystemExit("a full Windows drive without Steam was used")
        window.applyLive(json.dumps({"warnings": [], "blocked": False, "disks": parse_disks(FIXTURE)}))
        pump(50)
        snap = json.loads(window.diskSnapshot())
        if snap["index"] != 2 or snap["rows"][0]["windows"] is not True:
            raise SystemExit(f"live disk apply failed {snap}")
        if snap["rows"][0]["device"] != "nvme0n1" or snap["rows"][2]["device"] != "sda":
            raise SystemExit(f"live disk devices were not kept {snap}")
        if snap["rows"][0].get("games") or snap["rows"][1].get("games"):
            raise SystemExit(f"a fixture disk was marked for games {snap}")
        window.setProperty("page", 2)
        window.setProperty("appsOpen", "general")
        pump(50)
        hardcore = window.property("hardcore") is True
        if hardcore != wasd_hardcore():
            raise SystemExit(f"the channel flag was {window.property('hardcore')}")
        if window.property("appSummary") != "23 selected":
            raise SystemExit(f"a hardcore app started checked: {window.property('appSummary')}")
        apps_selected = "25 selected"
        if quick.findChild(QQuickItem, "selectAllApps") is None:
            raise SystemExit("Select All is missing from Apps")
        if quick.findChild(QQuickItem, "selectNoneApps") is None:
            raise SystemExit("Select None is missing from Apps")
        if not QMetaObject.invokeMethod(window, "selectNoneApps"):
            raise SystemExit("selectNoneApps did not run")
        pump(50)
        if window.property("appSummary") != "0 selected":
            raise SystemExit(f"apps were not cleared: {window.property('appSummary')}")
        if window.property("gameSummary") != "itch.io (DRM-free indie games), 0 A.D. (RTS), OpenTTD (transport sim), SuperTuxKart (kart racing), Luanti (voxel sandbox), Battle for Wesnoth (strategy), Freeciv (4X strategy)":
            raise SystemExit(f"clearing general cleared the games: {window.property('gameSummary')}")
        if window.property("emulatorSummary") != "None selected":
            raise SystemExit(f"emulators started checked: {window.property('emulatorSummary')}")
        grab(shot / "apps-none.png")
        if not QMetaObject.invokeMethod(window, "selectAllApps"):
            raise SystemExit("selectAllApps did not run")
        pump(50)
        if window.property("appSummary") != apps_selected:
            raise SystemExit(f"apps were not all selected: {window.property('appSummary')}")
        if window.property("launcherSummary") != "Spawn (AI-generated games), Game Jolt (indie games)":
            raise SystemExit(f"apps changed the launchers: {window.property('launcherSummary')}")
        grab(shot / "apps-all.png")
        if window.property("gameSummary") != "itch.io (DRM-free indie games), 0 A.D. (RTS), OpenTTD (transport sim), SuperTuxKart (kart racing), Luanti (voxel sandbox), Battle for Wesnoth (strategy), Freeciv (4X strategy)":
            raise SystemExit(f"games were not all selected: {window.property('gameSummary')}")
        if window.property("emulatorSummary") != "None selected":
            raise SystemExit(f"selecting apps selected the emulators: {window.property('emulatorSummary')}")
        window.setProperty("appsOpen", "games")
        pump(50)
        if quick.findChild(QQuickItem, "selectAllGames") is None:
            raise SystemExit("Select All is missing from Games")
        if quick.findChild(QQuickItem, "selectNoneGames") is None:
            raise SystemExit("Select None is missing from Games")
        if not QMetaObject.invokeMethod(window, "selectNoneGames"):
            raise SystemExit("selectNoneGames did not run")
        pump(50)
        if window.property("gameSummary") != "None selected":
            raise SystemExit(f"games were not cleared: {window.property('gameSummary')}")
        if window.property("appSummary") != apps_selected:
            raise SystemExit("clearing games changed the apps")
        if window.property("emulatorSummary") != "None selected":
            raise SystemExit("clearing games changed the emulators")
        grab(shot / "games-none.png")
        if not QMetaObject.invokeMethod(window, "selectAllGames"):
            raise SystemExit("selectAllGames did not run")
        pump(50)
        if window.property("gameSummary") != "itch.io (DRM-free indie games), 0 A.D. (RTS), OpenTTD (transport sim), SuperTuxKart (kart racing), Luanti (voxel sandbox), Battle for Wesnoth (strategy), Freeciv (4X strategy)":
            raise SystemExit(f"games were not all selected again: {window.property('gameSummary')}")
        grab(shot / "games-all.png")
        window.setProperty("appsOpen", "emulators")
        pump(50)
        if quick.findChild(QQuickItem, "selectAllEmulators") is None:
            raise SystemExit("Select All is missing from Emulators")
        if quick.findChild(QQuickItem, "selectNoneEmulators") is None:
            raise SystemExit("Select None is missing from Emulators")
        if not QMetaObject.invokeMethod(window, "selectNoneEmulators"):
            raise SystemExit("selectNoneEmulators did not run")
        pump(50)
        if window.property("emulatorSummary") != "None selected":
            raise SystemExit(f"emulators were not cleared: {window.property('emulatorSummary')}")
        if window.property("appSummary") != apps_selected:
            raise SystemExit("clearing emulators changed the apps")
        if window.property("gameSummary") != "itch.io (DRM-free indie games), 0 A.D. (RTS), OpenTTD (transport sim), SuperTuxKart (kart racing), Luanti (voxel sandbox), Battle for Wesnoth (strategy), Freeciv (4X strategy)":
            raise SystemExit("clearing emulators changed the games")
        grab(shot / "emulators-none.png")
        if not QMetaObject.invokeMethod(window, "selectAllEmulators"):
            raise SystemExit("selectAllEmulators did not run")
        pump(50)
        if window.property("emulatorSummary") != "RetroArch (multi-console), Dolphin (GameCube / Wii), PCSX2 (PS2), RPCS3 (PS3)":
            raise SystemExit(f"emulators were not all selected again: {window.property('emulatorSummary')}")
        grab(shot / "emulators-all.png")
        window.setProperty("appsOpen", "launchers")
        pump(50)
        if quick.findChild(QQuickItem, "selectAllLaunchers") is None:
            raise SystemExit("Select All is missing from Launchers")
        if quick.findChild(QQuickItem, "selectNoneLaunchers") is None:
            raise SystemExit("Select None is missing from Launchers")
        if not QMetaObject.invokeMethod(window, "selectNoneLaunchers"):
            raise SystemExit("selectNoneLaunchers did not run")
        pump(50)
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Battle.net")):
            raise SystemExit("toggleLauncher did not run")
        pump(50)
        if window.property("battleNetWarn") is not True:
            raise SystemExit("Battle.net did not open the warning")
        warn_body = quick.findChild(QQuickItem, "battleNetWarnBody")
        expected_warn = "Do not log in at the end of the Battle.net installation. Just close the window."
        if warn_body is None or warn_body.property("text") != expected_warn:
            raise SystemExit(f"Battle.net warning was {None if warn_body is None else warn_body.property('text')}")
        if quick.findChild(QQuickItem, "battleNetWarnOk") is None:
            raise SystemExit("the Battle.net warning has no OK")
        if not QMetaObject.invokeMethod(window, "dismissBattleNetWarn"):
            raise SystemExit("the Battle.net warning did not close")
        pump(50)
        if window.property("battleNetWarn") is not False:
            raise SystemExit("the Battle.net warning stayed open")
        if "Battle.net" not in (window.property("launcherSummary") or ""):
            raise SystemExit("closing the warning unchecked Battle.net")
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Battle.net")):
            raise SystemExit("toggleLauncher did not turn Battle.net off")
        pump(50)
        if window.property("battleNetWarn") is not False:
            raise SystemExit("turning Battle.net off opened the warning")
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Ubisoft Connect")):
            raise SystemExit("toggleLauncher did not run for Ubisoft Connect")
        pump(50)
        if window.property("battleNetWarn") is not False or window.property("rockstarWarn") is not False or window.property("starCitizenWarn") is not False:
            raise SystemExit("Ubisoft Connect opened a launcher warning")
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Rockstar Launcher")):
            raise SystemExit("toggleLauncher did not run for Rockstar Launcher")
        pump(50)
        if window.property("battleNetWarn") is not False:
            raise SystemExit("Rockstar opened the Battle.net warning")
        if window.property("rockstarWarn") is not True:
            raise SystemExit("Rockstar did not open the warning")
        rockstar_body = quick.findChild(QQuickItem, "rockstarWarnBody")
        expected_rockstar = "Click OK on the final error in the Rockstar installation. It still works."
        if rockstar_body is None or rockstar_body.property("text") != expected_rockstar:
            raise SystemExit(f"Rockstar warning was {None if rockstar_body is None else rockstar_body.property('text')}")
        if quick.findChild(QQuickItem, "rockstarWarnOk") is None:
            raise SystemExit("the Rockstar warning has no OK")
        if not QMetaObject.invokeMethod(window, "dismissRockstarWarn"):
            raise SystemExit("the Rockstar warning did not close")
        pump(50)
        if window.property("rockstarWarn") is not False:
            raise SystemExit("the Rockstar warning stayed open")
        if "Rockstar Launcher" not in (window.property("launcherSummary") or ""):
            raise SystemExit("closing the warning unchecked Rockstar")
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Rockstar Launcher")):
            raise SystemExit("toggleLauncher did not turn Rockstar off")
        pump(50)
        if window.property("rockstarWarn") is not False:
            raise SystemExit("turning Rockstar off opened the warning")
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Star Citizen")):
            raise SystemExit("toggleLauncher did not run for Star Citizen")
        pump(50)
        if window.property("starCitizenWarn") is not True:
            raise SystemExit("Star Citizen did not open the warning")
        star_body = quick.findChild(QQuickItem, "starCitizenWarnBody")
        expected_star = "Click No on the two errors that ask if you want to see more information. The launcher still works."
        if star_body is None or star_body.property("text") != expected_star:
            raise SystemExit(f"Star Citizen warning was {None if star_body is None else star_body.property('text')}")
        if quick.findChild(QQuickItem, "starCitizenWarnOk") is None:
            raise SystemExit("the Star Citizen warning has no OK")
        if not QMetaObject.invokeMethod(window, "dismissStarCitizenWarn"):
            raise SystemExit("the Star Citizen warning did not close")
        pump(50)
        if window.property("starCitizenWarn") is not False:
            raise SystemExit("the Star Citizen warning stayed open")
        if "Star Citizen" not in (window.property("launcherSummary") or ""):
            raise SystemExit("closing the warning unchecked Star Citizen")
        if not QMetaObject.invokeMethod(window, "toggleLauncher", Q_ARG("QVariant", "Star Citizen")):
            raise SystemExit("toggleLauncher did not turn Star Citizen off")
        pump(50)
        if window.property("starCitizenWarn") is not False:
            raise SystemExit("turning Star Citizen off opened the warning")
        if not QMetaObject.invokeMethod(window, "selectAllLaunchers"):
            raise SystemExit("selectAllLaunchers did not run")
        pump(50)
        if window.property("battleNetWarn") is not True:
            raise SystemExit("Select All did not warn about Battle.net")
        if window.property("rockstarWarn") is not False or window.property("starCitizenWarn") is not False:
            raise SystemExit("Select All showed another warning before Battle.net")
        if not QMetaObject.invokeMethod(window, "dismissBattleNetWarn"):
            raise SystemExit("the Battle.net warning did not close")
        pump(50)
        if window.property("rockstarWarn") is not True:
            raise SystemExit("Select All did not warn about Rockstar after Battle.net")
        if window.property("starCitizenWarn") is not False:
            raise SystemExit("Select All showed Star Citizen before Rockstar")
        if not QMetaObject.invokeMethod(window, "dismissRockstarWarn"):
            raise SystemExit("the Rockstar warning did not close")
        pump(50)
        if window.property("starCitizenWarn") is not True:
            raise SystemExit("Select All did not warn about Star Citizen after Rockstar")
        if not QMetaObject.invokeMethod(window, "dismissStarCitizenWarn"):
            raise SystemExit("the Star Citizen warning did not close")
        pump(50)
        launcher_summary = window.property("launcherSummary") or ""
        if "Battle.net" not in launcher_summary or "Rockstar Launcher" not in launcher_summary or "Star Citizen" not in launcher_summary:
            raise SystemExit(f"launchers were not all selected: {launcher_summary}")
        if window.property("appSummary") != apps_selected:
            raise SystemExit("selecting launchers changed the apps")
        if window.property("gameSummary") != "itch.io (DRM-free indie games), 0 A.D. (RTS), OpenTTD (transport sim), SuperTuxKart (kart racing), Luanti (voxel sandbox), Battle for Wesnoth (strategy), Freeciv (4X strategy)":
            raise SystemExit("selecting launchers changed the games")
        if window.property("emulatorSummary") != "None selected":
            raise SystemExit("selecting launchers changed the emulators")
        grab(shot / "launchers-all.png")
        if not QMetaObject.invokeMethod(window, "selectNoneLaunchers"):
            raise SystemExit("selectNoneLaunchers did not run")
        pump(50)
        if window.property("launcherSummary") != "None selected":
            raise SystemExit(f"launchers were not cleared: {window.property('launcherSummary')}")
        if window.property("appSummary") != apps_selected:
            raise SystemExit("clearing launchers changed the apps")
        grab(shot / "launchers-none.png")
        window.setProperty("appsOpen", "agents")
        pump(50)
        if quick.findChild(QQuickItem, "selectAllAgents") is None:
            raise SystemExit("Select All is missing from Agents")
        if quick.findChild(QQuickItem, "selectNoneAgents") is None:
            raise SystemExit("Select None is missing from Agents")
        if not QMetaObject.invokeMethod(window, "selectNoneAgents"):
            raise SystemExit("selectNoneAgents did not run")
        pump(50)
        if window.property("agentSummary") != "None selected":
            raise SystemExit(f"agents were not cleared: {window.property('agentSummary')}")
        grab(shot / "agents-none.png")
        if not QMetaObject.invokeMethod(window, "selectAllAgents"):
            raise SystemExit("selectAllAgents did not run")
        pump(50)
        agent_summary = window.property("agentSummary") or ""
        if "Grok Build" not in agent_summary or agent_summary == "None selected":
            raise SystemExit(f"agents were not all selected: {agent_summary}")
        grab(shot / "agents-all.png")
        window.setProperty("page", 2)
        window.setProperty("appsOpen", "general")
        pump(20)
        if not QMetaObject.invokeMethod(window, "advanceApps"):
            raise SystemExit("Next did not leave General")
        pump(20)
        if window.property("appsOpen") != "games" or int(window.property("page") or 0) != 2:
            raise SystemExit(f"Next did not open Games: {window.property('appsOpen')} page {window.property('page')}")
        if not QMetaObject.invokeMethod(window, "advanceApps"):
            raise SystemExit("Next did not leave Games")
        pump(20)
        if window.property("appsOpen") != "emulators" or int(window.property("page") or 0) != 2:
            raise SystemExit(f"Next did not open Emulators: {window.property('appsOpen')} page {window.property('page')}")
        if not QMetaObject.invokeMethod(window, "advanceApps"):
            raise SystemExit("Next did not leave Emulators")
        pump(20)
        if window.property("appsOpen") != "launchers" or int(window.property("page") or 0) != 2:
            raise SystemExit(f"Next did not open Launchers: {window.property('appsOpen')} page {window.property('page')}")
        if not QMetaObject.invokeMethod(window, "advanceApps"):
            raise SystemExit("Next did not leave Launchers")
        pump(20)
        if window.property("appsOpen") != "agents" or int(window.property("page") or 0) != 2:
            raise SystemExit(f"Next did not open Agents: {window.property('appsOpen')} page {window.property('page')}")
        if not QMetaObject.invokeMethod(window, "advanceApps"):
            raise SystemExit("Next did not leave Agents")
        pump(20)
        if int(window.property("page") or 0) != 3:
            raise SystemExit(f"Next stayed on the apps page: {window.property('page')}")
        window.setProperty("page", 2)
        window.setProperty("appsOpen", "")
        if not QMetaObject.invokeMethod(window, "advanceApps"):
            raise SystemExit("Next did not open a closed section")
        pump(20)
        if window.property("appsOpen") != "general" or int(window.property("page") or 0) != 2:
            raise SystemExit(f"Next skipped a closed section: {window.property('appsOpen')} page {window.property('page')}")
        if not QMetaObject.invokeMethod(window, "queryEdited", Q_ARG("QVariant", "Proton")):
            raise SystemExit("the app search did not run")
        found_pass = False
        shown = ""
        for _ in range(25):
            pump(200)
            shown = window.property("searchShownIds") or ""
            if "me.proton.Pass" in shown:
                found_pass = True
                break
        if not found_pass:
            raise SystemExit(f"Proton Pass was not offered: {shown!r}")
        window.setProperty("page", 3)
        window.setProperty("networkConnected", False)
        window.setProperty("networkOpen", True)
        pump(50)
        if window.property("networkStatus") != "No connection detected, you can choose your Wi-Fi connection after the reboot, during Completing the install.":
            raise SystemExit(f"offline status was {window.property('networkStatus')}")
        grab(shot / "system-network.png")
        system_scroll = quick.findChild(QQuickItem, "systemScroll")
        if system_scroll is None:
            raise SystemExit("the network page does not scroll")
        window.setProperty("tcpMode", "manual")
        pump(50)
        system_height = system_scroll.property("height") or 0
        system_content = system_scroll.property("contentHeight") or 0
        system_scroll.setProperty("contentY", max(0, system_content - system_height))
        grab(shot / "system-network-tcp.png")
        window.setProperty("tcpMode", "auto")
        system_scroll.setProperty("contentY", 0)
        window.setProperty("wifiSsid", "Home")
        pump(50)
        if window.property("wifiNote") != "Saved. The first boot asks for the passphrase.":
            raise SystemExit(f"saved network note was {window.property('wifiNote')}")
        if not QMetaObject.invokeMethod(window, "chooseWifi", Q_ARG("QVariant", "Home")):
            raise SystemExit("chooseWifi did not run")
        pump(50)
        if window.property("wifiSsid"):
            raise SystemExit("choosing the saved network again did not clear it")
        if not QMetaObject.invokeMethod(window, "chooseWifi", Q_ARG("QVariant", "Home")):
            raise SystemExit("chooseWifi did not save the network")
        pump(50)
        if window.property("wifiSsid") != "Home":
            raise SystemExit(f"the network was not saved: {window.property('wifiSsid')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run after the network")
        pump(50)
        import base64 as network_base64
        network_raw = network_base64.b64decode(window.property("encodedChoices") or "", validate=True)
        if b"not-stored-secret" in network_raw or b"passphrase" in network_raw or b"wpakey" in network_raw:
            raise SystemExit("the passphrase was written into the choices")
        saved_wifi = json.loads(network_raw).get("wifi") or {}
        if saved_wifi.get("ssid") != "Home" or saved_wifi.get("security") != "WPA2" or saved_wifi.get("hidden") is not False:
            raise SystemExit(f"saved wifi was {saved_wifi}")
        window.setProperty("wifiSsid", "Cabin")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for a typed network")
        pump(50)
        typed = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True))
        typed_wifi = typed.get("wifi") or {}
        if typed_wifi.get("ssid") != "Cabin" or typed_wifi.get("hidden") is not True or typed_wifi.get("security") != "":
            raise SystemExit(f"a typed network was {typed_wifi}")
        window.setProperty("wifiSsid", "H" * 40)
        pump(50)
        if window.property("wifiNote") != "That network name cannot be used.":
            raise SystemExit(f"a long network name was {window.property('wifiNote')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for a long network name")
        pump(50)
        refused = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True))
        if "wifi" in refused:
            raise SystemExit(f"a long network name was saved: {refused.get('wifi')}")
        raw_devices = window.property("tcpDevices")
        if hasattr(raw_devices, "toVariant"):
            raw_devices = raw_devices.toVariant()
        found = {}
        for row in raw_devices or []:
            found[row["device"]] = row["kind"]
        if found.get("wlp3s0") != "wifi" or found.get("enp4s0") != "ethernet":
            raise SystemExit(f"adapters were {found}")
        window.setProperty("tcpMode", "manual")
        window.setProperty("tcpAddress", "192.168.1.20")
        window.setProperty("tcpNetmask", "255.255.255.0")
        window.setProperty("tcpGateway", "192.168.1.1")
        window.setProperty("tcpDns", "1.1.1.1")
        pump(50)
        if "not saved" not in (window.property("tcpNote") or ""):
            raise SystemExit(f"manual address without an adapter was saved: {window.property('tcpNote')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for an unfinished address")
        pump(50)
        unfinished = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True))
        if "tcp" in unfinished:
            raise SystemExit(f"an unfinished address was saved: {unfinished.get('tcp')}")
        if not QMetaObject.invokeMethod(window, "chooseAdapter", Q_ARG("QVariant", "enp4s0")):
            raise SystemExit("chooseAdapter did not run")
        pump(50)
        if window.property("tcpInterface") != "enp4s0" or window.property("tcpKind") != "ethernet":
            raise SystemExit(f"adapter was {window.property('tcpInterface')} {window.property('tcpKind')}")
        if not str(window.property("tcpNote") or "").startswith("Saved for the installed system."):
            raise SystemExit(f"saved address note was {window.property('tcpNote')}")
        if not QMetaObject.invokeMethod(window, "applyTcp"):
            raise SystemExit("applyTcp did not run")
        pump(50)
        if "This computer was not changed." not in (window.property("networkLine") or ""):
            raise SystemExit(f"preview address changed the computer: {window.property('networkLine')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for a manual address")
        pump(50)
        saved_tcp = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True)).get("tcp") or {}
        if (
            saved_tcp.get("mode") != "manual"
            or saved_tcp.get("interface") != "enp4s0"
            or saved_tcp.get("kind") != "ethernet"
            or saved_tcp.get("address") != "192.168.1.20"
            or saved_tcp.get("netmask") != "255.255.255.0"
            or saved_tcp.get("gateway") != "192.168.1.1"
            or saved_tcp.get("dns") != "1.1.1.1"
        ):
            raise SystemExit(f"saved tcp was {saved_tcp}")
        if not QMetaObject.invokeMethod(window, "chooseAdapter", Q_ARG("QVariant", "enp4s0")):
            raise SystemExit("chooseAdapter did not clear the adapter")
        pump(50)
        if window.property("tcpInterface"):
            raise SystemExit("choosing the adapter again did not clear it")
        if not QMetaObject.invokeMethod(window, "chooseAdapter", Q_ARG("QVariant", "enp4s0")):
            raise SystemExit("chooseAdapter did not select the adapter again")
        pump(50)
        window.setProperty("tcpAddress", "192.168.1.999")
        pump(50)
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for a bad address")
        pump(50)
        bad_address = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True))
        if "tcp" in bad_address:
            raise SystemExit(f"a bad address was saved: {bad_address.get('tcp')}")
        window.setProperty("tcpAddress", "192.168.1.20")
        if not QMetaObject.invokeMethod(window, "chooseAdapter", Q_ARG("QVariant", "wlp3s0")):
            raise SystemExit("chooseAdapter did not select Wi-Fi")
        pump(50)
        if window.property("tcpKind") != "wifi":
            raise SystemExit(f"wifi adapter kind was {window.property('tcpKind')}")
        if "Choose a Wi-Fi network" not in (window.property("tcpNote") or ""):
            raise SystemExit(f"wifi address without a network was {window.property('tcpNote')}")
        window.setProperty("wifiSsid", "Home")
        pump(50)
        if "when that network connects" not in (window.property("tcpNote") or ""):
            raise SystemExit(f"wifi address note was {window.property('tcpNote')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for a wifi address")
        pump(50)
        wifi_tcp = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True)).get("tcp") or {}
        if wifi_tcp.get("interface") != "wlp3s0" or wifi_tcp.get("kind") != "wifi":
            raise SystemExit(f"wifi tcp was {wifi_tcp}")
        if b"passphrase" in network_base64.b64decode(window.property("encodedChoices") or "", validate=True):
            raise SystemExit("the passphrase was written beside the address")
        window.setProperty("tcpMode", "auto")
        pump(50)
        if window.property("tcpNote"):
            raise SystemExit(f"automatic still showed an address: {window.property('tcpNote')}")
        if not QMetaObject.invokeMethod(window, "encodeChoices"):
            raise SystemExit("encodeChoices did not run for automatic")
        pump(50)
        automatic = json.loads(network_base64.b64decode(window.property("encodedChoices") or "", validate=True))
        if "tcp" in automatic:
            raise SystemExit(f"automatic saved an address: {automatic.get('tcp')}")
        window.setProperty("wifiSsid", "")
        window.setProperty("page", 0)
        window.setProperty("avatar", "")
        pump(50)
        if window.property("avatar") != "":
            raise SystemExit("the account picture stayed selected")
        grab(shot / "user-no-avatar.png")
        window.setProperty("avatar", "knight.jpg")
        if window.property("installStage"):
            raise SystemExit(f"install status started early: {window.property('installStage')}")
        if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Copying WASD.")):
            raise SystemExit("noteInstall did not run")
        pump(50)
        if window.property("installStage") != "copy" or window.installLine() != "Copying WASD.":
            raise SystemExit(f"copy status was {window.property('installStage')} {window.installLine()}")
        if window.stageSeen("account"):
            raise SystemExit("the account step was marked during the copy")
        if window.property("erasing") is not True:
            raise SystemExit("the steps stayed clickable during the copy")
        held_page = int(window.property("page") or 0)
        if not QMetaObject.invokeMethod(window, "showPage", Q_ARG("QVariant", 0)):
            raise SystemExit("showPage did not run during the copy")
        pump(50)
        if int(window.property("page") or 0) != held_page:
            raise SystemExit("a step click left the status")
        if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Preparing the disk.")):
            raise SystemExit("noteInstall did not run for the earlier stage")
        pump(50)
        if window.property("installStage") != "copy":
            raise SystemExit("the status moved backward")
        if not QMetaObject.invokeMethod(window, "restartNow"):
            raise SystemExit("restartNow did not run during the copy")
        pump(50)
        if window.property("restartAsked") is True:
            raise SystemExit("Enter restarted before the copy finished")
        spinner = quick.findChild(QQuickItem, "copySpinner")
        bar = quick.findChild(QQuickItem, "copyBar")
        track = quick.findChild(QQuickItem, "copyTrack")
        fill = quick.findChild(QQuickItem, "copyFill")
        percent = quick.findChild(QQuickItem, "copyPercent")
        if spinner is None or not _shown(spinner):
            raise SystemExit("the copy spinner is missing")
        if bar is None or track is None or fill is None or percent is None or not _shown(bar):
            raise SystemExit("the copy bar is missing")
        if int(window.property("copyPercent")) != -1 or percent.property("text") not in ("", None):
            raise SystemExit(f"the copy invented a percent: {window.property('copyPercent')} {percent.property('text')}")
        if float(fill.property("width") or 0) > 1:
            raise SystemExit(f"the empty bar was already filled: {fill.property('width')}")
        if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Copying WASD. 0")):
            raise SystemExit("noteInstall did not run for 0")
        pump(50)
        if window.property("installStage") != "copy" or window.installLine() != "Copying WASD.":
            raise SystemExit(f"zero percent left the copy: {window.property('installStage')} {window.installLine()}")
        if int(window.property("copyPercent")) != 0 or percent.property("text") != "0%":
            raise SystemExit(f"zero percent was {window.property('copyPercent')} {percent.property('text')}")
        if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Copying WASD. 42")):
            raise SystemExit("noteInstall did not run for the percent")
        pump(50)
        if window.installLine() != "Copying WASD." or int(window.property("copyPercent")) != 42 or percent.property("text") != "42%":
            raise SystemExit(f"the percent was {window.property('copyPercent')} {percent.property('text')} {window.installLine()}")
        track_w = float(track.property("width") or 0)
        fill_w = float(fill.property("width") or 0)
        if track_w < 40 or abs(fill_w - track_w * 0.42) > 4:
            raise SystemExit(f"the bar was {fill_w} of {track_w}")
        if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Copying WASD. 7")):
            raise SystemExit("noteInstall did not run for a lower percent")
        pump(50)
        if int(window.property("copyPercent")) != 42:
            raise SystemExit(f"the percent moved backward to {window.property('copyPercent')}")
        if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Copying WASD. 101")):
            raise SystemExit("noteInstall did not run for a bad percent")
        pump(50)
        if int(window.property("copyPercent")) != 42 or window.installLine() != "Copying WASD.":
            raise SystemExit(f"a bad percent was accepted: {window.property('copyPercent')} {window.installLine()}")
        grab(shot / "install-status.png")
        for sentence, stage in (
            ("Setting up your account.", "account"),
            ("Installing the bootloader.", "boot"),
            ("Click Restart to continue.", "done"),
        ):
            if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", sentence)):
                raise SystemExit(f"noteInstall did not run for {sentence}")
            pump(50)
            if window.property("installStage") != stage or window.installLine() != sentence:
                raise SystemExit(f"status {sentence} was {window.property('installStage')} {window.installLine()}")
            if not window.stageSeen(stage):
                raise SystemExit(f"the {stage} step was not recorded")
            if stage == "done" and _shown(spinner):
                raise SystemExit("the spinner stayed after the install")
            if stage != "done" and not _shown(spinner):
                raise SystemExit("the spinner stopped before the install finished")
            if _shown(bar):
                raise SystemExit("the copy bar stayed after the copy")
            if stage == "account":
                if not QMetaObject.invokeMethod(window, "noteInstall", Q_ARG("QVariant", "Copying WASD. 90")):
                    raise SystemExit("noteInstall did not run after the copy")
                pump(50)
                if window.property("installStage") != "account" or int(window.property("copyPercent")) != 42:
                    raise SystemExit(f"a late percent moved the copy: {window.property('installStage')} {window.property('copyPercent')}")
        if window.property("erasing") is not True:
            raise SystemExit("the steps unlocked before restart")
        if not QMetaObject.invokeMethod(window, "showPage", Q_ARG("QVariant", 4)):
            raise SystemExit("showPage did not run on the last line")
        pump(50)
        if int(window.property("page") or 0) != held_page:
            raise SystemExit("a step click left the last line")
        grab(shot / "install-done.png")
        restart = quick.findChild(QQuickItem, "restartButtonLabel")
        if restart is None or not _shown(restart) or restart.property("text") != "Restart":
            raise SystemExit("the Restart button is missing from the last line")
        done_note = quick.findChild(QQuickItem, "restartNote")
        if done_note is not None and _shown(done_note):
            raise SystemExit("the last line repeated the restart note")
        if "USB" in (window.installLine() or ""):
            raise SystemExit("the last line told them to remove the USB")
        if not QMetaObject.invokeMethod(window, "restartNow"):
            raise SystemExit("restartNow did not run on the last line")
        pump(50)
        if window.property("restartAsked") is not True or window.property("restartSent") is not True:
            raise SystemExit("Restart did not restart")
        if window.installLine() != "Click Restart to continue.":
            raise SystemExit(f"the last line changed: {window.installLine()}")
        if "USB" in (window.installLine() or ""):
            raise SystemExit("the last line told them to remove the USB")
        if _shown(spinner):
            raise SystemExit("the spinner came back after restart")
        if done_note is not None and _shown(done_note):
            raise SystemExit("the last line repeated the restart note")
        if window.property("liveSession") is True:
            raise SystemExit("the check restarted a live session")
        if not QMetaObject.invokeMethod(window, "failInstall", Q_ARG("QVariant", "Nothing was erased.")):
            raise SystemExit("failInstall did not run after the last line")
        pump(50)
        if window.property("installStage") != "done":
            raise SystemExit("a failure replaced the last line")
        window.setProperty("installStage", "")
        window.setProperty("erasing", False)
        window.setProperty("restartAsked", False)
        window.setProperty("restartSent", False)
        if not QMetaObject.invokeMethod(window, "failInstall", Q_ARG("QVariant", 'Traceback (most recent call last):\n  File "erase.py"')):
            raise SystemExit("failInstall did not run")
        pump(50)
        if window.property("installStage") != "failed" or window.installLine() != "Nothing was erased.":
            raise SystemExit(f"failure status was {window.property('installStage')} {window.installLine()}")
        early_restart = quick.findChild(QQuickItem, "restartButtonLabel")
        if early_restart is not None and _shown(early_restart):
            raise SystemExit("Restart was offered before the copy")
        if not QMetaObject.invokeMethod(window, "restartNow"):
            raise SystemExit("restartNow did not run before the copy")
        pump(50)
        if window.property("restartAsked") is True:
            raise SystemExit("Enter restarted after a failure")
        if not QMetaObject.invokeMethod(
            window,
            "failInstall",
            Q_ARG("QVariant", "The disk was erased. The install did not finish."),
        ):
            raise SystemExit("failInstall did not run for a wiped disk")
        pump(50)
        if window.property("installStage") != "failed" or window.installLine() != "The disk was erased. The install did not finish.":
            raise SystemExit(f"wiped status was {window.property('installStage')} {window.installLine()}")
        if window.property("restartAsked") is True:
            raise SystemExit("Enter restarted after the disk was erased")
        wiped_restart = quick.findChild(QQuickItem, "restartButtonLabel")
        if wiped_restart is not None and _shown(wiped_restart):
            raise SystemExit("Restart was offered when the install did not finish")
        grab(shot / "install-failed.png")
        window.setProperty("restartAsked", False)
        window.setProperty("restartSent", False)
        if not QMetaObject.invokeMethod(
            window,
            "failInstall",
            Q_ARG("QVariant", "WASD was copied. Later updates were not pointed at WASD."),
        ):
            raise SystemExit("failInstall did not run after the copy")
        pump(50)
        if window.installLine() != "WASD was copied. Later updates were not pointed at WASD.":
            raise SystemExit(f"update status was {window.installLine()}")
        copied_note = quick.findChild(QQuickItem, "restartNote")
        copied_restart = quick.findChild(QQuickItem, "restartButtonLabel")
        if copied_note is None or not _shown(copied_note) or copied_note.property("text") != "Click Restart to continue.":
            raise SystemExit("the copied failure did not say to click Restart")
        if "USB" in (copied_note.property("text") or ""):
            raise SystemExit("the copied failure told them to remove the USB")
        if copied_restart is None or not _shown(copied_restart):
            raise SystemExit("Restart was missing after the copy")
        grab(shot / "install-copied.png")
        if not QMetaObject.invokeMethod(window, "restartNow"):
            raise SystemExit("restartNow did not run after the copy")
        pump(50)
        if window.property("restartAsked") is not True or window.property("restartSent") is not True:
            raise SystemExit("Restart did nothing after the copy")
        if copied_note.property("text") != "Click Restart to continue.":
            raise SystemExit(f"the copied restart line was {copied_note.property('text')}")
        if "USB" in (copied_note.property("text") or ""):
            raise SystemExit("the copied failure told them to remove the USB")
        if window.property("liveSession") is True:
            raise SystemExit("the check restarted a live session")
        if not QMetaObject.invokeMethod(window, "showPage", Q_ARG("QVariant", 5)):
            raise SystemExit("showPage did not leave the failure")
        pump(50)
        if window.property("installStage") or int(window.property("page") or 0) != 5:
            raise SystemExit(f"the failure stayed up: {window.property('installStage')} page {window.property('page')}")
        saved_disk = {
            "name": "Samsung 990",
            "device": "nvme0n1",
            "size": "2 TB",
            "bytes": 2_000_000_000_000,
            "windows": False,
            "occupied": False,
            "solid": True,
        }
        games_disk = {
            "name": "Games",
            "device": "nvme1n1",
            "size": "1 TB",
            "bytes": 1_000_000_000_000,
            "windows": False,
            "occupied": True,
            "games": True,
            "part": "nvme1n1p1",
            "fstype": "btrfs",
            "uuid": "abcdefab-1234-1234-1234-123456789abc",
            "solid": True,
        }
        saved_choice = {
            "user": "alex",
            "hostname": "wasd",
            "password": True,
            "wifi": {"ssid": "Home", "passphrase": "nope"},
            "avatar": "knight.jpg",
            "loading": "stained-glass.jpg",
            "login": "throne.jpg",
            "theme": "We10XOS-dark",
            "wallpaper": "stained-glass.jpg",
            "device": "nvme0n1",
            "disk": "Old name",
            "apps": [{"name": "Discord", "id": "com.discordapp.Discord"}],
            "launchers": ["Battle.net"],
            "agents": ["Grok"],
            "games": {
                "mode": "keep",
                "device": "nvme1n1",
                "disk": "Games",
                "part": "nvme1n1p1",
                "fstype": "btrfs",
                "uuid": "abcdefab-1234-1234-1234-123456789abc",
            },
        }
        window.applyLive(json.dumps({
            "warnings": [],
            "blocked": False,
            "disks": [dict(saved_disk, windows=True), games_disk],
            "saved": saved_choice,
        }))
        pump(50)
        if window.property("savedOffer") is not True or window.property("savedInstallOk") is True:
            raise SystemExit("a saved install offered to erase Windows")
        window.applyLive(json.dumps({
            "warnings": [],
            "blocked": False,
            "disks": [saved_disk, games_disk],
            "saved": saved_choice,
        }))
        pump(50)
        if window.property("savedOffer") is not True or window.property("savedInstallOk") is not True:
            raise SystemExit(f"saved choices were not offered: {window.property('savedInstallOk')}")
        raw_lines = window.property("savedLines")
        if hasattr(raw_lines, "toVariant"):
            raw_lines = raw_lines.toVariant()
        lines = "\n".join(str(item) for item in (raw_lines or []))
        if "Username: alex" not in lines or "Computer name: wasd" not in lines:
            raise SystemExit(f"saved lines were {lines}")
        if "The alex home directory will be restored." not in lines:
            raise SystemExit(f"the home restore was not offered: {lines}")
        if "The Downloads folder is left out when the games drive does not have room for it." not in lines:
            raise SystemExit(f"the downloads limit was not offered: {lines}")
        if "The copy on the games drive is removed after the restore." not in lines:
            raise SystemExit(f"the home copy was not said to be removed: {lines}")
        if "Password: set after the reboot." not in lines:
            raise SystemExit(f"the saved password setting was hidden: {lines}")
        if "passphrase" in lines or "nope" in lines:
            raise SystemExit("saved lines showed a secret")
        title = quick.findChild(QQuickItem, "savedChoicesTitle")
        if title is None or "another install" not in (title.property("text") or ""):
            raise SystemExit("the saved choices window did not open")
        install_label = quick.findChild(QQuickItem, "savedInstallLabel")
        if install_label is None or install_label.property("text") != "Use these settings and install right now":
            actual = None if install_label is None else install_label.property("text")
            raise SystemExit(f"the install button was {actual}")
        if quick.findChild(QQuickItem, "savedPasswordCard") is not None:
            raise SystemExit("the password window is still there")
        if not QMetaObject.invokeMethod(window, "declineSaved"):
            raise SystemExit("declineSaved did not run")
        pump(50)
        if window.property("homeWarn") is not True or window.property("savedOffer") is not True:
            raise SystemExit("changing something left without the home warning")
        warn = quick.findChild(QQuickItem, "homeWarnBody")
        if warn is None or "The alex home directory on this disk will be wiped" not in (warn.property("text") or ""):
            actual = None if warn is None else warn.property("text")
            raise SystemExit(f"the home warning was {actual}")
        if not QMetaObject.invokeMethod(window, "dismissHomeWarn"):
            raise SystemExit("dismissHomeWarn did not run")
        pump(50)
        if window.property("homeWarn") is True or window.property("savedOffer") is not True:
            raise SystemExit("going back left the saved choices")
        if not QMetaObject.invokeMethod(window, "declineSaved"):
            raise SystemExit("declineSaved did not run again")
        pump(50)
        if not QMetaObject.invokeMethod(window, "leaveSaved"):
            raise SystemExit("leaveSaved did not run")
        pump(50)
        if window.property("savedOffer") is True or int(window.property("page") or 0) != 0:
            raise SystemExit("changing something stayed on the saved choices")
        if window.property("userName") not in ("", None):
            raise SystemExit("changing something filled the username")
        window.applyLive(json.dumps({
            "warnings": [],
            "blocked": False,
            "disks": [saved_disk, games_disk],
            "saved": saved_choice,
        }))
        pump(50)
        if not QMetaObject.invokeMethod(window, "installSaved"):
            raise SystemExit("installSaved did not run")
        pump(50)
        if window.property("savedOffer") is True:
            raise SystemExit("the saved install stayed on screen")
        if window.property("savedLine") != "Saved your choices. Nothing was erased.":
            raise SystemExit(f"the saved install erased something: {window.property('savedLine')}")
        reused = json.loads(Path(save_path).read_text())
        if reused.get("user") != "alex" or reused.get("hostname") != "wasd" or reused.get("password") is not True:
            raise SystemExit(f"reused choices were {reused}")
        if reused.get("restoreHome") is not True:
            raise SystemExit(f"the saved install did not restore the home: {reused}")
        open_again = dict(saved_choice)
        open_again["password"] = False
        window.applyLive(json.dumps({
            "warnings": [],
            "blocked": False,
            "disks": [saved_disk, games_disk],
            "saved": open_again,
        }))
        pump(50)
        raw_lines = window.property("savedLines")
        if hasattr(raw_lines, "toVariant"):
            raw_lines = raw_lines.toVariant()
        lines = "\n".join(str(item) for item in (raw_lines or []))
        if "No password." not in lines:
            raise SystemExit(f"a saved install without a password was {lines}")
        if not QMetaObject.invokeMethod(window, "installSaved"):
            raise SystemExit("installSaved did not run for no password")
        pump(50)
        reused = json.loads(Path(save_path).read_text())
        if reused.get("password") is not False:
            raise SystemExit(f"a no-password install stored {reused.get('password')}")
        if reused.get("device") != "nvme0n1" or reused.get("games", {}).get("mode") != "keep":
            raise SystemExit(f"reused drive was {reused.get('device')} {reused.get('games')}")
        if "wifi" in reused or "passphrase" in Path(save_path).read_text() or "nope" in Path(save_path).read_text():
            raise SystemExit("reused choices kept a secret")
        print(f"saved {save_path}")
        return

    raise SystemExit(app.exec())


def open_complete(shot_dir=None):
    if shot_dir:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        os.environ.setdefault("QSG_RHI_BACKEND", "sw")
    from PySide6.QtCore import QEventLoop, QMetaObject, QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    import shiboken6

    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda warning: print("\n".join(item.toString() for item in warning) if isinstance(warning, list) else warning, file=sys.stderr))
    context = engine.rootContext()
    context.setContextProperty("WasdRepo", str(REPO))
    context.setContextProperty("WasdHold", shot_dir is not None)
    context.setContextProperty("WasdPreview", shot_dir is not None)
    context.setContextProperty("WasdWantPassword", shot_dir is not None)
    context.setContextProperty("WasdWantWifi", shot_dir is not None)
    context.setContextProperty("WasdWifiSsid", "Home" if shot_dir else "")
    context.setContextProperty("WasdWifiSecurity", "WPA2" if shot_dir else "")
    engine.load(QUrl.fromLocalFile(str(HERE / "Complete.qml")))
    if not engine.rootObjects():
        raise SystemExit("Completing the install failed to open")
    window = engine.rootObjects()[0]
    quick = shiboken6.wrapInstance(shiboken6.getCppPointer(window)[0], QQuickWindow)
    window.show()

    def pump(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def grab(path):
        pump(250)
        image = quick.grabWindow()
        if image.isNull():
            raise SystemExit(f"could not capture {path}")
        if not image.save(str(path)):
            raise SystemExit(f"could not write {path}")

    pump(400)
    if not shot_dir:
        raise SystemExit(app.exec())

    shot = Path(shot_dir)
    shot.mkdir(parents=True, exist_ok=True)
    if window.property("phase") != "password":
        raise SystemExit(f"password window did not open: {window.property('phase')}")
    grab(shot / "password.png")
    window.setProperty("passwordDraft", "alpha")
    window.setProperty("passwordAgainDraft", "beta")
    if not QMetaObject.invokeMethod(window, "confirmPassword"):
        raise SystemExit("confirmPassword did not run")
    pump(50)
    if window.property("phase") != "password":
        raise SystemExit("a mismatched password was accepted")
    if window.property("passwordError") != "Type the same password in both boxes.":
        raise SystemExit(f"mismatch text was {window.property('passwordError')}")
    grab(shot / "password-error.png")
    secret = "not-stored-secret"
    window.setProperty("passwordDraft", secret)
    window.setProperty("passwordAgainDraft", secret)
    if not QMetaObject.invokeMethod(window, "confirmPassword"):
        raise SystemExit("confirmPassword did not accept a match")
    pump(50)
    if window.property("phase") != "wifi":
        raise SystemExit("a matching password did not ask for the wifi passphrase")
    if window.property("passwordDraft") or window.property("passwordAgainDraft"):
        raise SystemExit("the password stayed on the window")
    if window.property("wifiName") != "Home":
        raise SystemExit(f"wifi name was {window.property('wifiName')}")
    if window.property("wifiLead") != "Connect to Home.":
        raise SystemExit(f"wifi lead was {window.property('wifiLead')}")
    grab(shot / "wifi.png")
    wifi_field = quick.findChild(QQuickItem, "wifiField")
    wifi_eye = quick.findChild(QQuickItem, "wifiEye")
    if wifi_field is None or wifi_eye is None:
        raise SystemExit("the passphrase eye is missing")
    if window.property("wifiEcho") != "hidden":
        raise SystemExit(f"passphrase started visible: {window.property('wifiEcho')}")
    wifi_eye.setProperty("shown", True)
    pump(50)
    if window.property("wifiEcho") != "shown":
        raise SystemExit(f"the eye did not show the passphrase: {window.property('wifiEcho')}")
    wifi_eye.setProperty("shown", False)
    pump(50)
    if window.property("wifiEcho") != "hidden":
        raise SystemExit("the eye did not hide the passphrase again")
    if not QMetaObject.invokeMethod(window, "cancelWifi"):
        raise SystemExit("cancelWifi did not run")
    pump(50)
    if not window.property("wifiWarn"):
        raise SystemExit("cancel did not open the warning")
    if window.property("wifiWarnBody") != "If you are not connected, you will not be able to install the applications you selected during installation.":
        raise SystemExit(f"wifi warning was {window.property('wifiWarnBody')}")
    grab(shot / "wifi-cancel.png")
    if not QMetaObject.invokeMethod(window, "dismissWifiWarn"):
        raise SystemExit("dismissWifiWarn did not run")
    pump(50)
    if window.property("wifiWarn") or window.property("phase") != "wifi":
        raise SystemExit("go back did not return to the passphrase")
    if not QMetaObject.invokeMethod(window, "confirmWifi"):
        raise SystemExit("confirmWifi did not run")
    pump(50)
    if window.property("phase") != "wifi":
        raise SystemExit("an empty passphrase was accepted")
    if window.property("wifiError") != "Type the passphrase.":
        raise SystemExit(f"empty passphrase text was {window.property('wifiError')}")
    window.setProperty("wifiDraft", "short")
    if not QMetaObject.invokeMethod(window, "confirmWifi"):
        raise SystemExit("confirmWifi did not run for a short passphrase")
    pump(50)
    if window.property("phase") != "wifi":
        raise SystemExit("a short passphrase was accepted")
    if window.property("wifiError") != "A passphrase is 8 to 63 characters, or empty for an open network.":
        raise SystemExit(f"short passphrase text was {window.property('wifiError')}")
    window.setProperty("wifiDraft", secret)
    if not QMetaObject.invokeMethod(window, "confirmWifi"):
        raise SystemExit("confirmWifi did not accept a passphrase")
    pump(50)
    if window.property("phase") != "work":
        raise SystemExit("a passphrase did not continue")
    if window.property("wifiDraft"):
        raise SystemExit("the passphrase stayed on the window")
    window.setProperty("phase", "wifi")
    window.setProperty("wantWifi", True)
    if not QMetaObject.invokeMethod(window, "continueWithoutWifi"):
        raise SystemExit("continueWithoutWifi did not run")
    pump(50)
    if window.property("phase") != "work" or window.property("wantWifi") or window.property("wifiWarn"):
        raise SystemExit("continue without wifi did not leave the passphrase")
    if window.property("workNote"):
        raise SystemExit(f"work note was {window.property('workNote')}")
    for path in shot.iterdir():
        if secret.encode() in path.read_bytes():
            raise SystemExit(f"the password was written to {path}")
    names = ["setting", "installing", "finishing"]
    for index, name in enumerate(names):
        window.setProperty("stepIndex", index)
        if name == "installing":
            window.setProperty("appOutput", "org.kde.kcalc\nInstalling…                         45%")
        else:
            window.setProperty("appOutput", "")
        pump(50)
        spinner = quick.findChild(QQuickItem, "workSpinner")
        term = quick.findChild(QQuickItem, "appTerm")
        term_text = quick.findChild(QQuickItem, "appTermText")
        if name == "installing":
            if spinner is not None and _shown(spinner):
                raise SystemExit("the spinner stayed on the install output")
            if term is None or not _shown(term):
                raise SystemExit("the install output was hidden")
            if term_text is None or "45%" not in (term_text.property("text") or ""):
                raise SystemExit(f"the install output was {None if term_text is None else term_text.property('text')}")
        else:
            if spinner is None or not _shown(spinner):
                raise SystemExit(f"the spinner was missing on {name}")
            if term is not None and _shown(term):
                raise SystemExit(f"the install output showed on {name}")
        grab(shot / f"{name}.png")
    window.setProperty("phase", "work")
    window.setProperty("failKind", "look")
    window.setProperty("failedApp", "The wallpaper did not change.")
    pump(50)
    if window.property("appsFailTitle") != "The wallpaper did not change.":
        raise SystemExit(f"look failure title was {window.property('appsFailTitle')}")
    if window.property("appsFailBody") != "Retry tries again.":
        raise SystemExit(f"look failure body was {window.property('appsFailBody')}")
    retry = quick.findChild(QQuickItem, "retryAppButton")
    carry_on = quick.findChild(QQuickItem, "continueAppButton")
    if retry is None or not _shown(retry):
        raise SystemExit("Retry was missing when the desktop was not set")
    if carry_on is not None and _shown(carry_on):
        raise SystemExit("Continue was offered when the desktop was not set")
    print(f"complete {shot}")


def open_look(save_path, shot_dir):
    if shot_dir:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
        os.environ.setdefault("QSG_RHI_BACKEND", "sw")
    from PySide6.QtCore import QEventLoop, QMetaObject, QObject, QTimer, QUrl, Slot
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    import shiboken6

    class Bridge(QObject):
        def __init__(self, path):
            super().__init__()
            self.path = Path(path)

        @Slot(str)
        def applyLook(self, text):
            data = json.loads(text)
            for key in ("loading", "login", "wallpaper"):
                name = data.get(key) or ""
                if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
                    raise ValueError(name)
            if "avatar" in data:
                avatar = data.get("avatar") or ""
                if avatar and (not re.fullmatch(r"[A-Za-z0-9._-]+", avatar) or avatar == "wasd-logo.png"):
                    raise ValueError(avatar)
            out = {
                "loading": data["loading"],
                "login": data["login"],
                "wallpaper": data["wallpaper"],
                "changed": False,
            }
            if "avatar" in data:
                out["avatar"] = data.get("avatar") or ""
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(out, indent=2) + "\n")
            os.chmod(self.path, 0o600)

    app = QGuiApplication(sys.argv)
    bridge = Bridge(Path(save_path))
    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda warning: print("\n".join(item.toString() for item in warning) if isinstance(warning, list) else warning, file=sys.stderr))
    context = engine.rootContext()
    context.setContextProperty("WasdRepo", str(REPO))
    context.setContextProperty("WasdFilesJson", json.dumps(file_lists()))
    context.setContextProperty("WasdBridge", bridge)
    engine.load(QUrl.fromLocalFile(str(HERE / "Look.qml")))
    if not engine.rootObjects():
        raise SystemExit("WASD Look failed to open")
    window = engine.rootObjects()[0]
    quick = shiboken6.wrapInstance(shiboken6.getCppPointer(window)[0], QQuickWindow)
    window.show()

    def pump(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def grab(path):
        app.processEvents()
        pump(400)
        image = quick.grabWindow()
        if image.isNull() or image.width() < 100:
            raise SystemExit(f"could not capture {path}")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if not image.save(str(path)):
            raise SystemExit(f"could not write {path}")

    pump(300)
    if not shot_dir:
        raise SystemExit(app.exec())

    shot = Path(shot_dir)
    if window.property("title") != "WASD Look":
        raise SystemExit("window title was not WASD Look")
    if not window.property("tool"):
        raise SystemExit("WASD Look did not open as the tool")
    grab(shot / "wasd-look.png")
    window.setProperty("lookOpen", "loading")
    grab(shot / "wasd-look-loading.png")
    if not QMetaObject.invokeMethod(window, "applyLook"):
        raise SystemExit("applyLook did not run")
    pump(100)
    data = json.loads(Path(save_path).read_text())
    if data.get("changed") is not False:
        raise SystemExit(f"preview changed the computer: {data}")
    if data.get("loading") != "stained-glass.jpg" or data.get("login") != "throne.jpg":
        raise SystemExit(f"unexpected look choices {data}")
    if data.get("wallpaper") != "stained-glass.jpg":
        raise SystemExit(f"unexpected wallpaper {data}")
    if "avatar" in data:
        raise SystemExit(f"an untouched account picture was saved: {data}")
    if window.property("avatarChoice") != "knight.jpg":
        raise SystemExit(f"look avatar did not start as knight.jpg: {window.property('avatarChoice')}")
    window.setProperty("lookOpen", "avatar")
    grab(shot / "wasd-look-avatar.png")
    window.setProperty("avatarTouched", True)
    window.setProperty("avatarChoice", "")
    grab(shot / "wasd-look-avatar-none.png")
    if not QMetaObject.invokeMethod(window, "applyLook"):
        raise SystemExit("applyLook did not keep an empty account picture")
    pump(100)
    cleared = json.loads(Path(save_path).read_text())
    if cleared.get("avatar") != "":
        raise SystemExit(f"empty account picture was not saved: {cleared}")
    if cleared.get("changed") is not False:
        raise SystemExit("clearing the account picture changed the computer")
    line = window.property("savedLine") or ""
    if "This computer was not changed." not in line:
        raise SystemExit(f"preview did not stay local: {line}")
    print(f"look {shot}")


def main():
    try:
        import PySide6  # noqa: F401
    except ImportError:
        venv_python = Path("/tmp/wasd-qt-venv/bin/python")
        if venv_python.exists() and Path(sys.executable) != venv_python.resolve():
            os.execv(venv_python, [str(venv_python), *sys.argv])
        raise SystemExit("This preview needs PySide6. The window itself is the QML in this folder.")

    parser = argparse.ArgumentParser(description="Open the WASD Install window")
    parser.add_argument("--shot", help="Write page pictures to this directory and exit")
    parser.add_argument("--save", help="Choice file written by the erase button")
    parser.add_argument("--live", action="store_true", help="Read this machine's disks and firmware")
    parser.add_argument("--check", action="store_true", help="Check the window without erasing anything")
    parser.add_argument("--complete", action="store_true", help="Open the first-boot window")
    parser.add_argument("--look", action="store_true", help="Open WASD Look")
    args = parser.parse_args()
    if args.complete:
        open_complete(args.shot)
        return
    if args.look:
        if args.live:
            raise SystemExit("WASD Look does not read this machine")
        save = args.save or "/tmp/wasd-look-choices.json"
        open_look(save, args.shot)
        return
    check_parser()
    if args.check:
        shot = args.shot or "/tmp/wasd-install-check"
        save = args.save or str(Path(shot) / "choices.json")
        qml_app(save, shot, live=False)
        found = search_flathub("vlc")
        if not any(row["id"] == "org.videolan.VLC" for row in found):
            print("flathub search skipped or missed VLC", file=sys.stderr)
        else:
            print("flathub search ok")
        return
    if args.shot or args.live:
        save = args.save or "/tmp/wasd-install-choices.json"
        qml_app(save, args.shot, live=args.live)
        return
    # Interactive open. Sample disks unless --live was passed above.
    os.environ.pop("QT_QPA_PLATFORM", None)
    save = args.save or "/tmp/wasd-install-choices.json"
    # qml_app forces offscreen. Interactive needs its own path.
    from PySide6.QtCore import QObject, QUrl, Signal, Slot
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    class Bridge(QObject):
        found = Signal(str)

        def __init__(self, path):
            super().__init__()
            self.path = Path(path)

        @Slot(str)
        def save(self, text):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text)
            os.chmod(self.path, 0o600)
            print(self.path)

        @Slot(str)
        def search(self, query):
            self.found.emit(json.dumps(search_flathub(query)))

    app = QGuiApplication(sys.argv)
    bridge = Bridge(save)
    engine = QQmlApplicationEngine()
    context = engine.rootContext()
    context.setContextProperty("WasdRepo", str(REPO))
    context.setContextProperty("WasdFilesJson", json.dumps(file_lists()))
    context.setContextProperty("WasdHardcore", wasd_hardcore())
    context.setContextProperty("WasdBridge", bridge)
    engine.load(QUrl.fromLocalFile(str(HERE / "Main.qml")))
    if not engine.rootObjects():
        raise SystemExit("WASD Install failed to open")
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
