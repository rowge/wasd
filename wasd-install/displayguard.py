#!/usr/bin/env python3
"""Cross-GPU display lock, wake watcher, and live-apply helper for WASD.

Works identically on AMD and NVIDIA on KDE Plasma / Wayland using kscreen-doctor.
Monitors are keyed to real hardware identity (EDID hash/model/serial), never port
order alone, so swapping a monitor or plugging in a TV makes the guard step aside.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PHANTOM_CONNECTOR = re.compile(r"^(?:none|unknown|virtual|fallback)(?:-\d+)?$", re.IGNORECASE)
BASIC_GRAPHICS_CMDLINE = {
    "nomodeset",
    "xdriver=vesa",
    "inst.xdriver=vesa",
    "modprobe.blacklist=amdgpu",
    "modprobe.blacklist=nvidia",
    "modprobe.blacklist=nouveau",
    "modprobe.blacklist=i915",
    "modprobe.blacklist=xe",
}
BASIC_DRM_DRIVERS = {"simple-framebuffer", "simpledrm", "efifb", "vesafb"}
DEFAULT_REVERT_SECONDS = 15.0
HZ_TOLERANCE = 0.5
HELPER_TOKEN = ""


def config_path() -> Path:
    override = os.environ.get("WASD_DISPLAY_CONFIG")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "wasd" / "display-guard.json"


def choices_path() -> Path:
    return Path(os.environ.get("WASD_CHOICES", "/etc/wasd/choices.json"))


def is_basic_graphics(
    cmdline_path: str | Path = "/proc/cmdline",
    drm_root: str | Path = "/sys/class/drm",
    gl_renderer: str | None = None,
    env: dict[str, str] | None = None,
) -> bool:
    """Return True when booted in nomodeset / simpledrm / software fallback graphics."""
    check_env = os.environ if env is None else env
    if str(check_env.get("LIBGL_ALWAYS_SOFTWARE", "")).strip() in {"1", "true", "yes"}:
        return True
    if gl_renderer:
        low = gl_renderer.lower()
        if any(tok in low for tok in ("llvmpipe", "softpipe", "swrast")):
            return True
    try:
        cmdline = Path(cmdline_path).read_text(encoding="utf-8", errors="ignore")
        tokens = {tok.strip().lower() for tok in cmdline.split() if tok.strip()}
        if tokens & BASIC_GRAPHICS_CMDLINE:
            return True
    except OSError:
        pass
    try:
        root = Path(drm_root)
        if root.is_dir():
            drivers = []
            for card in sorted(root.glob("card[0-9]*")):
                if "-" in card.name:
                    continue
                drv = card / "device" / "driver"
                if drv.exists():
                    try:
                        drivers.append(drv.resolve().name.lower())
                    except OSError:
                        pass
            if drivers and all(d in BASIC_DRM_DRIVERS for d in drivers):
                return True
    except OSError:
        pass
    return False


def parse_edid(raw: bytes) -> dict[str, str]:
    """Parse a standard 128-byte VESA EDID block into stable hardware fields."""
    if not raw or len(raw) < 128 or raw[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
        return {}
    edid_sha = hashlib.sha256(raw).hexdigest()
    mfg_word = (raw[8] << 8) | raw[9]
    c1 = chr(((mfg_word >> 10) & 0x1F) + 64)
    c2 = chr(((mfg_word >> 5) & 0x1F) + 64)
    c3 = chr((mfg_word & 0x1F) + 64)
    manufacturer = "".join(c for c in (c1, c2, c3) if "A" <= c <= "Z")
    product_code = f"{raw[10] | (raw[11] << 8):04x}"
    numeric_serial = int.from_bytes(raw[12:16], "little")
    model = ""
    serial = ""
    for offset in (54, 72, 90, 108):
        block = raw[offset : offset + 18]
        if len(block) < 18:
            continue
        if block[0] == 0 and block[1] == 0 and block[2] == 0:
            tag = block[3]
            text = block[5:18].decode("ascii", errors="ignore").split("\n")[0].strip()
            if tag == 0xFC and text and not model:
                model = text
            elif tag == 0xFF and text and not serial:
                serial = text
    if not serial and numeric_serial:
        serial = str(numeric_serial)
    return {
        "edid_sha256": edid_sha,
        "manufacturer": manufacturer,
        "product_code": product_code,
        "model": model,
        "serial": serial,
    }


def read_sysfs_edid(connector: str, drm_root: str | Path = "/sys/class/drm") -> dict[str, str]:
    """Read and parse EDID from /sys/class/drm/card*-<connector>/edid."""
    if not connector:
        return {}
    root = Path(drm_root)
    if not root.is_dir():
        return {}
    candidates = [connector]
    if connector.startswith("HDMI-") and not connector.startswith("HDMI-A-"):
        candidates.append("HDMI-A-" + connector.split("-", 1)[1])
    elif connector.startswith("HDMI-A-"):
        candidates.append("HDMI-" + connector.split("-", 2)[2])
    for name in candidates:
        for entry in sorted(root.glob(f"card*-{name}")):
            edid_file = entry / "edid"
            try:
                raw = edid_file.read_bytes()
            except OSError:
                continue
            parsed = parse_edid(raw)
            if parsed:
                return parsed
    return {}


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _parse_mode_dimensions(mode: dict[str, Any]) -> tuple[int, int]:
    size = mode.get("size")
    if isinstance(size, dict):
        w = _as_int(size.get("width"), 0)
        h = _as_int(size.get("height"), 0)
        if w > 0 and h > 0:
            return w, h
    name = str(mode.get("name") or "")
    match = re.search(r"(\d+)x(\d+)", name)
    if match:
        return int(match.group(1)), int(match.group(2))
    return 0, 0


def is_phantom_output(output: dict[str, Any], edid_info: dict[str, str] | None = None) -> bool:
    """Filter disconnected, virtual, or nameless 640x480 fallback screens."""
    if not output.get("connected", False):
        return True
    name = str(output.get("name") or "").strip()
    if not name or PHANTOM_CONNECTOR.fullmatch(name):
        return True

    edid = edid_info or {}
    has_identity = bool(
        edid.get("edid_sha256")
        or edid.get("model")
        or edid.get("serial")
        or str(output.get("edidHash") or "").strip()
        or str(output.get("model") or "").strip()
        or str(output.get("serial") or "").strip()
        or str(output.get("vendor") or "").strip()
    )

    modes = output.get("modes") or []
    dims = [_parse_mode_dimensions(m) for m in modes if isinstance(m, dict)]
    dims = [(w, h) for (w, h) in dims if w > 0 and h > 0]
    size = output.get("size") if isinstance(output.get("size"), dict) else {}
    cur_w = _as_int(size.get("width"), 0)
    cur_h = _as_int(size.get("height"), 0)

    if not has_identity:
        if dims and all(w <= 640 and h <= 480 for w, h in dims):
            return True
        if not dims and cur_w <= 640 and cur_h <= 480:
            return True
    return False


def format_hz(hz: float) -> str:
    rounded = round(hz)
    if abs(hz - rounded) <= 0.15:
        return f"{int(rounded)} Hz"
    return f"{hz:.2f} Hz"


def _hardware_id(output: dict[str, Any], edid: dict[str, str]) -> str:
    if edid.get("edid_sha256"):
        return f"edid:{edid['edid_sha256'][:16]}"
    edid_hash = str(output.get("edidHash") or "").strip()
    if edid_hash:
        return f"kscreen-edid:{edid_hash}"
    vendor = edid.get("manufacturer") or str(output.get("vendor") or "").strip()
    model = edid.get("model") or str(output.get("model") or "").strip()
    serial = edid.get("serial") or str(output.get("serial") or "").strip()
    if model or serial:
        return f"hw:{vendor}:{model}:{serial}"
    uuid = str(output.get("uuid") or "").strip()
    if uuid:
        return f"uuid:{uuid}"
    return f"connector:{str(output.get('name') or '').strip()}"


def _monitor_label(output: dict[str, Any], edid: dict[str, str]) -> str:
    model = edid.get("model") or str(output.get("model") or "").strip()
    vendor = edid.get("manufacturer") or str(output.get("vendor") or "").strip()
    connector = str(output.get("name") or "").strip()
    if model:
        if vendor and not model.upper().startswith(vendor.upper()):
            return f"{vendor} {model}"
        return model
    if vendor:
        return f"{vendor} ({connector})"
    return connector or "Monitor"


def parse_kscreen_json(
    raw_text: str,
    drm_root: str | Path = "/sys/class/drm",
) -> list[dict[str, Any]]:
    """Parse kscreen-doctor -j output into normalized real monitors sorted left-to-right."""
    cleaned = ANSI_ESCAPE.sub("", raw_text or "").strip()
    if not cleaned:
        return []
    start = cleaned.find("{")
    if start > 0:
        cleaned = cleaned[start:]
    data = json.loads(cleaned)
    outputs = data.get("outputs") if isinstance(data, dict) else []
    if not isinstance(outputs, list):
        return []

    monitors: list[dict[str, Any]] = []
    for out in outputs:
        if not isinstance(out, dict):
            continue
        connector = str(out.get("name") or "").strip()
        edid = read_sysfs_edid(connector, drm_root=drm_root)
        if is_phantom_output(out, edid):
            continue

        modes = out.get("modes") or []
        cur_mode_id = str(out.get("currentModeId") or "")
        cur_mode = None
        for m in modes:
            if isinstance(m, dict) and str(m.get("id") or "") == cur_mode_id:
                cur_mode = m
                break
        if cur_mode is None and modes:
            cur_mode = next((m for m in modes if isinstance(m, dict)), None)

        if cur_mode is not None:
            width, height = _parse_mode_dimensions(cur_mode)
            refresh_hz = _as_float(cur_mode.get("refreshRate"), 60.0)
        else:
            size = out.get("size") if isinstance(out.get("size"), dict) else {}
            width = _as_int(size.get("width"), 0)
            height = _as_int(size.get("height"), 0)
            refresh_hz = 60.0

        # Collect available refresh rates for this monitor's current resolution.
        rates_by_bucket: dict[int, dict[str, Any]] = {}
        for m in modes:
            if not isinstance(m, dict):
                continue
            mw, mh = _parse_mode_dimensions(m)
            if width > 0 and height > 0 and (mw != width or mh != height):
                continue
            hz = _as_float(m.get("refreshRate"), 0.0)
            if hz <= 0:
                continue
            bucket = int(round(hz * 10))
            if bucket not in rates_by_bucket:
                rates_by_bucket[bucket] = {
                    "mode_id": str(m.get("id") or ""),
                    "refresh_hz": round(hz, 2),
                    "label": format_hz(hz),
                    "width": mw,
                    "height": mh,
                }
        available_rates = sorted(
            rates_by_bucket.values(),
            key=lambda item: item["refresh_hz"],
            reverse=True,
        )
        if not available_rates and refresh_hz > 0:
            available_rates = [
                {
                    "mode_id": cur_mode_id,
                    "refresh_hz": round(refresh_hz, 2),
                    "label": format_hz(refresh_hz),
                    "width": width,
                    "height": height,
                }
            ]

        pos = out.get("pos") if isinstance(out.get("pos"), dict) else {}
        x = _as_int(pos.get("x"), 0)
        y = _as_int(pos.get("y"), 0)
        priority = _as_int(out.get("priority"), 0)
        primary = bool(out.get("primary")) or priority == 1

        monitors.append(
            {
                "hardware_id": _hardware_id(out, edid),
                "connector": connector,
                "label": _monitor_label(out, edid),
                "model": edid.get("model") or str(out.get("model") or "").strip(),
                "serial": edid.get("serial") or str(out.get("serial") or "").strip(),
                "enabled": bool(out.get("enabled", True)),
                "primary": primary,
                "priority": priority,
                "width": width,
                "height": height,
                "refresh_hz": round(refresh_hz, 2),
                "mode_id": cur_mode_id,
                "x": x,
                "y": y,
                "rotation": _as_int(out.get("rotation"), 1),
                "scale": round(_as_float(out.get("scale"), 1.0), 3),
                "available_rates": available_rates,
            }
        )

    monitors.sort(key=lambda m: (m["x"], m["y"], m["connector"]))
    if monitors and not any(m["primary"] for m in monitors):
        monitors[0]["primary"] = True
    return monitors


def run_kscreen_doctor(args: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess[str]:
    binary = shutil.which("kscreen-doctor") or "/usr/bin/kscreen-doctor"
    return subprocess.run(
        [binary, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def probe_displays(
    runner=run_kscreen_doctor,
    drm_root: str | Path = "/sys/class/drm",
) -> list[dict[str, Any]]:
    try:
        proc = runner(["-j"])
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        return parse_kscreen_json(proc.stdout, drm_root=drm_root)
    except (ValueError, json.JSONDecodeError):
        return []


def monitors_match_hardware(
    saved_monitors: list[dict[str, Any]],
    current_monitors: list[dict[str, Any]],
) -> bool:
    """Return True iff the exact same set of real hardware monitors is connected."""
    if not saved_monitors or not current_monitors:
        return False
    saved_ids = Counter(str(m.get("hardware_id") or "") for m in saved_monitors)
    current_ids = Counter(str(m.get("hardware_id") or "") for m in current_monitors)
    if "" in saved_ids or "" in current_ids:
        return False
    return saved_ids == current_ids


def _match_saved_to_current(
    saved_monitors: list[dict[str, Any]],
    current_monitors: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Pair each saved monitor with its live monitor by hardware_id (connector tie-break)."""
    remaining = list(current_monitors)
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for saved in saved_monitors:
        hw = str(saved.get("hardware_id") or "")
        conn = str(saved.get("connector") or "")
        match = None
        for idx, cur in enumerate(remaining):
            if str(cur.get("hardware_id") or "") == hw and str(cur.get("connector") or "") == conn:
                match = remaining.pop(idx)
                break
        if match is None:
            for idx, cur in enumerate(remaining):
                if str(cur.get("hardware_id") or "") == hw:
                    match = remaining.pop(idx)
                    break
        if match is not None:
            pairs.append((saved, match))
    return pairs


def _find_mode_arg(cur: dict[str, Any], width: int, height: int, target_hz: float) -> str:
    rates = cur.get("available_rates") or []
    best = None
    best_diff = 9999.0
    for item in rates:
        if width > 0 and height > 0:
            if _as_int(item.get("width"), width) != width or _as_int(item.get("height"), height) != height:
                continue
        diff = abs(_as_float(item.get("refresh_hz"), 0.0) - target_hz)
        if diff < best_diff:
            best_diff = diff
            best = item
    if best is not None and best_diff <= 1.5 and str(best.get("mode_id") or ""):
        return str(best["mode_id"])
    w = width or _as_int(cur.get("width"), 0)
    h = height or _as_int(cur.get("height"), 0)
    if w > 0 and h > 0:
        return f"{w}x{h}@{int(round(target_hz))}"
    return ""


def compute_restore_args(
    saved_config: dict[str, Any],
    current_monitors: list[dict[str, Any]],
) -> list[str]:
    """Compute minimal kscreen-doctor arguments needed to restore locked settings."""
    lock_refresh = bool(saved_config.get("lock_refresh", False))
    lock_layout = bool(saved_config.get("lock_layout", False))
    if not lock_refresh and not lock_layout:
        return []
    saved_monitors = saved_config.get("monitors") or []
    if not monitors_match_hardware(saved_monitors, current_monitors):
        return []

    pairs = _match_saved_to_current(saved_monitors, current_monitors)
    args: list[str] = []
    layout_drifted = False
    refresh_drifted = False

    if lock_layout:
        for saved, cur in pairs:
            if (
                bool(saved.get("enabled", True)) != bool(cur.get("enabled", True))
                or _as_int(saved.get("x"), 0) != _as_int(cur.get("x"), 0)
                or _as_int(saved.get("y"), 0) != _as_int(cur.get("y"), 0)
                or bool(saved.get("primary", False)) != bool(cur.get("primary", False))
            ):
                layout_drifted = True
                break

    if lock_refresh:
        for saved, cur in pairs:
            saved_hz = _as_float(saved.get("refresh_hz"), 0.0)
            cur_hz = _as_float(cur.get("refresh_hz"), 0.0)
            saved_w = _as_int(saved.get("width"), 0)
            saved_h = _as_int(saved.get("height"), 0)
            cur_w = _as_int(cur.get("width"), 0)
            cur_h = _as_int(cur.get("height"), 0)
            if saved_hz > 0 and (
                abs(saved_hz - cur_hz) > HZ_TOLERANCE
                or (saved_w > 0 and saved_h > 0 and (saved_w != cur_w or saved_h != cur_h))
            ):
                refresh_drifted = True
                break

    if not layout_drifted and not refresh_drifted:
        return []

    # Assign priorities cleanly: primary gets 1, remaining get 2, 3, ...
    next_prio = 2
    for saved, cur in pairs:
        conn = str(cur.get("connector") or "")
        if not conn:
            continue
        if layout_drifted:
            if bool(saved.get("enabled", True)):
                args.append(f"output.{conn}.enable")
            else:
                args.append(f"output.{conn}.disable")
            sx = _as_int(saved.get("x"), 0)
            sy = _as_int(saved.get("y"), 0)
            args.append(f"output.{conn}.position.{sx},{sy}")
            if bool(saved.get("primary", False)):
                args.append(f"output.{conn}.priority.1")
            else:
                args.append(f"output.{conn}.priority.{next_prio}")
                next_prio += 1
        if refresh_drifted:
            saved_hz = _as_float(saved.get("refresh_hz"), 0.0)
            saved_w = _as_int(saved.get("width"), _as_int(cur.get("width"), 0))
            saved_h = _as_int(saved.get("height"), _as_int(cur.get("height"), 0))
            mode_arg = _find_mode_arg(cur, saved_w, saved_h, saved_hz)
            if mode_arg:
                args.append(f"output.{conn}.mode.{mode_arg}")
    return args


def build_apply_args(
    target_monitors: list[dict[str, Any]],
    current_monitors: list[dict[str, Any]],
) -> list[str]:
    """Build kscreen-doctor arguments to apply a user's requested live layout & refresh rates."""
    pairs = _match_saved_to_current(target_monitors, current_monitors)
    if not pairs:
        return []
    args: list[str] = []
    # Compute left-to-right x coordinates cleanly if callers pass ordered monitors.
    next_prio = 2
    for target, cur in pairs:
        conn = str(cur.get("connector") or "")
        if not conn:
            continue
        args.append(f"output.{conn}.enable")
        tx = _as_int(target.get("x"), _as_int(cur.get("x"), 0))
        ty = _as_int(target.get("y"), _as_int(cur.get("y"), 0))
        args.append(f"output.{conn}.position.{tx},{ty}")
        if bool(target.get("primary", False)):
            args.append(f"output.{conn}.priority.1")
        else:
            args.append(f"output.{conn}.priority.{next_prio}")
            next_prio += 1
        target_hz = _as_float(target.get("refresh_hz"), _as_float(cur.get("refresh_hz"), 60.0))
        tw = _as_int(target.get("width"), _as_int(cur.get("width"), 0))
        th = _as_int(target.get("height"), _as_int(cur.get("height"), 0))
        mode_id = str(target.get("mode_id") or "")
        if mode_id and any(str(r.get("mode_id") or "") == mode_id for r in (cur.get("available_rates") or [])):
            args.append(f"output.{conn}.mode.{mode_id}")
        else:
            mode_arg = _find_mode_arg(cur, tw, th, target_hz)
            if mode_arg:
                args.append(f"output.{conn}.mode.{mode_arg}")
    return args


def normalize_saved_monitors(monitors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip transient UI fields and persist only clean hardware & layout fields."""
    cleaned: list[dict[str, Any]] = []
    for m in monitors:
        if not isinstance(m, dict):
            continue
        hw = str(m.get("hardware_id") or "").strip()
        conn = str(m.get("connector") or "").strip()
        if not hw or not conn:
            continue
        cleaned.append(
            {
                "hardware_id": hw,
                "connector": conn,
                "label": str(m.get("label") or conn),
                "enabled": bool(m.get("enabled", True)),
                "primary": bool(m.get("primary", False)),
                "width": _as_int(m.get("width"), 0),
                "height": _as_int(m.get("height"), 0),
                "refresh_hz": round(_as_float(m.get("refresh_hz"), 60.0), 2),
                "x": _as_int(m.get("x"), 0),
                "y": _as_int(m.get("y"), 0),
                "rotation": _as_int(m.get("rotation"), 1),
                "scale": round(_as_float(m.get("scale"), 1.0), 3),
            }
        )
    if cleaned and not any(m["primary"] for m in cleaned):
        cleaned[0]["primary"] = True
    return cleaned


def load_config(path: Path | None = None) -> dict[str, Any] | None:
    target = path or config_path()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def save_config(config: dict[str, Any], path: Path | None = None) -> Path:
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "lock_refresh": bool(config.get("lock_refresh", False)),
        "lock_layout": bool(config.get("lock_layout", False)),
        "monitors": normalize_saved_monitors(config.get("monitors") or []),
    }
    text = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".display-guard.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


def seed_config_if_needed(
    cfg_path: Path | None = None,
    choices_file: Path | None = None,
    current_monitors: list[dict[str, Any]] | None = None,
    basic_graphics: bool | None = None,
) -> dict[str, Any] | None:
    """Seed user display-guard config on first boot from /etc/wasd/choices.json or current monitors."""
    target = cfg_path or config_path()
    existing = load_config(target)
    if existing is not None:
        return existing

    is_basic = is_basic_graphics() if basic_graphics is None else basic_graphics
    c_path = choices_file or choices_path()
    if c_path.is_file():
        try:
            choices = json.loads(c_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            choices = None
        if isinstance(choices, dict) and isinstance(choices.get("displays"), dict):
            disp = choices["displays"]
            saved_mons = normalize_saved_monitors(disp.get("monitors") or [])
            lock_refresh = bool(disp.get("lock_refresh", not is_basic))
            lock_layout = bool(disp.get("lock_layout", not is_basic))
            if is_basic and disp.get("basic_graphics") is True:
                lock_refresh = False
                lock_layout = False
            if saved_mons or (not lock_refresh and not lock_layout):
                cfg = {
                    "version": 1,
                    "lock_refresh": lock_refresh,
                    "lock_layout": lock_layout,
                    "monitors": saved_mons,
                }
                save_config(cfg, target)
                return cfg

    # No installer display choices: on normal graphics, seed from current real monitors
    # so existing users upgrading to hardcore get protection out of the box.
    if not is_basic and current_monitors:
        cfg = {
            "version": 1,
            "lock_refresh": True,
            "lock_layout": True,
            "monitors": normalize_saved_monitors(current_monitors),
        }
        save_config(cfg, target)
        return cfg
    return None


class DisplaySession:
    """Manages live probing, 15-second auto-revert apply, confirm, revert, and persistence."""

    def __init__(
        self,
        runner=run_kscreen_doctor,
        cfg_path: Path | None = None,
        choices_file: Path | None = None,
        drm_root: str | Path = "/sys/class/drm",
        revert_seconds: float = DEFAULT_REVERT_SECONDS,
        basic_graphics_override: bool | None = None,
    ) -> None:
        self.runner = runner
        self.cfg_path = cfg_path or config_path()
        self.choices_file = choices_file or choices_path()
        self.drm_root = drm_root
        self.revert_seconds = revert_seconds
        self.basic_graphics_override = basic_graphics_override
        self._lock = threading.Lock()
        self._pending: dict[str, Any] | None = None
        self._timer: threading.Timer | None = None

    def _is_basic(self) -> bool:
        if self.basic_graphics_override is not None:
            return self.basic_graphics_override
        return is_basic_graphics(drm_root=self.drm_root)

    def _cancel_timer_locked(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def state(self) -> dict[str, Any]:
        monitors = probe_displays(runner=self.runner, drm_root=self.drm_root)
        basic = self._is_basic()
        cfg = load_config(self.cfg_path)
        default_lock = not basic
        with self._lock:
            pending_info = None
            if self._pending is not None:
                rem = max(0, int(round(self._pending["expires_at"] - time.monotonic())))
                pending_info = {
                    "id": self._pending["id"],
                    "secondsLeft": rem,
                }
        return {
            "basicGraphics": basic,
            "defaultLockRefresh": default_lock,
            "defaultLockLayout": default_lock,
            "lockRefresh": bool(cfg["lock_refresh"]) if cfg is not None else default_lock,
            "lockLayout": bool(cfg["lock_layout"]) if cfg is not None else default_lock,
            "configExists": cfg is not None,
            "monitors": monitors,
            "pendingRevert": pending_info,
        }

    def _live_differs(
        self,
        target_monitors: list[dict[str, Any]],
        current_monitors: list[dict[str, Any]],
    ) -> bool:
        pairs = _match_saved_to_current(target_monitors, current_monitors)
        if not pairs:
            return False
        for target, cur in pairs:
            if (
                _as_int(target.get("x"), _as_int(cur.get("x"), 0)) != _as_int(cur.get("x"), 0)
                or _as_int(target.get("y"), _as_int(cur.get("y"), 0)) != _as_int(cur.get("y"), 0)
                or bool(target.get("primary", cur.get("primary"))) != bool(cur.get("primary", False))
                or abs(_as_float(target.get("refresh_hz"), cur.get("refresh_hz", 60.0)) - _as_float(cur.get("refresh_hz"), 60.0)) > HZ_TOLERANCE
            ):
                return True
        return False

    def apply(
        self,
        target_monitors: list[dict[str, Any]],
        lock_refresh: bool,
        lock_layout: bool,
        persist: bool = True,
    ) -> dict[str, Any]:
        current = probe_displays(runner=self.runner, drm_root=self.drm_root)
        if not current:
            return {"ok": False, "error": "No connected displays detected."}

        # If live display parameters didn't change, just save lock flags & snapshot.
        if not self._live_differs(target_monitors, current):
            if persist:
                save_config(
                    {
                        "lock_refresh": lock_refresh,
                        "lock_layout": lock_layout,
                        "monitors": current,
                    },
                    self.cfg_path,
                )
            return {
                "ok": True,
                "needsConfirm": False,
                "message": "Display settings saved.",
                "state": self.state(),
            }

        apply_args = build_apply_args(target_monitors, current)
        if not apply_args:
            return {"ok": False, "error": "Could not match target displays to connected monitors."}

        proc = self.runner(apply_args)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "kscreen-doctor failed").strip()
            return {"ok": False, "error": err}

        pending_id = f"rev-{int(time.time() * 1000)}"
        expires_at = time.monotonic() + self.revert_seconds
        with self._lock:
            self._cancel_timer_locked()
            self._pending = {
                "id": pending_id,
                "previous_monitors": current,
                "target_monitors": target_monitors,
                "lock_refresh": bool(lock_refresh),
                "lock_layout": bool(lock_layout),
                "persist": bool(persist),
                "expires_at": expires_at,
            }
            timer = threading.Timer(self.revert_seconds, self._auto_revert, args=(pending_id,))
            timer.daemon = True
            self._timer = timer
            timer.start()

        return {
            "ok": True,
            "needsConfirm": True,
            "pendingId": pending_id,
            "secondsLeft": int(round(self.revert_seconds)),
            "message": "Keep these display settings?",
            "state": self.state(),
        }

    def _auto_revert(self, pending_id: str) -> None:
        self.revert(pending_id=pending_id)

    def confirm(self, pending_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            pending = self._pending
            if pending is None:
                return {"ok": False, "error": "No pending display change to confirm."}
            if pending_id and pending["id"] != pending_id:
                return {"ok": False, "error": "Pending change expired."}
            self._cancel_timer_locked()
            self._pending = None

        live = probe_displays(runner=self.runner, drm_root=self.drm_root) or pending["target_monitors"]
        if pending.get("persist", True):
            save_config(
                {
                    "lock_refresh": pending["lock_refresh"],
                    "lock_layout": pending["lock_layout"],
                    "monitors": live,
                },
                self.cfg_path,
            )
        return {
            "ok": True,
            "message": "Display settings kept.",
            "state": self.state(),
        }

    def revert(self, pending_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            pending = self._pending
            if pending is None:
                return {"ok": False, "reverted": False, "error": "No pending display change to revert."}
            if pending_id and pending["id"] != pending_id:
                return {"ok": False, "reverted": False, "error": "Pending change already finished."}
            self._cancel_timer_locked()
            self._pending = None

        prev = pending["previous_monitors"]
        live = probe_displays(runner=self.runner, drm_root=self.drm_root) or prev
        revert_args = build_apply_args(prev, live)
        if revert_args:
            self.runner(revert_args)
        return {
            "ok": True,
            "reverted": True,
            "message": "Reverted to previous display settings.",
            "state": self.state(),
        }

    def save_locks(self, lock_refresh: bool, lock_layout: bool) -> dict[str, Any]:
        live = probe_displays(runner=self.runner, drm_root=self.drm_root)
        existing = load_config(self.cfg_path) or {}
        monitors = live if live else (existing.get("monitors") or [])
        save_config(
            {
                "lock_refresh": bool(lock_refresh),
                "lock_layout": bool(lock_layout),
                "monitors": monitors,
            },
            self.cfg_path,
        )
        return {"ok": True, "message": "Display lock settings saved.", "state": self.state()}


def _authorized(handler: BaseHTTPRequestHandler, token: str) -> bool:
    if handler.client_address[0] != "127.0.0.1":
        return False
    port = handler.server.server_address[1]
    if handler.headers.get("Host", "") != f"127.0.0.1:{port}":
        return False
    if "Origin" in handler.headers:
        return False
    given = handler.headers.get("X-WASD-Token", "")
    return bool(token) and hmac.compare_digest(given, token)


def make_http_handler(session: DisplaySession, token: str):
    class DisplayHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0 or length > 262144:
                return {}
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else {}
            except (UnicodeDecodeError, ValueError, json.JSONDecodeError):
                return {}

        def do_GET(self) -> None:
            if not _authorized(self, token):
                self._send_json(403, {"ok": False, "error": "forbidden"})
                return
            if self.path == "/displays/state":
                self._send_json(200, session.state())
                return
            self._send_json(404, {"ok": False, "error": "not found"})

        def do_POST(self) -> None:
            if not _authorized(self, token):
                self._send_json(403, {"ok": False, "error": "forbidden"})
                return
            data = self._read_json()
            if self.path == "/displays/apply":
                res = session.apply(
                    target_monitors=data.get("monitors") or [],
                    lock_refresh=bool(data.get("lockRefresh", True)),
                    lock_layout=bool(data.get("lockLayout", True)),
                    persist=bool(data.get("persist", True)),
                )
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/displays/confirm":
                res = session.confirm(pending_id=data.get("pendingId"))
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/displays/revert":
                res = session.revert(pending_id=data.get("pendingId"))
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/displays/save":
                res = session.save_locks(
                    lock_refresh=bool(data.get("lockRefresh", True)),
                    lock_layout=bool(data.get("lockLayout", True)),
                )
                self._send_json(200, res)
                return
            self._send_json(404, {"ok": False, "error": "not found"})

    return DisplayHandler


def start_http_server(
    session: DisplaySession,
    token: str,
    port: int = 0,
) -> tuple[ThreadingHTTPServer, threading.Thread, int]:
    server = ThreadingHTTPServer(("127.0.0.1", port), make_http_handler(session, token))
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, bound_port


def restore_once(
    runner=run_kscreen_doctor,
    cfg_path: Path | None = None,
    choices_file: Path | None = None,
    drm_root: str | Path = "/sys/class/drm",
    basic_graphics: bool | None = None,
) -> bool:
    """Check current displays against saved config and restore if locked settings drifted."""
    current = probe_displays(runner=runner, drm_root=drm_root)
    cfg = seed_config_if_needed(
        cfg_path=cfg_path,
        choices_file=choices_file,
        current_monitors=current,
        basic_graphics=basic_graphics,
    )
    if cfg is None or not current:
        return False
    args = compute_restore_args(cfg, current)
    if not args:
        return False
    proc = runner(args)
    return proc.returncode == 0


def watch_loop() -> int:
    """Run the lightweight user daemon watching wake, unlock, and DRM hotplug events."""
    trigger = threading.Event()
    stop = threading.Event()

    # Wait briefly at graphical-session start for KWin to settle, then seed/restore once.
    time.sleep(2.0)
    restore_once()

    def _pump(cmd: list[str], matcher) -> None:
        while not stop.is_set():
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
            except OSError:
                return
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    if stop.is_set():
                        break
                    if matcher(line):
                        trigger.set()
            finally:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    pass
            if not stop.is_set():
                time.sleep(3.0)

    watchers: list[tuple[list[str], Any]] = []
    if shutil.which("dbus-monitor"):
        watchers.append(
            (
                [
                    "dbus-monitor",
                    "--system",
                    "type='signal',interface='org.freedesktop.login1.Manager',member='PrepareForSleep'",
                ],
                lambda line: "boolean false" in line,
            )
        )
        watchers.append(
            (
                [
                    "dbus-monitor",
                    "--session",
                    "type='signal',interface='org.freedesktop.ScreenSaver',member='ActiveChanged'",
                ],
                lambda line: "boolean false" in line,
            )
        )
    if shutil.which("udevadm"):
        watchers.append(
            (
                ["udevadm", "monitor", "--udev", "--subsystem-match=drm"],
                lambda line: "change" in line or "add" in line,
            )
        )

    for cmd, matcher in watchers:
        t = threading.Thread(target=_pump, args=(cmd, matcher), daemon=True)
        t.start()

    last_applied = 0.0
    try:
        while not stop.is_set():
            fired = trigger.wait(timeout=60.0)
            if not fired:
                continue
            trigger.clear()
            if time.monotonic() - last_applied < 5.0:
                continue
            # DisplayPort wake handshake settle + retries if monitors are still waking up.
            for delay in (2.5, 2.0, 2.0):
                time.sleep(delay)
                if restore_once():
                    last_applied = time.monotonic()
                    break
                # If hardware already matches and didn't drift, stop retrying early.
                cfg = load_config()
                cur = probe_displays()
                if cfg and cur and monitors_match_hardware(cfg.get("monitors") or [], cur):
                    if not compute_restore_args(cfg, cur):
                        break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
    return 0


def _fake_edid(mfg: str, product: int, serial_num: int, model_name: str, serial_str: str = "") -> bytes:
    """Build a valid 128-byte VESA EDID block for unit tests."""
    buf = bytearray(128)
    buf[0:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    m = mfg.upper().ljust(3, "A")
    word = ((ord(m[0]) - 64) << 10) | ((ord(m[1]) - 64) << 5) | (ord(m[2]) - 64)
    buf[8] = (word >> 8) & 0xFF
    buf[9] = word & 0xFF
    buf[10] = product & 0xFF
    buf[11] = (product >> 8) & 0xFF
    buf[12:16] = serial_num.to_bytes(4, "little")
    # Descriptor 1: Monitor Name (0xFC)
    buf[54:59] = b"\x00\x00\x00\xfc\x00"
    name_bytes = (model_name[:12] + "\n").encode("ascii")
    buf[59 : 59 + len(name_bytes)] = name_bytes
    if serial_str:
        buf[72:77] = b"\x00\x00\x00\xff\x00"
        ser_bytes = (serial_str[:12] + "\n").encode("ascii")
        buf[77 : 77 + len(ser_bytes)] = ser_bytes
    return bytes(buf)


def self_check() -> None:
    import urllib.error
    import urllib.request

    # 1. EDID parsing
    edid_bytes = _fake_edid("AUS", 0x2701, 123456, "VG27AQ", "SN9988")
    parsed_edid = parse_edid(edid_bytes)
    assert parsed_edid["manufacturer"] == "AUS", parsed_edid
    assert parsed_edid["model"] == "VG27AQ", parsed_edid
    assert parsed_edid["serial"] == "SN9988", parsed_edid
    assert len(parsed_edid["edid_sha256"]) == 64

    # 2. Basic graphics detection (nomodeset, simpledrm, llvmpipe vs normal GPU)
    with tempfile.TemporaryDirectory(prefix="wasd-dg-test-") as td:
        tmp = Path(td)
        cmd_nomode = tmp / "cmdline_nomode"
        cmd_nomode.write_text("quiet splash nomodeset\n")
        cmd_normal = tmp / "cmdline_normal"
        cmd_normal.write_text("quiet splash\n")
        assert is_basic_graphics(cmdline_path=cmd_nomode, drm_root=tmp / "nodrm", env={}) is True
        assert is_basic_graphics(cmdline_path=cmd_normal, drm_root=tmp / "nodrm", env={}) is False
        assert is_basic_graphics(cmdline_path=cmd_normal, drm_root=tmp / "nodrm", gl_renderer="llvmpipe (LLVM 19)", env={}) is True
        assert is_basic_graphics(cmdline_path=cmd_normal, drm_root=tmp / "nodrm", env={"LIBGL_ALWAYS_SOFTWARE": "1"}) is True

        # Fake simpledrm sysfs driver
        drm_simple = tmp / "drm_simple"
        drv_target = tmp / "drivers" / "simple-framebuffer"
        drv_target.mkdir(parents=True)
        (drm_simple / "card0" / "device").mkdir(parents=True)
        (drm_simple / "card0" / "device" / "driver").symlink_to(drv_target)
        assert is_basic_graphics(cmdline_path=cmd_normal, drm_root=drm_simple, env={}) is True

        # Fake amdgpu sysfs driver -> NOT basic graphics
        drm_amd = tmp / "drm_amd"
        amd_target = tmp / "drivers" / "amdgpu"
        amd_target.mkdir(parents=True)
        (drm_amd / "card0" / "device").mkdir(parents=True)
        (drm_amd / "card0" / "device" / "driver").symlink_to(amd_target)
        assert is_basic_graphics(cmdline_path=cmd_normal, drm_root=drm_amd, env={}) is False

        # Fake sysfs EDIDs for two real monitors
        (drm_amd / "card0-DP-1").mkdir(parents=True)
        (drm_amd / "card0-DP-1" / "edid").write_bytes(edid_bytes)
        edid_dell = _fake_edid("DEL", 0x4200, 654321, "U2723QE", "DEL777")
        (drm_amd / "card0-HDMI-A-1").mkdir(parents=True)
        (drm_amd / "card0-HDMI-A-1" / "edid").write_bytes(edid_dell)

        # 3. KScreen JSON parsing + NVIDIA 640x480 phantom screen filtering + ANSI stripping
        sample_kscreen = "\x1b[0m" + json.dumps(
            {
                "outputs": [
                    {
                        "id": 1,
                        "name": "DP-1",
                        "connected": True,
                        "enabled": True,
                        "priority": 1,
                        "pos": {"x": 0, "y": 0},
                        "size": {"width": 2560, "height": 1440},
                        "currentModeId": "m144",
                        "modes": [
                            {"id": "m144", "name": "2560x1440@144", "size": {"width": 2560, "height": 1440}, "refreshRate": 143.97},
                            {"id": "m120", "name": "2560x1440@120", "size": {"width": 2560, "height": 1440}, "refreshRate": 120.0},
                            {"id": "m60", "name": "2560x1440@60", "size": {"width": 2560, "height": 1440}, "refreshRate": 59.95},
                            {"id": "m1080", "name": "1920x1080@60", "size": {"width": 1920, "height": 1080}, "refreshRate": 60.0},
                        ],
                    },
                    {
                        "id": 2,
                        "name": "HDMI-A-1",
                        "connected": True,
                        "enabled": True,
                        "priority": 2,
                        "pos": {"x": 2560, "y": 0},
                        "size": {"width": 3840, "height": 2160},
                        "currentModeId": "h60",
                        "modes": [
                            {"id": "h60", "name": "3840x2160@60", "size": {"width": 3840, "height": 2160}, "refreshRate": 60.0},
                        ],
                    },
                    # Phantom NVIDIA DP wake 640x480 nameless screen
                    {
                        "id": 3,
                        "name": "DP-2",
                        "connected": True,
                        "enabled": True,
                        "priority": 3,
                        "pos": {"x": 0, "y": 0},
                        "size": {"width": 640, "height": 480},
                        "currentModeId": "p640",
                        "modes": [
                            {"id": "p640", "name": "640x480@60", "size": {"width": 640, "height": 480}, "refreshRate": 60.0},
                        ],
                    },
                    # Phantom None-1 connector
                    {
                        "id": 4,
                        "name": "None-1",
                        "connected": True,
                        "enabled": True,
                        "pos": {"x": 0, "y": 0},
                        "size": {"width": 1024, "height": 768},
                        "modes": [],
                    },
                    # Disconnected output
                    {
                        "id": 5,
                        "name": "DP-3",
                        "connected": False,
                        "enabled": False,
                        "modes": [],
                    },
                ]
            }
        )
        mons = parse_kscreen_json(sample_kscreen, drm_root=drm_amd)
        assert len(mons) == 2, f"expected 2 real monitors, got {len(mons)}: {mons}"
        assert mons[0]["connector"] == "DP-1"
        assert mons[0]["label"] == "AUS VG27AQ"
        assert mons[0]["primary"] is True
        assert [r["label"] for r in mons[0]["available_rates"]] == ["144 Hz", "120 Hz", "60 Hz"]
        assert mons[1]["connector"] == "HDMI-A-1"
        assert mons[1]["label"] == "DEL U2723QE"

        # 4. Hardware identity matching & step-aside
        saved_cfg = {
            "lock_refresh": True,
            "lock_layout": True,
            "monitors": normalize_saved_monitors(mons),
        }
        assert monitors_match_hardware(saved_cfg["monitors"], mons) is True
        assert compute_restore_args(saved_cfg, mons) == []

        # Swapped monitor on DP-1 (different hardware_id) -> guard steps aside!
        swapped = [dict(mons[0], hardware_id="edid:differentmonitor00"), dict(mons[1])]
        assert monitors_match_hardware(saved_cfg["monitors"], swapped) is False
        assert compute_restore_args(saved_cfg, swapped) == []

        # Extra TV plugged in -> guard steps aside!
        with_tv = [*mons, dict(mons[1], hardware_id="edid:livingroomtv1234", connector="HDMI-A-2")]
        assert monitors_match_hardware(saved_cfg["monitors"], with_tv) is False
        assert compute_restore_args(saved_cfg, with_tv) == []

        # 5. Scrambled after wake: DP-1 dropped to 60 Hz & monitors swapped left/right
        scrambled = [
            dict(mons[1], x=0, primary=True),
            dict(mons[0], x=3840, primary=False, refresh_hz=60.0, mode_id="m60"),
        ]
        # Both locked -> restores layout AND 144 Hz mode
        both_args = compute_restore_args(saved_cfg, scrambled)
        assert "output.DP-1.position.0,0" in both_args, both_args
        assert "output.DP-1.priority.1" in both_args, both_args
        assert "output.DP-1.mode.m144" in both_args, both_args
        assert "output.HDMI-A-1.position.2560,0" in both_args, both_args

        # Lock refresh only -> restores mode only, does NOT touch layout
        ref_only = compute_restore_args({**saved_cfg, "lock_layout": False}, scrambled)
        assert "output.DP-1.mode.m144" in ref_only, ref_only
        assert not any(".position." in a for a in ref_only), ref_only

        # Lock layout only -> restores layout only, does NOT touch refresh rate
        lay_only = compute_restore_args({**saved_cfg, "lock_refresh": False}, scrambled)
        assert "output.DP-1.position.0,0" in lay_only, lay_only
        assert not any(".mode." in a for a in lay_only), lay_only

        # 6. First-boot seeding from choices.json
        cfg_file = tmp / "user-config" / "display-guard.json"
        ch_file = tmp / "choices.json"
        ch_file.write_text(
            json.dumps(
                {
                    "displays": {
                        "lock_refresh": True,
                        "lock_layout": False,
                        "monitors": normalize_saved_monitors(mons),
                    }
                }
            )
        )
        seeded = seed_config_if_needed(cfg_path=cfg_file, choices_file=ch_file, current_monitors=mons, basic_graphics=False)
        assert seeded is not None and seeded["lock_refresh"] is True and seeded["lock_layout"] is False
        assert cfg_file.is_file()

        # 7. Auto-revert & confirm via DisplaySession + HTTP auth
        kscreen_calls: list[list[str]] = []
        current_json = [sample_kscreen]

        def fake_runner(args: list[str]) -> subprocess.CompletedProcess[str]:
            kscreen_calls.append(list(args))
            if args == ["-j"]:
                return subprocess.CompletedProcess(["kscreen-doctor", *args], 0, current_json[0], "")
            return subprocess.CompletedProcess(["kscreen-doctor", *args], 0, "", "")

        sess_cfg = tmp / "sess-config.json"
        session = DisplaySession(
            runner=fake_runner,
            cfg_path=sess_cfg,
            drm_root=drm_amd,
            revert_seconds=0.2,
            basic_graphics_override=False,
        )
        st = session.state()
        assert st["defaultLockRefresh"] is True and st["defaultLockLayout"] is True

        # Apply 120 Hz -> let 0.2s auto-revert fire!
        changed = [dict(mons[0], refresh_hz=120.0, mode_id="m120"), dict(mons[1])]
        res = session.apply(changed, lock_refresh=True, lock_layout=True)
        assert res["ok"] is True and res["needsConfirm"] is True
        time.sleep(0.35)
        assert any("output.DP-1.mode.m144" in c for c in kscreen_calls), f"auto-revert did not restore 144Hz: {kscreen_calls}"
        assert not sess_cfg.exists(), "auto-reverted apply must not persist config"

        # Apply 120 Hz -> confirm before timeout -> persists config!
        res2 = session.apply(changed, lock_refresh=True, lock_layout=False)
        assert res2["ok"] is True and res2["needsConfirm"] is True
        conf = session.confirm(res2["pendingId"])
        assert conf["ok"] is True
        assert sess_cfg.is_file()
        persisted = load_config(sess_cfg)
        assert persisted is not None and persisted["lock_refresh"] is True and persisted["lock_layout"] is False

        # HTTP server auth + endpoints
        token = "test-secret-token-123"
        server, _thread, port = start_http_server(session, token)
        try:
            # Unauthorized rejected
            for bad_headers in ({}, {"X-WASD-Token": "wrong"}, {"X-WASD-Token": token, "Origin": "https://evil.example"}):
                req = urllib.request.Request(f"http://127.0.0.1:{port}/displays/state", headers=bad_headers)
                try:
                    urllib.request.urlopen(req, timeout=2)
                    raise AssertionError(f"expected 403 for {bad_headers}")
                except urllib.error.HTTPError as err:
                    assert err.code == 403
            # Authorized succeeds
            req = urllib.request.Request(f"http://127.0.0.1:{port}/displays/state", headers={"X-WASD-Token": token})
            with urllib.request.urlopen(req, timeout=2) as resp:
                assert resp.status == 200
                body = json.loads(resp.read().decode("utf-8"))
                assert len(body["monitors"]) == 2
        finally:
            server.shutdown()

    print("displayguard self-check ok")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="WASD Display Guard")
    parser.add_argument("--self-check", action="store_true", help="Run built-in unit & integration tests")
    parser.add_argument("--watch", action="store_true", help="Run the wake/unlock/hotplug watcher daemon")
    parser.add_argument("--restore-once", action="store_true", help="Check and restore displays once")
    parser.add_argument("--state", action="store_true", help="Print current display state as JSON")
    parser.add_argument("--serve", action="store_true", help="Run local authenticated HTTP helper")
    parser.add_argument("--port-file", default="", help="Write bound HTTP port to this file")
    args = parser.parse_args(argv)

    if args.self_check:
        self_check()
        return 0
    if args.state:
        print(json.dumps(DisplaySession().state(), indent=2))
        return 0
    if args.restore_once:
        restore_once()
        return 0
    if args.watch:
        return watch_loop()
    if args.serve:
        token = os.environ.get("WASD_HELPER_TOKEN", "")
        if not token:
            print("WASD_HELPER_TOKEN is required for --serve", file=sys.stderr)
            return 2
        session = DisplaySession()
        server, _thread, port = start_http_server(session, token, port=0)
        if args.port_file:
            pf = Path(args.port_file)
            pf.write_text(f"{port}\n", encoding="utf-8")
        else:
            print(port, flush=True)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
