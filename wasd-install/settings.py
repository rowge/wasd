#!/usr/bin/env python3
"""Launch the unified WASD Settings window (Look, Displays, Launchers)."""

from __future__ import annotations

import argparse
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if "/usr/libexec" not in sys.path and Path("/usr/libexec").is_dir():
    sys.path.insert(0, "/usr/libexec")

VALID_PAGES = {
    "look": "look",
    "display": "displays",
    "displays": "displays",
    "launcher": "launchers",
    "launchers": "launchers",
}


def normalize_page(raw: str | None) -> str:
    if not raw:
        return "look"
    return VALID_PAGES.get(raw.strip().lower(), "look")


def find_qml_file() -> Path:
    for candidate in (
        Path("/usr/share/wasd/settings/Settings.qml"),
        HERE / "Settings.qml",
    ):
        if candidate.is_file():
            return candidate
    raise SystemExit("Settings.qml is missing")


def find_qml_binary() -> str:
    for candidate in ("/usr/bin/wasd-qml", "qml6", "qml", "qml-qt6", "/usr/lib64/qt6/bin/qml"):
        if candidate.startswith("/"):
            if os.access(candidate, os.X_OK):
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    raise SystemExit("WASD Settings needs its window tool, and this image does not have it.")


def launch_settings(page: str, preview: bool = False) -> int:
    qml = find_qml_file()
    binary = find_qml_binary()
    normalized = normalize_page(page)

    if preview:
        cmd = [binary, str(qml), "--preview", "--page", normalized]
        return subprocess.run(cmd, check=False).returncode

    import displayguard
    import launchers

    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["WASD_HELPER_TOKEN"] = token

    launcher_server = ThreadingHTTPServer(("127.0.0.1", 0), launchers.WindowHandler)
    launcher_port = launcher_server.server_address[1]
    threading.Thread(target=launcher_server.serve_forever, daemon=True).start()

    display_session = displayguard.DisplaySession()
    display_server, _disp_thread, display_port = displayguard.start_http_server(display_session, token, port=0)

    cmd = [
        binary,
        str(qml),
        "--page",
        normalized,
        "--launchers-port",
        str(launcher_port),
        "--display-port",
        str(display_port),
    ]
    try:
        return subprocess.run(cmd, env=env, check=False).returncode
    finally:
        launcher_server.shutdown()
        display_server.shutdown()


def self_check() -> None:
    import displayguard

    assert normalize_page(None) == "look"
    assert normalize_page("look") == "look"
    assert normalize_page("display") == "displays"
    assert normalize_page("Displays") == "displays"
    assert normalize_page("launchers") == "launchers"
    assert normalize_page("unknown") == "look"

    qml_dir = Path("/usr/share/wasd/settings") if Path("/usr/share/wasd/settings/Settings.qml").is_file() else HERE
    settings_qml = (qml_dir / "Settings.qml").read_text(encoding="utf-8")
    assert 'title: "WASD Settings"' in settings_qml
    assert 'model: ["Look", "Displays", "Launchers"]' in settings_qml
    assert "LookPage { host: settings }" in settings_qml
    assert "DisplaysPage { host: settings }" in settings_qml
    assert "LaunchersPage { host: settings }" in settings_qml

    # Verify shared fast wheel and 12px thicker scrollbar across all scrollable pages
    wheel_qml = (qml_dir / "WasdWheel.qml").read_text(encoding="utf-8")
    assert "pixelsPerNotch: 140" in wheel_qml
    assert "target: null" in wheel_qml
    assert "event.accepted = true" in wheel_qml

    bar_qml = (qml_dir / "WasdScrollBar.qml").read_text(encoding="utf-8")
    assert "width: 12" in bar_qml

    for page_name in ("DisplaysPage.qml", "LaunchersPage.qml", "LookPage.qml"):
        text = (qml_dir / page_name).read_text(encoding="utf-8")
        assert "WasdWheel" in text, f"{page_name} missing WasdWheel"
        assert "WasdScrollBar" in text, f"{page_name} missing WasdScrollBar"

    # Verify installer page order and transitions when running from repo or installed image
    install_dir = Path("/usr/share/wasd/install") if Path("/usr/share/wasd/install/Main.qml").is_file() else HERE
    main_qml = (install_dir / "Main.qml").read_text(encoding="utf-8")
    assert 'model: ["User", "Look", "Apps", "System", "Displays", "Disk"]' in main_qml
    assert "win.page === 4 ? displaysComp : diskComp" in main_qml
    sys_qml = (install_dir / "SystemPage.qml").read_text(encoding="utf-8")
    assert "onGo: host.page = 4" in sys_qml
    disp_qml = (install_dir / "DisplaysPage.qml").read_text(encoding="utf-8")
    assert "onBack: host.page = 3" in disp_qml
    assert "host.page = 5" in disp_qml
    disk_qml = (install_dir / "DiskPage.qml").read_text(encoding="utf-8")
    assert "onBack: host.page = 4" in disk_qml

    for inst_page in ("AppsPage.qml", "SystemPage.qml", "DiskPage.qml", "UserPage.qml", "SavedPage.qml"):
        text = (install_dir / inst_page).read_text(encoding="utf-8")
        assert "WasdWheel" in text, f"{inst_page} missing WasdWheel"
        assert "WasdScrollBar" in text, f"{inst_page} missing WasdScrollBar"

    # Verify display HTTP helper starts and shuts down cleanly
    sess = displayguard.DisplaySession(runner=lambda _args: subprocess.CompletedProcess(["kscreen-doctor"], 0, '{"outputs":[]}', ""))
    srv, _th, port = displayguard.start_http_server(sess, "check-token", port=0)
    try:
        assert port > 0
    finally:
        srv.shutdown()

    print("settings self-check ok")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Open WASD Settings")
    parser.add_argument("--page", default="look", help="Initial section: look, displays, or launchers")
    parser.add_argument("--preview", action="store_true", help="Open in preview mode without helpers")
    parser.add_argument("--self-check", action="store_true", help="Run built-in checks")
    args = parser.parse_args(argv)

    if args.self_check:
        self_check()
        return 0
    return launch_settings(args.page, preview=args.preview)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
