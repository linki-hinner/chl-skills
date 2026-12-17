#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mumu.py - agent-friendly CLI for driving MuMu emulator on Windows.

Wraps MuMuManager.exe + adb so an agent can do the perceive -> act -> assert
-> capture loop without re-inventing shell quoting / encoding / reconnect.

All subcommands print one JSON object on stdout (unless --json is replaced by
plain text for `ui`). Non-zero exit on failure.

Multi-agent use: every instance-touching command requires an explicit lane
(`-v N` or env MUMU_INSTANCE) and an owner (`--owner`, env MUMU_AGENT /
OPENCODE_SESSION_ID). Single-step commands require holding that lane's lease
(`lease acquire`); `run` / `record` auto-acquire it for their lifetime (or
reuse the caller's lease) and release it in finally. `lease status` shows who
holds which lane and the FIFO queue. Lease/ownership failures exit with code 3.

Run `python mumu.py -h` or `python mumu.py <cmd> -h` for usage.
"""

import argparse
import contextlib
import ctypes
import hashlib
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import xml.etree.ElementTree as ET

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
if os.name == "nt":
    from ctypes import wintypes as _wt
    _u32 = ctypes.windll.user32
    _u32.ShowWindow.argtypes = [_wt.HWND, ctypes.c_int]
    _u32.SetWindowPos.argtypes = [_wt.HWND, _wt.HWND, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    _u32.SetForegroundWindow.argtypes = [_wt.HWND]
    _u32.GetWindowRect.argtypes = [_wt.HWND, ctypes.c_void_p]
    _u32.GetClientRect.argtypes = [_wt.HWND, ctypes.c_void_p]
    _u32.GetDC.argtypes = [_wt.HWND]
    _u32.GetDC.restype = _wt.HDC
    _u32.ReleaseDC.argtypes = [_wt.HWND, _wt.HDC]
    _u32.PrintWindow.argtypes = [_wt.HWND, _wt.HDC, ctypes.c_uint]
    _u32.IsIconic.argtypes = [_wt.HWND]
    _u32.IsIconic.restype = _wt.BOOL
    _u32.IsWindowVisible.argtypes = [_wt.HWND]
    _u32.IsWindowVisible.restype = _wt.BOOL
    _g32 = ctypes.windll.gdi32
    _g32.CreateCompatibleDC.argtypes = [_wt.HDC]
    _g32.CreateCompatibleDC.restype = _wt.HDC
    _g32.CreateCompatibleBitmap.argtypes = [_wt.HDC, ctypes.c_int, ctypes.c_int]
    _g32.CreateCompatibleBitmap.restype = _wt.HBITMAP
    _g32.SelectObject.argtypes = [_wt.HDC, _wt.HGDIOBJ]
    _g32.SelectObject.restype = _wt.HGDIOBJ
    _g32.DeleteObject.argtypes = [_wt.HGDIOBJ]
    _g32.DeleteDC.argtypes = [_wt.HDC]
    _g32.GetDIBits.argtypes = [_wt.HDC, _wt.HBITMAP, ctypes.c_uint, ctypes.c_uint,
                               ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]

    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("rcMonitor", _RECT),
                    ("rcWork", _RECT), ("dwFlags", ctypes.c_uint32)]

    class _WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                    ("showCmd", ctypes.c_uint32), ("ptMinPosition", _POINT),
                    ("ptMaxPosition", _POINT), ("rcNormalPosition", _RECT)]

    _u32.GetWindowPlacement.argtypes = [_wt.HWND, ctypes.c_void_p]
    _u32.GetWindowPlacement.restype = _wt.BOOL
    _u32.EnumDisplayMonitors.argtypes = [_wt.HDC, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    _u32.EnumDisplayMonitors.restype = _wt.BOOL
    _u32.GetMonitorInfoW.argtypes = [_wt.HANDLE, ctypes.c_void_p]
    _u32.GetMonitorInfoW.restype = _wt.BOOL


def list_monitors():
    if os.name != "nt":
        return []
    mons = []
    PROC = ctypes.WINFUNCTYPE(_wt.BOOL, _wt.HANDLE, _wt.HDC, ctypes.POINTER(_RECT), ctypes.c_void_p)

    def _cb(hmon, hdc, lprect, lparam):
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if _u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            mons.append({
                "rect": [mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom],
                "work": [mi.rcWork.left, mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom],
                "primary": bool(mi.dwFlags & 1),
            })
        return True

    _u32.EnumDisplayMonitors(0, 0, PROC(_cb), 0)
    return mons


def _secondary_work_area():
    """First non-primary monitor work area (the '副屏'), or None if single screen."""
    for m in list_monitors():
        if not m["primary"]:
            return m["work"]
    return None


def _ensure_dpi_aware():
    """Use Per-Monitor-V2 DPI awareness so cross-monitor coords are physical."""
    if os.name != "nt" or _CACHE.get("dpi_aware"):
        return
    _CACHE["dpi_aware"] = True
    try:
        fn = ctypes.windll.user32.SetProcessDpiAwarenessContext
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = ctypes.c_int
        if fn(ctypes.c_void_p(-4)):          # PER_MONITOR_AWARE_V2
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _move_window_noactivate(hwnd, x, y, w=None, h=None):
    # do not activate (does not steal the user's focus). Without w/h keep
    # size; with w/h also resize (used when restoring the original rect).
    if w is None or h is None:
        _u32.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0,
                          0x0001 | 0x0004 | 0x0010)  # NOSIZE | NOZORDER | NOACTIVATE
    else:
        _u32.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h),
                          0x0004 | 0x0010)           # NOZORDER | NOACTIVATE


def _wait_window_stable(main_hwnd, render_hwnd, settle=0.8, timeout=4.0):
    """Wait until window rect + render client rect stop changing for `settle`s."""
    u = ctypes.windll.user32
    r = _RECT()
    c = _wt.RECT()
    last = None
    t0 = time.perf_counter()
    since = t0
    while True:
        u.GetWindowRect(main_hwnd, ctypes.byref(r))
        u.GetClientRect(render_hwnd, ctypes.byref(c))
        st = (bool(u.IsIconic(main_hwnd)), (r.left, r.top, r.right, r.bottom),
              (c.right, c.bottom))
        now = time.perf_counter()
        if st != last:
            last = st
            since = now
        elif now - since >= settle:
            return st
        if now - t0 >= timeout:
            return last
        time.sleep(0.02)
KEYS = {
    "back": 4, "home": 3, "enter": 66, "delete": 67, "del": 67,
    "tab": 61, "menu": 82, "power": 26, "volume_up": 24,
    "volume_down": 25, "mute": 164, "app_switch": 187,
}

_CACHE = {}


def die(msg, code=1, extra=None):
    obj = {"ok": False, "error": msg}
    if extra:
        obj.update(extra)
    print(json.dumps(obj, ensure_ascii=False))
    sys.exit(code)


def emit(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False))
    sys.exit(code)


def run(cmd, timeout=60, binary=False):
    try:
        p = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
    except FileNotFoundError:
        raise RuntimeError("executable not found: %s" % cmd[0])
    except subprocess.TimeoutExpired:
        raise RuntimeError("timeout %ss: %s" % (timeout, " ".join(cmd[:4])))
    if binary:
        return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace")
    return (p.returncode, p.stdout.decode("utf-8", "replace"),
            p.stderr.decode("utf-8", "replace"))


# --------------------------------------------------------------------------
# Locating MuMu / adb / ffmpeg
# --------------------------------------------------------------------------

def find_install():
    if "install" in _CACHE:
        return _CACHE["install"]
    cands = []
    if os.name == "nt":
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        k = winreg.OpenKey(
                            hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                            0, winreg.KEY_READ | view)
                    except OSError:
                        continue
                    i = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(k, i)
                            i += 1
                        except OSError:
                            break
                        try:
                            sk = winreg.OpenKey(k, sub)
                            dn = str(winreg.QueryValueEx(sk, "DisplayName")[0])
                            if dn.lower().startswith("mumu"):
                                loc = str(winreg.QueryValueEx(sk, "InstallLocation")[0]).strip('"')
                                if loc:
                                    cands.append(loc)
                        except OSError:
                            pass
        except Exception:
            pass
    cands += [
        r"C:\Program Files\Netease\MuMu",
        r"C:\Program Files\Netease\MuMuPlayer-12.0",
        r"C:\Program Files\Netease\MuMu Player 12",
    ]
    for c in cands:
        if c and os.path.isdir(c):
            _CACHE["install"] = c
            return c
    raise RuntimeError("MuMu install dir not found (registry + common paths)")


def find_mgr():
    if "mgr" in _CACHE:
        return _CACHE["mgr"]
    base = find_install()
    for rel in (r"nx_main\MuMuManager.exe", r"shell\MuMuManager.exe"):
        p = os.path.join(base, rel)
        if os.path.isfile(p):
            _CACHE["mgr"] = p
            return p
    raise RuntimeError("MuMuManager.exe not found under %s" % base)


def find_adb():
    """One adb binary for the whole session.

    Priority: --adb / MUMU_ADB override -> ANDROID_HOME / ANDROID_SDK_ROOT
    platform-tools -> adb on PATH -> MuMu bundled adb.
    """
    if "adb" in _CACHE:
        return _CACHE["adb"]
    override = _CACHE.get("adb_override") or os.environ.get("MUMU_ADB")
    if override:
        if os.path.isfile(override):
            _CACHE["adb"] = override
            return override
        raise RuntimeError("MUMU_ADB/--adb not a file: %s" % override)
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        base = os.environ.get(var)
        if base:
            p = os.path.join(base, "platform-tools", "adb.exe" if os.name == "nt" else "adb")
            if os.path.isfile(p):
                _CACHE["adb"] = p
                return p
    w = shutil.which("adb")
    if w:
        _CACHE["adb"] = w
        return w
    base = find_install()
    for rel in (r"nx_main\adb.exe", r"shell\adb.exe"):
        p = os.path.join(base, rel)
        if os.path.isfile(p):
            _CACHE["adb"] = p
            return p
    raise RuntimeError("adb not found; set MUMU_ADB or pass --adb")


def find_ffmpeg():
    if "ffmpeg" in _CACHE:
        return _CACHE["ffmpeg"]
    env = os.environ.get("FFMPEG")
    cands = [env] if env else []
    cands.append(shutil.which("ffmpeg"))
    if os.name == "nt":
        cands.append(r"F:\utils\ffmpeg\bin\ffmpeg.exe")
    for c in cands:
        if c and os.path.isfile(c):
            _CACHE["ffmpeg"] = c
            return c
    return None


# --------------------------------------------------------------------------
# MuMuManager + adb plumbing
# --------------------------------------------------------------------------

def mgr(*args, timeout=60):
    rc, out, err = run([find_mgr()] + [str(a) for a in args], timeout=timeout)
    return rc, out.strip(), err.strip()


def mgr_json(*args, timeout=60):
    rc, out, err = mgr(*args, timeout=timeout)
    try:
        return json.loads(out)
    except Exception:
        raise RuntimeError("MuMuManager %s -> non-JSON: %s %s" % (" ".join(map(str, args)), out[:300], err[:300]))


def instance_info(instance):
    return mgr_json("info", "-v", str(instance))


def ensure_device(instance, launch=True, timeout=240):
    info = instance_info(instance)
    if not info.get("is_android_started") or not info.get("adb_port"):
        if not launch:
            raise RuntimeError("instance %s not started" % instance)
        mgr("control", "-v", str(instance), "launch")
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(2)
            info = instance_info(instance)
            if info.get("is_android_started") and info.get("adb_port"):
                break
        else:
            raise RuntimeError("instance %s not started within %ss" % (instance, timeout))
    port = info.get("adb_port")
    host = info.get("adb_host_ip") or "127.0.0.1"
    dev = "%s:%s" % (host, port)
    adb = find_adb()
    last = ""
    for _ in range(4):
        run([adb, "connect", dev], timeout=15)
        rc, out, err = run([adb, "devices"], timeout=15)
        if re.search(r"(?m)^%s\s+device\s*$" % re.escape(dev), out):
            return dev, info
        last = (out + " " + err).strip()
        run([adb, "disconnect", dev], timeout=10)
        time.sleep(1.5)
    raise RuntimeError("adb device not ready (%s): %s" % (dev, last[:300]))


def adb_shell(dev, cmd, timeout=30, binary=False):
    adb = find_adb()
    if binary:
        return run([adb, "-s", dev, "exec-out", cmd], timeout=timeout, binary=True)
    return run([adb, "-s", dev, "shell", cmd], timeout=timeout)


def png_size(data):
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("not a PNG (got %d bytes)" % len(data))
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def screencap_bytes(dev):
    rc, out, err = adb_shell(dev, "screencap -p", timeout=30, binary=True)
    if rc != 0 or not out.startswith(b"\x89PNG"):
        raise RuntimeError("screencap failed: %s" % (err or out[:100]))
    return out


def parse_bounds(b):
    m = re.match(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", b or "")
    if not m:
        return None
    x1, y1, x2, y2 = map(int, m.groups())
    return (x1, y1, x2, y2)


def ui_nodes(dev, retries=2):
    last = ""
    for _ in range(retries + 1):
        rc, out, err = adb_shell(dev, "uiautomator dump /sdcard/window_dump.xml", timeout=30)
        if "dumped to" not in (out + err).lower():
            last = (out + err).strip()
            time.sleep(1)
            continue
        rc2, xml, err2 = adb_shell(dev, "cat /sdcard/window_dump.xml", timeout=20)
        if rc2 != 0 or "<hierarchy" not in xml:
            last = err2 or "empty dump"
            time.sleep(1)
            continue
        try:
            root = ET.fromstring(xml)
        except ET.ParseError as e:
            last = "xml parse error: %s" % e
            time.sleep(1)
            continue
        nodes = []
        for n in root.iter("node"):
            tex = (n.get("text") or "").strip()
            desc = (n.get("content-desc") or "").strip()
            clk = n.get("clickable") == "true"
            foc = n.get("focused") == "true"
            if not (tex or desc or clk or foc):
                continue
            b = parse_bounds(n.get("bounds"))
            if not b:
                continue
            cx, cy = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
            nodes.append({
                "text": tex, "desc": desc, "label": tex or desc,
                "rid": n.get("resource-id") or "",
                "cls": (n.get("class") or "").split(".")[-1],
                "clickable": clk, "focused": foc,
                "bounds": list(b), "center": [cx, cy],
            })
        return nodes
    raise RuntimeError("uiautomator dump failed: %s" % last[:300])


def sh_quote(s):
    return "'" + s.replace("'", "'\"'\"'") + "'"


def current_focus(dev):
    rc, out, err = adb_shell(
        dev, "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'", timeout=20)
    text = out + err
    m = re.search(r"mCurrentFocus=Window\{[^}]*?\s+([\w.]+)/([^}]+)\}", text)
    if m:
        return {"pkg": m.group(1), "activity": m.group(2).strip()}
    m = re.search(r"mFocusedApp=ActivityRecord\{[^}]*?\s+([\w.]+)/(\S+)", text)
    if m:
        return {"pkg": m.group(1), "activity": m.group(2).strip()}
    return {"pkg": None, "activity": None, "raw": text.strip()[:200]}


def connect_ctx(args):
    """Resolve dev + info once per command."""
    try:
        dev, info = ensure_device(args.instance, launch=not args.no_launch)
    except Exception as e:
        die(str(e))
    return dev, info


# --------------------------------------------------------------------------
# Multi-agent lanes: one MuMu instance per lane, exclusive lease + FIFO queue
# --------------------------------------------------------------------------
# Shared state lives in MUMU_LANE_DIR (default F:\agent-workbench\Workbench\
# mumu-lanes). Every agent on this machine sees the same files:
#   config.json  {"lanes": [0, 1], "default_ttl": 900}
#   state.json   live leases + waiting queue + last released holder
#   state.lock   1-byte OS file lock serialising state.json read-modify-write
# Exclusive lease is per instance. Single-step commands may only run while
# the lane is leased by the caller (lease acquire ...). `run` / `record` may
# auto-acquire the lane for their whole lifetime (or reuse the caller's own
# lease), release in finally, and queue with --wait when the lane is busy.

DEFAULT_LANES = [0, 1]
DEFAULT_LEASE_TTL = 900.0     # interactive session lease (renew / heartbeat)
AUTO_LEASE_TTL = 120.0        # run/record auto lease; crash frees within <=120s
WAIT_POLL = 1.5               # seconds between queue polls
WAITER_STALE = 15.0           # queued ticket with older last_seen is dropped
LOCK_TIMEOUT = 30.0
DEFAULT_LANE_DIR = r"F:\agent-workbench\Workbench\mumu-lanes"


class LeaseError(RuntimeError):
    def __init__(self, msg, extra=None, code=3, lost=False):
        RuntimeError.__init__(self, msg)
        self.extra = extra or {}
        self.code = code
        self.lost = lost


def lane_dir():
    env = os.environ.get("MUMU_LANE_DIR")
    if env and env.strip():
        return os.path.abspath(env.strip())
    if os.path.isdir(os.path.dirname(DEFAULT_LANE_DIR)):
        return DEFAULT_LANE_DIR
    return os.path.join(os.path.expanduser("~"), ".mumu-lanes")


def _config_path():
    return os.path.join(lane_dir(), "config.json")


def _state_path():
    return os.path.join(lane_dir(), "state.json")


def _lock_path():
    return os.path.join(lane_dir(), "state.lock")


def _default_config():
    return {"lanes": list(DEFAULT_LANES), "default_ttl": DEFAULT_LEASE_TTL}


def _read_json_file(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def _write_json_atomic(path, obj):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    # On Windows os.replace can hit a transient PermissionError when another
    # process/tool is reading the target; retry briefly.
    last = None
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:
            last = e
            time.sleep(0.05)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise last


def read_lane_config():
    cfg = _default_config()
    p = _config_path()
    if os.path.isfile(p):
        try:
            raw = _read_json_file(p)
        except Exception as e:
            raise LeaseError("lane 配置损坏 %s: %s（修正或删除后重试）" % (p, e))
        if not isinstance(raw, dict):
            raise LeaseError("lane 配置 %s 必须是 JSON 对象" % p)
        if "lanes" in raw:
            cfg["lanes"] = raw["lanes"]
        if "default_ttl" in raw:
            cfg["default_ttl"] = raw["default_ttl"]
    env_lanes = os.environ.get("MUMU_LANES")
    if env_lanes and env_lanes.strip():
        cfg["lanes"] = env_lanes
    lanes = cfg["lanes"]
    if isinstance(lanes, str):
        lanes = [x.strip() for x in lanes.split(",") if x.strip()]
    if not isinstance(lanes, list) or not lanes:
        raise LeaseError("lane 配置 lanes 必须是非空的实例号数组，如 [0, 1]")
    out = []
    for x in lanes:
        try:
            v = int(x)
        except Exception:
            raise LeaseError("lane 配置 lanes 含非整数项: %r" % (x,))
        if v < 0 or v in out:
            raise LeaseError("lane 配置 lanes 含无效或重复实例号: %r" % (lanes,))
        out.append(v)
    cfg["lanes"] = out
    try:
        ttl = float(cfg["default_ttl"])
    except Exception:
        raise LeaseError("lane 配置 default_ttl 必须是秒数")
    if ttl <= 0:
        raise LeaseError("lane 配置 default_ttl 必须 > 0")
    cfg["default_ttl"] = ttl
    return cfg


def _default_state():
    return {"version": 1, "lanes": {}, "queues": {}, "last": {}}


def _read_state():
    p = _state_path()
    if not os.path.isfile(p):
        return _default_state()
    try:
        raw = _read_json_file(p)
    except Exception as e:
        raise LeaseError("lane 状态文件损坏 %s: %s（确认无人占用后可删除该文件重建）" % (p, e), code=1)
    if not isinstance(raw, dict):
        raise LeaseError("lane 状态文件 %s 不是 JSON 对象" % p, code=1)
    st = _default_state()
    if isinstance(raw.get("lanes"), dict):
        st["lanes"] = raw["lanes"]
    if isinstance(raw.get("queues"), dict):
        st["queues"] = raw["queues"]
    if isinstance(raw.get("last"), dict):
        st["last"] = raw["last"]
    return st


def _write_state(st):
    _write_json_atomic(_state_path(), st)


@contextlib.contextmanager
def _state_mutex(timeout=LOCK_TIMEOUT):
    os.makedirs(lane_dir(), exist_ok=True)
    f = open(_lock_path(), "a+b")
    locked = False
    deadline = time.time() + timeout
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0, os.SEEK_END)
            if f.tell() == 0:
                f.write(b"\x00")
                f.flush()
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.time() >= deadline:
                        raise LeaseError("lane 状态锁等待超时（%ss）: %s" % (timeout, _lock_path()))
                    time.sleep(0.05)
        else:
            import fcntl
            while True:
                try:
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.time() >= deadline:
                        raise LeaseError("lane 状态锁等待超时（%ss）: %s" % (timeout, _lock_path()))
                    time.sleep(0.05)
        yield
    finally:
        if locked:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
        try:
            f.close()
        except Exception:
            pass


def _ensure_config_file():
    p = _config_path()
    if not os.path.isfile(p):
        _write_json_atomic(p, _default_config())


def _float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _fmt_ts(ts):
    if not ts:
        return None
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(ts)))
    except Exception:
        return None


def _lease_public(rec, now):
    expires = _float(rec.get("expires_at"))
    acquired = _float(rec.get("acquired_at"))
    return {
        "owner": rec.get("owner") or "",
        "purpose": rec.get("purpose") or "",
        "pid": rec.get("pid"),
        "host": rec.get("host") or "",
        "auto": bool(rec.get("auto")),
        "acquired_at": acquired,
        "acquired_local": _fmt_ts(acquired),
        "renewed_at": _float(rec.get("renewed_at")),
        "expires_at": expires,
        "expires_local": _fmt_ts(expires),
        "ttl": _float(rec.get("ttl")),
        "elapsed_s": round(max(0.0, now - acquired), 1),
        "remaining_s": round(max(0.0, expires - now), 1),
    }


def _queue_public(q, now):
    out = []
    for i, t in enumerate(q):
        if not isinstance(t, dict):
            continue
        enq = _float(t.get("enqueued_at"))
        out.append({
            "position": i + 1,
            "owner": t.get("owner") or "",
            "purpose": t.get("purpose") or "",
            "pid": t.get("pid"),
            "host": t.get("host") or "",
            "enqueued_at": enq,
            "enqueued_local": _fmt_ts(enq),
            "waiting_s": round(max(0.0, now - enq), 1),
        })
    return out


def _last_public(last):
    if not isinstance(last, dict) or not last:
        return None
    return {
        "owner": last.get("owner") or "",
        "purpose": last.get("purpose") or "",
        "released_at": _float(last.get("released_at")),
        "released_local": _fmt_ts(last.get("released_at")),
        "reason": last.get("reason") or "",
        "released_by": last.get("released_by") or "",
    }


def _reap_state(st, now):
    """Drop expired leases and stale queue tickets (caller holds mutex)."""
    lanes = st.setdefault("lanes", {})
    last = st.setdefault("last", {})
    for key in list(lanes.keys()):
        rec = lanes.get(key)
        if not isinstance(rec, dict) or not rec.get("owner"):
            lanes.pop(key, None)
            continue
        if _float(rec.get("expires_at")) <= now:
            last[key] = {
                "owner": rec.get("owner") or "",
                "purpose": rec.get("purpose") or "",
                "released_at": now,
                "reason": "expired",
                "released_by": "expired",
            }
            lanes.pop(key, None)
    queues = st.setdefault("queues", {})
    for key in list(queues.keys()):
        q = queues.get(key)
        if not isinstance(q, list):
            queues[key] = []
            continue
        q2 = []
        seen = set()
        for t in q:
            if not isinstance(t, dict):
                continue
            if now - _float(t.get("last_seen") or t.get("enqueued_at")) > WAITER_STALE:
                continue
            tk = t.get("ticket")
            if tk in seen:
                continue
            seen.add(tk)
            q2.append(t)
        queues[key] = q2


def _lane_status_locked(st, instance, now):
    key = str(int(instance))
    rec = st.get("lanes", {}).get(key)
    q = st.get("queues", {}).get(key) or []
    busy = isinstance(rec, dict) and bool(rec.get("owner")) and _float(rec.get("expires_at")) > now
    return {
        "instance": int(instance),
        "state": "busy" if busy else "free",
        "holder": _lease_public(rec, now) if busy else None,
        "last": _last_public(st.get("last", {}).get(key)),
        "queue": _queue_public(q, now),
    }


def _check_instance_lane(instance, cfg=None):
    cfg = cfg or read_lane_config()
    if int(instance) not in cfg["lanes"]:
        raise LeaseError(
            "实例 %d 不在排队车道里（当前车道: %s）。新增实例/改车道是全局变更，先和用户确认并改 %s 的 lanes。"
            % (int(instance), ", ".join(str(x) for x in cfg["lanes"]), _config_path()),
            extra={"lanes": cfg["lanes"], "config": _config_path()},
        )
    return cfg


def _resolve_instance(args, required=True):
    inst = getattr(args, "instance", None)
    if inst is None:
        env = os.environ.get("MUMU_INSTANCE")
        if env not in (None, ""):
            try:
                inst = int(str(env).strip())
            except ValueError:
                raise LeaseError("MUMU_INSTANCE 不是整数: %r" % env)
    if inst is None:
        if required:
            lanes = read_lane_config()["lanes"]
            raise LeaseError(
                "缺少实例号：每条命令都要显式传 -v <实例号>（当前车道: %s；也可设 MUMU_INSTANCE），不会默认落到实例 0。"
                % ", ".join(str(x) for x in lanes),
                extra={"lanes": lanes}, code=2)
        return None
    return int(inst)


def _resolve_owner(args, required=True, allow_auto=False):
    o = (getattr(args, "owner", None) or os.environ.get("MUMU_AGENT")
         or os.environ.get("OPENCODE_SESSION_ID") or "")
    o = str(o).strip()
    if o:
        return o
    if allow_auto:
        return "auto-%d" % os.getpid()
    if required:
        raise LeaseError(
            "缺少占用者标识：传 --owner <唯一标识>，或设环境变量 MUMU_AGENT（opencode 会自动用 OPENCODE_SESSION_ID）。"
            "同一会话的所有命令保持一致。")
    return ""


def _busy_error(instance, status, auto=False):
    holder = status.get("holder")
    q = status.get("queue") or []
    if holder:
        msg = ("实例 %d 正被 %s 占用（用途：%s；已用 %ss；剩余 %ss；排队 %d 人）。"
               % (int(instance), holder.get("owner"), holder.get("purpose") or "-",
                  int(holder.get("elapsed_s") or 0), int(holder.get("remaining_s") or 0), len(q)))
        if auto:
            msg += " 本次拿不到租约：可加 --wait <秒> 排队，或先用 `lease status` 看现场。"
        else:
            msg += (" 等对方 `lease release` 或用 `lease status` 看现场；排队：`lease acquire -v %d --owner <你的标识>"
                    " --purpose \"...\" --wait <秒>`。" % int(instance))
    else:
        msg = "实例 %d 当前空闲" % int(instance)
        if q:
            msg += "，但已有 %d 人排队（队首：%s）" % (len(q), q[0].get("owner"))
        msg += "。"
        if auto:
            msg += " 可加 `--wait <秒>` 排队等空位。"
        else:
            msg += (" 请先占道：`lease acquire -v %d --owner <你的标识> --purpose \"...\"`"
                    "（run/record 会自动占道）。" % int(instance))
    return LeaseError(msg, extra={"lane": status, "lane_dir": lane_dir(), "instance": int(instance)})


def lease_acquire(instance, owner, purpose="", ttl=None, wait=0.0, auto=False, progress=True):
    """Acquire (or queue for) the lane lease of `instance`.

    auto=False: interactive/session lease (`lease acquire`). It persists after
      the CLI exits, TTL defaults to config default_ttl, and re-acquiring as
      the same owner is idempotent (refreshes expiry/purpose).
    auto=True:  used by `run`/`record`. If the caller already owns the lane the
      existing lease is reused ("hold", this process will not release it);
      otherwise a temporary lease is acquired ("acquired") and the caller
      releases it in finally. TTL defaults to AUTO_LEASE_TTL.
    wait>0: queue FIFO up to `wait` seconds, printing progress to stderr.
    """
    cfg = _check_instance_lane(instance)
    if ttl is None:
        ttl = AUTO_LEASE_TTL if auto else cfg["default_ttl"]
    ttl = float(ttl)
    if ttl <= 0:
        raise LeaseError("--ttl 必须 > 0")
    wait = max(0.0, float(wait or 0.0))
    key = str(int(instance))
    ticket = uuid.uuid4().hex
    t0 = time.time()
    deadline = t0 + wait
    in_queue = False
    last_sig = None
    last_note_t = 0.0
    while True:
        now = time.time()
        outcome = None
        lane_pub = None
        position = None
        queue_len = 0
        with _state_mutex():
            _ensure_config_file()
            st = _read_state()
            _reap_state(st, now)
            lanes = st.setdefault("lanes", {})
            queues = st.setdefault("queues", {})
            lane = lanes.get(key)
            if not isinstance(lane, dict) or not lane.get("owner"):
                lane = None
            q = queues.get(key)
            if not isinstance(q, list):
                q = []
                queues[key] = q
            # Reuse an existing lease of the same owner when:
            #  - auto (run/record): only a session lease (auto=False) is
            #    reused; another auto task of the same owner still queues;
            #  - interactive (lease acquire): any lease of this owner is
            #    refreshed and becomes a session lease (auto=False).
            if lane and lane.get("owner") == owner and (not auto or not lane.get("auto")):
                q[:] = [t for t in q if not (isinstance(t, dict) and t.get("ticket") == ticket)]
                if auto:
                    # Reuse the caller's session lease; extend it by its own
                    # TTL atomically so it cannot expire while this run/record
                    # starts up, then let the heartbeat keep renewing it.
                    old_exp = _float(lane.get("expires_at"))
                    old_ttl = _float(lane.get("ttl"), DEFAULT_LEASE_TTL)
                    lane = dict(lane)
                    lane["expires_at"] = max(old_exp, now + old_ttl)
                    lane["renewed_at"] = now
                    lanes[key] = lane
                    _write_state(st)
                    outcome = ("hold", dict(lane))
                else:
                    old_exp = _float(lane.get("expires_at"))
                    old_ttl = _float(lane.get("ttl"))
                    if purpose:
                        lane["purpose"] = purpose
                    # A session lease takes over an auto lease of the same
                    # owner: the finishing run/record must not release it.
                    lane["auto"] = False
                    lane["ttl"] = max(old_ttl, ttl)
                    lane["expires_at"] = max(old_exp, now + ttl)
                    lane["renewed_at"] = now
                    lanes[key] = lane
                    _write_state(st)
                    outcome = ("already_held", dict(lane))
            else:
                if not in_queue:
                    q.append({
                        "ticket": ticket, "owner": owner, "purpose": purpose or "",
                        "pid": os.getpid(), "host": socket.gethostname(),
                        "enqueued_at": now, "last_seen": now,
                    })
                    in_queue = True
                else:
                    found = False
                    for t in q:
                        if isinstance(t, dict) and t.get("ticket") == ticket:
                            t["last_seen"] = now
                            if purpose:
                                t["purpose"] = purpose
                            found = True
                            break
                    if not found:
                        q.append({
                            "ticket": ticket, "owner": owner, "purpose": purpose or "",
                            "pid": os.getpid(), "host": socket.gethostname(),
                            "enqueued_at": now, "last_seen": now,
                        })
                head = q[0] if q else None
                if lane is None and isinstance(head, dict) and head.get("ticket") == ticket:
                    q.pop(0)
                    rec = {
                        "owner": owner, "purpose": purpose or "",
                        "pid": os.getpid(), "host": socket.gethostname(),
                        "acquired_at": now, "renewed_at": now,
                        "expires_at": now + ttl, "ttl": ttl,
                        "auto": bool(auto),
                    }
                    lanes[key] = rec
                    _write_state(st)
                    outcome = ("acquired", rec)
                else:
                    _write_state(st)
                    lane_pub = _lane_status_locked(st, instance, now)
                    queue_len = len(q)
                    for i, t in enumerate(q):
                        if isinstance(t, dict) and t.get("ticket") == ticket:
                            position = i + 1
                            break
        if outcome is not None:
            kind, rec = outcome
            res = {
                "ok": True,
                "acquired": True,
                "mode": kind,                       # acquired | already_held | hold
                "already_held": kind in ("already_held", "hold"),
                "auto": bool(auto),
                "instance": int(instance),
                "owner": owner,
                "lease": _lease_public(rec, time.time()),
                "waited_s": round(max(0.0, time.time() - t0), 2),
                "lane_dir": lane_dir(),
            }
            try:
                with _state_mutex():
                    st2 = _read_state()
                    _reap_state(st2, time.time())
                    res["lane"] = _lane_status_locked(st2, instance, time.time())
            except Exception:
                res["lane"] = None
            return res
        remaining = deadline - time.time()
        if remaining <= 0:
            with _state_mutex():
                st = _read_state()
                _reap_state(st, time.time())
                q = st.setdefault("queues", {}).setdefault(key, [])
                if isinstance(q, list):
                    q[:] = [t for t in q if not (isinstance(t, dict) and t.get("ticket") == ticket)]
                _write_state(st)
                snap = _lane_status_locked(st, instance, time.time())
            raise _busy_error(instance, snap, auto=auto)
        if progress:
            now2 = time.time()
            holder = (lane_pub or {}).get("holder")
            if holder:
                note = ("[lane %d] 排队等待：%s 正占用（用途：%s；剩余 %ss）；你的位置 %s/%s；最多再等 %ss"
                        % (int(instance), holder.get("owner"), holder.get("purpose") or "-",
                           int(holder.get("remaining_s") or 0),
                           position if position is not None else "?", queue_len,
                           int(max(0, remaining))))
            else:
                ahead = max(0, (queue_len - 1)) if queue_len else 0
                note = ("[lane %d] 排队等待：前面还有 %d 人；最多再等 %ss"
                        % (int(instance), ahead, int(max(0, remaining))))
            sig = (holder.get("owner") if holder else None, position, queue_len)
            if sig != last_sig or now2 - last_note_t >= 15.0:
                last_sig = sig
                last_note_t = now2
                try:
                    sys.stderr.write(note + "\n")
                    sys.stderr.flush()
                except Exception:
                    pass
        time.sleep(max(0.05, min(WAIT_POLL, remaining)))


def lease_renew(instance, owner, ttl=None):
    cfg = _check_instance_lane(instance)
    key = str(int(instance))
    with _state_mutex():
        _ensure_config_file()
        now = time.time()
        st = _read_state()
        _reap_state(st, now)
        lane = st.get("lanes", {}).get(key)
        if not isinstance(lane, dict) or not lane.get("owner"):
            _write_state(st)
            raise LeaseError(
                "实例 %d 的租约不存在或已过期，不能续租；请重新 lease acquire。" % int(instance),
                extra={"lane": _lane_status_locked(st, instance, now), "lane_dir": lane_dir()},
                lost=True)
        if lane.get("owner") != owner:
            _write_state(st)
            raise LeaseError(
                "不能续租实例 %d：租约属于 %s，不属于 %s。" % (int(instance), lane.get("owner"), owner),
                extra={"lane": _lane_status_locked(st, instance, now), "lane_dir": lane_dir()},
                lost=True)
        new_ttl = float(ttl) if ttl else _float(lane.get("ttl"), cfg["default_ttl"])
        if new_ttl <= 0:
            raise LeaseError("--ttl 必须 > 0")
        lane["ttl"] = new_ttl
        lane["expires_at"] = now + new_ttl
        lane["renewed_at"] = now
        st["lanes"][key] = lane
        _write_state(st)
        return {
            "ok": True, "renewed": True, "instance": int(instance), "owner": owner,
            "lease": _lease_public(lane, now), "lane_dir": lane_dir(),
        }


def lease_release(instance, owner, force=False, only_auto=False):
    _check_instance_lane(instance)
    key = str(int(instance))
    with _state_mutex():
        _ensure_config_file()
        now = time.time()
        st = _read_state()
        _reap_state(st, now)
        lane = st.get("lanes", {}).get(key)
        if not isinstance(lane, dict) or not lane.get("owner"):
            q = st.get("queues", {}).get(key)
            if isinstance(q, list) and owner:
                q[:] = [t for t in q if not (isinstance(t, dict) and t.get("owner") == owner)]
            _write_state(st)
            return {
                "ok": True, "released": False, "already_free": True, "instance": int(instance),
                "lane": _lane_status_locked(st, instance, now), "lane_dir": lane_dir(),
            }
        if only_auto and lane.get("owner") == owner and not lane.get("auto"):
            # Same owner upgraded the auto lease to a session lease while
            # run/record was still running: keep the session lease.
            _write_state(st)
            return {
                "ok": True, "released": False, "already_free": False, "kept": True,
                "reason": "lease is a session lease (not auto); kept", "instance": int(instance),
                "lane": _lane_status_locked(st, instance, now), "lane_dir": lane_dir(),
            }
        if lane.get("owner") != owner and not force:
            _write_state(st)
            raise LeaseError(
                "不能释放实例 %d：租约属于 %s（用途：%s），不属于 %s；"
                "如确认对方已退出，可用 `lease release -v %d --force`。"
                % (int(instance), lane.get("owner"), lane.get("purpose") or "-", owner or "-", int(instance)),
                extra={"lane": _lane_status_locked(st, instance, now), "lane_dir": lane_dir()})
        prev = _lease_public(lane, now)
        forced = bool(force and lane.get("owner") != owner)
        st.setdefault("last", {})[key] = {
            "owner": lane.get("owner") or "",
            "purpose": lane.get("purpose") or "",
            "released_at": now,
            "reason": "force" if forced else "released",
            "released_by": owner or ("force@" + socket.gethostname()),
        }
        st["lanes"].pop(key, None)
        _write_state(st)
        return {
            "ok": True, "released": True, "already_free": False, "forced": forced,
            "instance": int(instance), "owner": owner, "previous": prev,
            "lane": _lane_status_locked(st, instance, now), "lane_dir": lane_dir(),
        }


def lease_status_all():
    with _state_mutex():
        _ensure_config_file()
        now = time.time()
        st = _read_state()
        _reap_state(st, now)
        _write_state(st)
        cfg = read_lane_config()
        return {
            "ok": True, "now": now, "now_local": _fmt_ts(now), "lane_dir": lane_dir(),
            "config": cfg, "lanes": [_lane_status_locked(st, i, now) for i in cfg["lanes"]],
        }


class LeaseHeartbeat:
    """Renew this process's lane lease in the background while a command runs."""

    def __init__(self, instance, owner, ttl):
        self.instance = int(instance)
        self.owner = owner
        self.ttl = float(ttl)
        self.interval = max(2.0, min(30.0, self.ttl / 3.0))
        self.stop_ev = threading.Event()
        self.thread = None
        self.lost = False
        self.err = ""

    def start(self):
        if self.thread is not None:
            return
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        # Renew immediately (a session lease reused by run/record may have
        # little TTL left), then on every interval until stopped.
        while True:
            if self.stop_ev.is_set():
                return
            try:
                lease_renew(self.instance, self.owner, self.ttl)
            except LeaseError as e:
                if e.lost:
                    self.lost = True
                    break
                self.err = str(e)
            except Exception as e:
                self.err = str(e)
            if self.stop_ev.wait(self.interval):
                return

    def stop(self):
        self.stop_ev.set()
        t = self.thread
        self.thread = None
        if t is not None:
            t.join(timeout=5.0)


def require_lane_owner(instance, owner):
    """Single-step commands: lane must already be leased by `owner`."""
    _check_instance_lane(instance)
    key = str(int(instance))
    now = time.time()
    with _state_mutex():
        st = _read_state()
        _reap_state(st, now)
        lane = st.get("lanes", {}).get(key)
        status = _lane_status_locked(st, instance, now)
        ok = (isinstance(lane, dict) and lane.get("owner") == owner
              and not lane.get("auto") and _float(lane.get("expires_at")) > now)
        if ok:
            # Renew the session lease on every command that uses it.
            ttl = _float(lane.get("ttl"), DEFAULT_LEASE_TTL)
            lane = dict(lane)
            lane["expires_at"] = max(_float(lane.get("expires_at")), now + ttl)
            lane["renewed_at"] = now
            st["lanes"][key] = lane
            _write_state(st)
            return _lease_public(lane, now)
        _write_state(st)
    raise _busy_error(instance, status, auto=False)


def _safe_release(instance, owner):
    try:
        lease_release(instance, owner, force=False, only_auto=True)
    except Exception as e:
        try:
            sys.stderr.write("[lane %s] 自动释放租约失败：%s（租约会按 TTL 自动过期）\n" % (instance, e))
            sys.stderr.flush()
        except Exception:
            pass


def cmd_lease(args):
    op = args.lease_op
    if op == "status":
        emit(lease_status_all())
    inst = _resolve_instance(args, required=True)
    _check_instance_lane(inst)
    if op == "acquire":
        owner = _resolve_owner(args, required=True)
        purpose = (getattr(args, "purpose", None) or "").strip()
        res = lease_acquire(inst, owner, purpose, ttl=getattr(args, "ttl", None),
                            wait=getattr(args, "wait", 0.0) or 0.0, auto=False)
        emit(res)
    if op == "renew":
        owner = _resolve_owner(args, required=True)
        emit(lease_renew(inst, owner, ttl=getattr(args, "ttl", None)))
    if op == "release":
        force = bool(getattr(args, "force", False))
        owner = _resolve_owner(args, required=not force)
        emit(lease_release(inst, owner, force=force))


def add_global(p, sub=False):
    # Subparsers must use SUPPRESS so a global option given before the
    # subcommand (e.g. `mumu.py -v 1 shot a.png`) is not reset to default.
    kw = {"default": argparse.SUPPRESS} if sub else {"default": None}
    p.add_argument("-v", "--instance", type=int,
                   help="MuMu lane instance index (REQUIRED; or env MUMU_INSTANCE; lanes from lane config)",
                   **kw)
    kw = {"default": argparse.SUPPRESS} if sub else {"default": None}
    p.add_argument("--adb", help="adb.exe override (also MUMU_ADB env)", **kw)
    kw = {"default": argparse.SUPPRESS} if sub else {"default": False}
    p.add_argument("--no-launch", action="store_true", help="fail instead of launching a stopped instance", **kw)
    kw = {"default": argparse.SUPPRESS} if sub else {"default": None}
    p.add_argument("--owner", help="agent/session id holding the lane lease (or env MUMU_AGENT / OPENCODE_SESSION_ID)",
                   **kw)
    p.add_argument("--purpose", help="short reason shown in `lease status` and queue messages", **kw)
    kw = {"default": argparse.SUPPRESS} if sub else {"default": 0.0}
    p.add_argument("--wait", type=float,
                   help="seconds to wait in the lane FIFO queue when busy (lease acquire / run / record)", **kw)
    kw = {"default": argparse.SUPPRESS} if sub else {"default": None}
    p.add_argument("--ttl", type=float,
                   help="lease TTL seconds (session default config default_ttl; run/record default 120)", **kw)


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_doctor(args):
    res = {"ok": True}
    try:
        base = find_install()
        res["install_dir"] = base
        rc, out, _ = mgr("version")
        res["manager_version"] = out
        res["manager"] = find_mgr()
        res["adb"] = find_adb()
    except Exception as e:
        die("MuMu toolchain not found: %s" % e)
    rc, out, _ = run([res["adb"], "version"], timeout=15)
    res["adb_version"] = out.splitlines()[0].strip() if out else ""
    try:
        info = instance_info(args.instance)
    except Exception as e:
        info = {}
        res["instance_error"] = str(e)
    res["instance"] = {k: info.get(k) for k in
                       ("index", "name", "is_android_started", "player_state", "adb_port", "adb_host_ip")
                       if k in info}
    ff = find_ffmpeg()
    if ff:
        rc, out, _ = run([ff, "-hide_banner", "-version"], timeout=15)
        res["ffmpeg"] = {"path": ff, "version": (out.splitlines()[0].strip() if out else "")}
    else:
        res["ffmpeg"] = None
    if info.get("is_android_started") and info.get("adb_port"):
        try:
            dev, info = ensure_device(args.instance, launch=False)
            res["device"] = dev
            res["foreground"] = current_focus(dev)
            data = screencap_bytes(dev)
            w, h = png_size(data)
            res["screen"] = {"width": w, "height": h}
            rc, out, _ = adb_shell(dev, "df /data | tail -1", timeout=15)
            res["data_df"] = out.strip()
            rc, out, _ = adb_shell(dev, "wm size", timeout=15)
            res["wm_size"] = out.replace("\r", "").strip()
        except Exception as e:
            res["device_error"] = str(e)
    emit(res)


def cmd_ensure(args):
    try:
        dev, info = ensure_device(args.instance, launch=not args.no_launch, timeout=args.timeout)
    except Exception as e:
        die(str(e))
    emit({"ok": True, "device": dev, "adb_port": info.get("adb_port"),
          "foreground": current_focus(dev) if args.check_ui else None})


def cmd_foreground(args):
    dev, _ = connect_ctx(args)
    fg = current_focus(dev)
    emit({"ok": bool(fg.get("pkg")), "foreground": fg})


def cmd_shot(args):
    dev, _ = connect_ctx(args)
    try:
        data = screencap_bytes(dev)
        w, h = png_size(data)
        out = os.path.abspath(args.out)
        d = os.path.dirname(out)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
    except Exception as e:
        die(str(e))
    emit({"ok": True, "path": out, "width": w, "height": h, "bytes": len(data)})


def cmd_ui(args):
    dev, _ = connect_ctx(args)
    try:
        nodes = ui_nodes(dev)
    except Exception as e:
        die(str(e))
    q = args.find
    if q:
        nodes = [n for n in nodes if q in n["text"] or q in n["desc"]]
    if args.json:
        emit({"ok": True, "count": len(nodes), "nodes": nodes})
    if not nodes:
        print("(no matching nodes)")
        return
    for n in nodes:
        label = (n["label"] or n["rid"] or n["cls"]).replace("\r", "").replace("\n", "\\n")
        flags = []
        if n["clickable"]:
            flags.append("click")
        if n["focused"]:
            flags.append("focus")
        print("%s | (%d,%d) | [%d,%d][%d,%d] | %s | %s" % (
            label[:80], n["center"][0], n["center"][1],
            n["bounds"][0], n["bounds"][1], n["bounds"][2], n["bounds"][3],
            ",".join(flags) or "-", n["cls"]))


def _find_nodes(nodes, query, exact):
    if exact:
        return [n for n in nodes if n["text"].strip() == query or n["desc"].strip() == query]
    return [n for n in nodes if query in n["text"] or query in n["desc"]]


def cmd_tap_text(args):
    dev, _ = connect_ctx(args)
    try:
        nodes = ui_nodes(dev)
    except Exception as e:
        die(str(e))
    matches = _find_nodes(nodes, args.text, args.exact)
    if not matches:
        die("no node matching %r" % args.text, 2,
            {"visible": [n["label"] for n in nodes if n["label"]][:30]})
    if args.index >= len(matches):
        die("index %d out of range (%d matches)" % (args.index, len(matches)), 2)
    n = matches[args.index]
    cx, cy = n["center"]
    if args.dry_run:
        emit({"ok": True, "dry_run": True, "label": n["label"], "center": n["center"], "matches": len(matches)})
    rc, out, err = adb_shell(dev, "input tap %d %d" % (cx, cy), timeout=15)
    if rc != 0:
        die("input tap failed: %s" % (err or out))
    emit({"ok": True, "tapped": n["label"], "center": n["center"], "matches": len(matches)})


def cmd_tap(args):
    dev, _ = connect_ctx(args)
    rc, out, err = adb_shell(dev, "input tap %d %d" % (args.x, args.y), timeout=15)
    if rc != 0:
        die("input tap failed: %s" % (err or out))
    emit({"ok": True, "tap": [args.x, args.y]})


def cmd_swipe(args):
    dev, _ = connect_ctx(args)
    rc, out, err = adb_shell(
        dev, "input swipe %d %d %d %d %d" % (args.x1, args.y1, args.x2, args.y2, args.ms), timeout=20)
    if rc != 0:
        die("input swipe failed: %s" % (err or out))
    emit({"ok": True, "swipe": [args.x1, args.y1, args.x2, args.y2], "ms": args.ms})


def cmd_type(args):
    dev, _ = connect_ctx(args)
    text = args.text
    # `input text` treats %s literally on the Android 15 engine (verified), so
    # type token by token and send KEYCODE_SPACE (62) for spaces.
    parts = text.split(" ")
    for i, part in enumerate(parts):
        if i > 0:
            rc, out, err = adb_shell(dev, "input keyevent 62", timeout=15)
            if rc != 0:
                die("input space failed: %s" % (err or out).strip()[:200])
        if not part:
            continue
        rc, out, err = adb_shell(dev, "input text " + sh_quote(part), timeout=20)
        if rc != 0 or "Exception" in out + err or "Error" in out + err:
            die("input text failed: %s" % (err or out).strip()[:200])
    emit({"ok": True, "typed": text})


def cmd_key(args):
    dev, _ = connect_ctx(args)
    name = str(args.name).lower()
    code = KEYS.get(name)
    if code is None:
        if re.fullmatch(r"\d+", name):
            code = int(name)
        else:
            die("unknown key %r (known: %s)" % (args.name, ", ".join(sorted(KEYS))))
    rc, out, err = adb_shell(dev, "input keyevent %d" % code, timeout=15)
    if rc != 0:
        die("input keyevent failed: %s" % (err or out))
    emit({"ok": True, "key": name, "code": code})


def cmd_launch(args):
    dev, _ = connect_ctx(args)
    if args.activity:
        act = args.activity if "/" in args.activity else "%s/%s" % (args.pkg, args.activity)
        rc, out, err = adb_shell(
            dev, "am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n %s"
            % sh_quote(act), timeout=30)
        ok = rc == 0 and "Error" not in out and "Exception" not in out + err
    else:
        # NOTE: debug builds may ship extra LAUNCHER activities (e.g. LeakCanary)
        # and monkey can pick the wrong one; pass --activity for those apps.
        rc, out, err = adb_shell(
            dev, "monkey -p %s -c android.intent.category.LAUNCHER 1" % sh_quote(args.pkg), timeout=30)
        ok = rc == 0 and "Events injected: 1" in out
    if not ok:
        die("launch %s failed: %s" % (args.pkg, (out + err).strip()[:250]))
    fg = {}
    deadline = time.time() + 8
    while time.time() < deadline:
        fg = current_focus(dev)
        if fg.get("pkg") == args.pkg:
            break
        time.sleep(0.5)
    emit({"ok": True, "launched": args.pkg, "activity": args.activity, "foreground": fg})


def cmd_wait_text(args):
    dev, _ = connect_ctx(args)
    t0 = time.time()
    last_err = ""
    while True:
        try:
            nodes = ui_nodes(dev)
            hits = _find_nodes(nodes, args.text, args.exact)
            if hits:
                n = hits[0]
                emit({"ok": True, "found": n["label"], "center": n["center"],
                      "elapsed": round(time.time() - t0, 2)})
        except Exception as e:
            last_err = str(e)
        if time.time() - t0 >= args.timeout:
            die("text %r not found within %ss %s" % (args.text, args.timeout, last_err), 2)
        time.sleep(args.interval)


def cmd_wait_stable(args):
    dev, _ = connect_ctx(args)
    t0 = time.time()
    last_hash = None
    same_since = None
    frames = 0
    while True:
        try:
            h = hashlib.md5(screencap_bytes(dev)).hexdigest()
        except Exception as e:
            die(str(e))
        now = time.time()
        frames += 1
        if h == last_hash:
            if same_since is None:
                same_since = now
            if now - same_since >= args.settle:
                emit({"ok": True, "stable": True, "elapsed": round(now - t0, 2), "frames": frames})
        else:
            last_hash = h
            same_since = now
        if now - t0 >= args.timeout:
            emit({"ok": True, "stable": False, "elapsed": round(now - t0, 2), "frames": frames}, 0)
        time.sleep(args.interval)


def _concat_parts(ffmpeg, parts, out):
    listfile = os.path.join(os.path.dirname(parts[0]), "concat.txt")
    with open(listfile, "w", encoding="utf-8") as f:
        for p in parts:
            f.write("file '%s'\n" % p.replace("\\", "/").replace("'", "'\\''"))
    rc, o, e = run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "concat", "-safe", "0", "-i", listfile,
                    "-c", "copy", out], timeout=120)
    if rc != 0 or not os.path.isfile(out):
        raise RuntimeError("ffmpeg concat failed: %s" % (e or o).strip()[:250])


def record_adb(dev, out, duration, bitrate):
    tmpdir = tempfile.mkdtemp(prefix="mumu_rec_")
    parts = []
    try:
        remaining = float(duration)
        i = 0
        while remaining > 0.05:
            sec = min(170.0, remaining)
            remote = "/sdcard/mumu_rec_%d.mp4" % i
            cmd = "screenrecord --time-limit %d" % int(math.ceil(sec))
            if bitrate:
                cmd += " --bit-rate %d" % bitrate
            cmd += " " + remote
            rc, o, e = adb_shell(dev, cmd, timeout=int(math.ceil(sec)) + 40)
            local = os.path.join(tmpdir, "part%d.mp4" % i)
            rc2, o2, e2 = run([find_adb(), "-s", dev, "pull", remote, local], timeout=120)
            adb_shell(dev, "rm -f " + remote, timeout=15)
            if rc != 0 or rc2 != 0 or not os.path.isfile(local) or os.path.getsize(local) == 0:
                raise RuntimeError("screenrecord failed: %s %s" % ((e or o).strip()[:150], (e2 or o2).strip()[:150]))
            parts.append(local)
            remaining -= sec
            i += 1
        if len(parts) == 1:
            shutil.move(parts[0], out)
        else:
            ff = find_ffmpeg()
            if not ff:
                final = os.path.splitext(out)[0]
                for idx, p in enumerate(parts):
                    shutil.move(p, "%s.part%d.mp4" % (final, idx))
                raise RuntimeError("ffmpeg not found; kept parts as %s.partN.mp4" % final)
            _concat_parts(ff, parts, out)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


class PrintWindowCapture:
    """Capture MuMu's render window with PrintWindow(PW_RENDERFULLCONTENT).

    Works even when MuMu is covered by other windows / sits off-screen; it
    does NOT need foreground or topmost (so the user can keep working).
    If MuMu is minimized, it is restored with SW_SHOWNOACTIVATE (foreground
    window unchanged). On multi-monitor setups the restored window is moved
    to the secondary monitor (so it does not pop up over the user's primary
    work); on close it is moved back to its original position and re-minimized.
    """

    class _BIH(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                    ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                    ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                    ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32)]

    def __init__(self, instance):
        if os.name != "nt":
            raise RuntimeError("window capture is Windows-only")
        _ensure_dpi_aware()
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        info = instance_info(instance)
        main_s = info.get("main_wnd")
        ren_s = info.get("render_wnd") or main_s
        if not main_s or not ren_s:
            raise RuntimeError("instance info has no window handle")
        self.main = int(main_s, 16)
        self.hwnd = int(ren_s, 16)
        self.remin = False
        self.moved = False
        self.orig_rect = None
        if u.IsIconic(self.main):
            wp = _WINDOWPLACEMENT()
            wp.length = ctypes.sizeof(_WINDOWPLACEMENT)
            if u.GetWindowPlacement(self.main, ctypes.byref(wp)):
                rc0 = wp.rcNormalPosition
                if rc0.right > rc0.left and rc0.bottom > rc0.top:
                    self.orig_rect = (rc0.left, rc0.top, rc0.right, rc0.bottom)
            u.ShowWindow(self.main, 4)      # SW_SHOWNOACTIVATE: no focus steal
            self.remin = True
            work = _secondary_work_area()
            if self.orig_rect and work:
                # Move to the secondary monitor immediately so a minimized
                # MuMu does not pop up over the user's primary work. Crossing
                # monitors with different DPI lets Qt re-layout the window;
                # wait until window/render sizes settle before capturing.
                orig = self.orig_rect
                ow, oh = max(1, orig[2] - orig[0]), max(1, orig[3] - orig[1])
                tx = work[0] + max(0, ((work[2] - work[0]) - ow) // 2)
                ty = work[1] + max(0, ((work[3] - work[1]) - oh) // 2)
                self.moved = True
                _move_window_noactivate(self.main, tx, ty)
                _wait_window_stable(self.main, self.hwnd, 0.8, 4.0)
            else:
                _wait_window_stable(self.main, self.hwnd, 0.3, 2.0)
        if u.IsIconic(self.main) or not u.IsWindowVisible(self.hwnd):
            self.close()
            raise RuntimeError(
                "MuMu window is hidden/minimized and cannot be captured; "
                "show it once (MuMuManager control -v N show_window)")
        rc = _wt.RECT()
        u.GetClientRect(self.hwnd, ctypes.byref(rc))
        self.w, self.h = rc.right, rc.bottom
        if self.w <= 0 or self.h <= 0:
            self.close()
            raise RuntimeError("bad render window size %dx%d" % (self.w, self.h))
        self.hdc = u.GetDC(self.hwnd)
        self.mdc = g.CreateCompatibleDC(self.hdc)
        self.bmp = g.CreateCompatibleBitmap(self.hdc, self.w, self.h)
        self.old = g.SelectObject(self.mdc, self.bmp)
        self.buf = ctypes.create_string_buffer(self.w * self.h * 4)
        self.bi = self._BIH()
        self.bi.biSize = ctypes.sizeof(self._BIH)
        self.bi.biWidth = self.w
        self.bi.biHeight = -self.h         # top-down
        self.bi.biPlanes = 1
        self.bi.biBitCount = 32
        self.bi.biCompression = 0          # BI_RGB
        self.fail = 0

    def grab(self):
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        if not u.PrintWindow(self.hwnd, self.mdc, 2):   # PW_RENDERFULLCONTENT
            self.fail += 1
            return False
        g.GetDIBits(self.mdc, self.bmp, 0, self.h, self.buf, ctypes.byref(self.bi), 0)
        return True

    def _reminimize(self):
        if self.remin:
            self.remin = False
            try:
                ctypes.windll.user32.ShowWindow(self.main, 6)  # SW_MINIMIZE
                time.sleep(0.2)
            except Exception:
                pass

    def _restore_window_state(self):
        u = ctypes.windll.user32
        if self.moved and self.orig_rect:
            l, t, r, b = self.orig_rect
            ow, oh = max(1, r - l), max(1, b - t)
            try:
                # Close order matters: hide on the secondary FIRST, move the
                # hidden window back to its original primary rect, then
                # re-minimize. That way the user never sees it pop up on the
                # primary screen when recording ends.
                u.ShowWindow(self.main, 0)          # SW_HIDE
                time.sleep(0.12)
                _move_window_noactivate(self.main, l, t, ow, oh)
                time.sleep(0.9)
                rr = _RECT()
                u.GetWindowRect(self.main, ctypes.byref(rr))
                if (rr.left, rr.top, rr.right, rr.bottom) != self.orig_rect:
                    # cross-DPI move scaled the window; enforce target rect
                    _move_window_noactivate(self.main, l, t, ow, oh)
                    time.sleep(0.4)
            except Exception:
                pass
            self.moved = False
        self._reminimize()  # SW_MINIMIZE: back to taskbar-minimized, not on desktop

    def close(self):
        if getattr(self, "mdc", None):
            try:
                u, g = ctypes.windll.user32, ctypes.windll.gdi32
                g.SelectObject(self.mdc, self.old)
                g.DeleteObject(self.bmp)
                g.DeleteDC(self.mdc)
                u.ReleaseDC(self.hwnd, self.hdc)
            except Exception:
                pass
            self.mdc = None
        self._restore_window_state()


def _raw_ffmpeg_cmd(ff, w, h, fps, out):
    return [ff, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "bgra",
            "-video_size", "%dx%d" % (w, h), "-framerate", str(fps), "-i", "-",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", out]


def cmd_record(args):
    out = os.path.abspath(args.out)
    d = os.path.dirname(out)
    if d:
        os.makedirs(d, exist_ok=True)
    t0 = time.time()
    method = args.method
    if method == "auto":
        # MuMu 6.8.8.0 / Android 15 引擎实测 adb screenrecord 只出 1 帧，
        # 走 PrintWindow 只抓 MuMu 窗口（被遮挡也能录）；没有 ffmpeg 时才退回 adb。
        method = "window" if find_ffmpeg() else "adb"
    try:
        if method == "adb":
            dev, _ = ensure_device(args.instance)
            record_adb(dev, out, args.duration, args.bitrate)
            meta = {"method": "adb", "size": os.path.getsize(out)}
        else:
            rec = WindowRecorder(args.instance, out, fps=args.fps)
            if rec.thread is None and rec.proc is None:
                die(rec.err or "window capture failed to start")
            time.sleep(args.duration)
            ok = rec.stop()
            if not ok:
                die("window capture failed: %s" % (rec.err or "unknown"))
            meta = {"method": "window", "width": rec.w, "height": rec.h,
                    "size": os.path.getsize(out), "fps": rec.fps,
                    "frames": rec.frames, "failed_frames": rec.failed_frames,
                    "placed_on_secondary": rec.placed_on_secondary}
    except Exception as e:
        die(str(e))
    meta.update({"ok": True, "path": out, "duration": round(time.time() - t0, 2)})
    emit(meta)


def cmd_logs(args):
    dev, _ = connect_ctx(args)
    if args.clear:
        adb_shell(dev, "logcat -c", timeout=15)
    rc, out, err = adb_shell(dev, "logcat -d -t %d" % args.lines, timeout=30)
    if rc != 0:
        die("logcat failed: %s" % (err or out))
    text = out
    if args.filter:
        try:
            rx = re.compile(args.filter, re.IGNORECASE)
        except re.error as e:
            die("bad --filter regex: %s" % e)
        text = "\n".join(l for l in out.splitlines() if rx.search(l)) + "\n"
    outpath = os.path.abspath(args.out)
    d = os.path.dirname(outpath)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(outpath, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    emit({"ok": True, "path": outpath, "lines": len(text.splitlines()), "bytes": len(text.encode("utf-8"))})


# --------------------------------------------------------------------------
# Shared action helpers (used by `run`)
# --------------------------------------------------------------------------

def take_shot(dev, path):
    data = screencap_bytes(dev)
    w, h = png_size(data)
    path = os.path.abspath(path)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return {"path": path, "width": w, "height": h, "bytes": len(data)}


def type_text(dev, text):
    # `input text` treats %s literally on the Android 15 engine (verified), so
    # type token by token and send KEYCODE_SPACE (62) for spaces.
    parts = text.split(" ")
    for i, part in enumerate(parts):
        if i > 0:
            rc, out, err = adb_shell(dev, "input keyevent 62", timeout=15)
            if rc != 0:
                raise RuntimeError("input space failed: %s" % (err or out).strip()[:200])
        if not part:
            continue
        rc, out, err = adb_shell(dev, "input text " + sh_quote(part), timeout=20)
        if rc != 0 or "Exception" in out + err or "Error" in out + err:
            raise RuntimeError("input text failed: %s" % (err or out).strip()[:200])
    return {"typed": text}


def send_key(dev, name):
    key = str(name).lower()
    code = KEYS.get(key)
    if code is None:
        if re.fullmatch(r"\d+", key):
            code = int(key)
        else:
            raise RuntimeError("unknown key %r" % name)
    rc, out, err = adb_shell(dev, "input keyevent %d" % code, timeout=15)
    if rc != 0:
        raise RuntimeError("input keyevent failed: %s" % (err or out).strip()[:200])
    return {"key": key, "code": code}


def launch_pkg(dev, pkg, activity=None):
    if activity:
        act = activity if "/" in activity else "%s/%s" % (pkg, activity)
        rc, out, err = adb_shell(
            dev, "am start -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -n %s"
            % sh_quote(act), timeout=30)
        ok = rc == 0 and "Error" not in out and "Exception" not in out + err
    else:
        rc, out, err = adb_shell(
            dev, "monkey -p %s -c android.intent.category.LAUNCHER 1" % sh_quote(pkg), timeout=30)
        ok = rc == 0 and "Events injected: 1" in out
    if not ok:
        raise RuntimeError("launch %s failed: %s" % (pkg, (out + err).strip()[:250]))
    fg = {}
    deadline = time.time() + 8
    while time.time() < deadline:
        fg = current_focus(dev)
        if fg.get("pkg") == pkg:
            break
        time.sleep(0.5)
    return {"launched": pkg, "activity": activity, "foreground": fg}


def tap_text_node(dev, text, exact=False, index=0, dry_run=False):
    nodes = ui_nodes(dev)
    matches = _find_nodes(nodes, text, exact)
    if not matches:
        raise RuntimeError("no node matching %r (visible: %s)" % (
            text, [n["label"] for n in nodes if n["label"]][:15]))
    if index >= len(matches):
        raise RuntimeError("index %d out of range (%d matches)" % (index, len(matches)))
    n = matches[index]
    if dry_run:
        return {"dry_run": True, "label": n["label"], "center": n["center"], "matches": len(matches)}
    cx, cy = n["center"]
    rc, out, err = adb_shell(dev, "input tap %d %d" % (cx, cy), timeout=15)
    if rc != 0:
        raise RuntimeError("input tap failed: %s" % (err or out).strip()[:200])
    return {"tapped": n["label"], "center": n["center"], "matches": len(matches)}


def wait_for_text(dev, text, timeout=15, interval=1.0, exact=False):
    t0 = time.time()
    last_err = ""
    while True:
        try:
            hits = _find_nodes(ui_nodes(dev), text, exact)
            if hits:
                n = hits[0]
                return {"found": n["label"], "center": n["center"],
                        "elapsed": round(time.time() - t0, 2)}
        except Exception as e:
            last_err = str(e)
        if time.time() - t0 >= timeout:
            raise RuntimeError("text %r not found within %ss %s" % (text, timeout, last_err))
        time.sleep(interval)


def wait_until_stable(dev, timeout=30, settle=1.5, interval=0.5):
    t0 = time.time()
    last_hash = None
    same_since = None
    frames = 0
    while True:
        h = hashlib.md5(screencap_bytes(dev)).hexdigest()
        now = time.time()
        frames += 1
        if h == last_hash:
            if same_since is None:
                same_since = now
            if now - same_since >= settle:
                return {"stable": True, "elapsed": round(now - t0, 2), "frames": frames}
        else:
            last_hash = h
            same_since = now
        if now - t0 >= timeout:
            return {"stable": False, "elapsed": round(now - t0, 2), "frames": frames}
        time.sleep(interval)


def dump_logs(dev, path, lines=2000, regex=None, clear=False):
    if clear:
        adb_shell(dev, "logcat -c", timeout=15)
    rc, out, err = adb_shell(dev, "logcat -d -t %d" % lines, timeout=30)
    if rc != 0:
        raise RuntimeError("logcat failed: %s" % (err or out).strip()[:200])
    text = out
    if regex:
        rx = re.compile(regex, re.IGNORECASE)
        text = "\n".join(l for l in out.splitlines() if rx.search(l)) + "\n"
    path = os.path.abspath(path)
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return {"path": path, "lines": len(text.splitlines()), "bytes": len(text.encode("utf-8"))}


# --------------------------------------------------------------------------
# Scenario runner: steps + video + screenshots + logcat + result.md
# --------------------------------------------------------------------------

class WindowRecorder:
    """Record only MuMu's render window in a background thread.

    PrintWindow frames (BGRA) are piped to ffmpeg rawvideo stdin at a fixed
    fps; late captures duplicate the current frame so video duration stays
    real-time. Works while MuMu is covered by other windows (no topmost, no
    focus steal).
    """

    def __init__(self, instance, out, fps=30):
        self.proc = None
        self.cap = None
        self.thread = None
        self.err = ""
        self.out = out
        self.fps = max(1, int(fps))
        self.frames = 0
        self.failed_frames = 0
        self.placed_on_secondary = False
        self.w = self.h = 0
        self._t0 = time.perf_counter()
        self.stop_ev = threading.Event()
        ff = find_ffmpeg()
        if not ff:
            self.err = "ffmpeg not found"
            return
        try:
            self.cap = PrintWindowCapture(instance)
            self.placed_on_secondary = bool(self.cap.moved)
            self.w, self.h = self.cap.w, self.cap.h
            cmd = _raw_ffmpeg_cmd(ff, self.w, self.h, self.fps, out)
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
        except Exception as e:
            self.err = str(e)
            self._close_cap()
            return
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        time.sleep(0.25)
        if self.proc.poll() is not None:
            self.thread.join(timeout=3)
            self.thread = None
            self._finish_proc()
            self._close_cap()

    def _loop(self):
        cap = self.cap
        proc = self.proc
        t0 = time.perf_counter()
        emitted = 0
        while not self.stop_ev.is_set():
            if not cap.grab():
                self.failed_frames += 1
            data = cap.buf.raw
            now = time.perf_counter()
            # keep output duration == wall-clock: if capture lagged, repeat
            # the current frame; cap duplicates at 8 to avoid huge bursts.
            due = int((now - t0) * self.fps) + 1
            n = max(1, min(due - emitted, 8))
            try:
                for _ in range(n):
                    proc.stdin.write(data)
                    emitted += 1
                    self.frames = emitted
            except Exception as e:
                self.err = ("ffmpeg stdin closed: %s" % e)[:200]
                break
            delay = (t0 + emitted / float(self.fps)) - time.perf_counter()
            if delay > 0:
                self.stop_ev.wait(delay)

    def _finish_proc(self):
        if not self.proc:
            return False
        p = self.proc
        self.proc = None
        try:
            p.stdin.close()
        except Exception:
            pass
        try:
            rc = p.wait(timeout=30)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
            rc = -9
        try:
            err = p.stderr.read().decode("utf-8", "replace").strip() if p.stderr else ""
        except Exception:
            err = ""
        if err:
            self.err = (self.err + " " + err).strip()[:300]
        return (rc == 0 and os.path.isfile(self.out)
                and os.path.getsize(self.out) > 0)

    def _close_cap(self):
        if self.cap:
            try:
                self.cap.close()
            except Exception:
                pass
            self.cap = None

    def stop(self):
        if self.thread:
            self.stop_ev.set()
            self.thread.join(timeout=20)
            self.thread = None
        ok = False
        if self.proc:
            ok = self._finish_proc()
        self._close_cap()
        return ok


def cmd_run(args):
    try:
        with open(args.scenario, encoding="utf-8") as f:
            sc = json.load(f)
    except Exception as e:
        die("cannot read scenario %s: %s" % (args.scenario, e))
    steps = sc.get("steps") or []
    name = sc.get("name") or os.path.splitext(os.path.basename(args.scenario))[0]
    slug = re.sub(r"[^\w.-]+", "_", name).strip("_") or "run"
    ts = time.strftime("%Y%m%d-%H%M%S")
    if args.out:
        out = os.path.abspath(args.out)
        os.makedirs(out, exist_ok=True)
    else:
        base = os.path.abspath(os.path.join("evidence", "%s-%s" % (ts, slug)))
        cands = [base, "%s-p%d" % (base, os.getpid())]
        cands += ["%s-p%d-%d" % (base, os.getpid(), n) for n in range(1, 20)]
        out = None
        for cand in cands:
            try:
                os.makedirs(cand, exist_ok=False)
                out = cand
                break
            except FileExistsError:
                continue
        if out is None:
            die("cannot create unique evidence dir under %s" % os.path.dirname(base))
    try:
        dev, info = ensure_device(args.instance)
    except Exception as e:
        die(str(e))
    if sc.get("clear_log"):
        adb_shell(dev, "logcat -c", timeout=15)
    video_path = os.path.join(out, "video.mp4")
    rec = None
    if sc.get("record", True) and not args.no_record:
        rec = WindowRecorder(args.instance, video_path, fps=sc.get("fps", args.fps))
    results = []
    failed = None
    t_all = time.time()
    for idx, st in enumerate(steps, 1):
        act = st.get("action")
        t0 = time.time()
        detail = {}
        try:
            if act == "launch":
                pkg = st.get("package") or sc.get("package")
                if not pkg:
                    raise RuntimeError("launch needs package (scenario or step)")
                detail = launch_pkg(dev, pkg, st.get("activity", sc.get("activity")))
            elif act == "wait-text":
                detail = wait_for_text(dev, st["text"], st.get("timeout", 15),
                                       st.get("interval", 1.0), st.get("exact", False))
                if st.get("stable"):
                    detail["stable"] = wait_until_stable(dev, st.get("stable_timeout", 10), st.get("settle", 1.0))
            elif act == "wait-stable":
                detail = wait_until_stable(dev, st.get("timeout", 30), st.get("settle", 1.5), st.get("interval", 0.5))
            elif act == "shot":
                fname = st.get("file") or ("%02d_%s.png" % (idx, st["name"]) if st.get("name") else "%02d.png" % idx)
                if not fname.lower().endswith(".png"):
                    fname += ".png"
                detail = take_shot(dev, os.path.join(out, fname))
                detail["path"] = fname
            elif act == "tap-text":
                detail = tap_text_node(dev, st["text"], st.get("exact", False), st.get("index", 0), st.get("dry_run", False))
            elif act == "tap":
                rc, o, e = adb_shell(dev, "input tap %d %d" % (int(st["x"]), int(st["y"])), timeout=15)
                if rc != 0:
                    raise RuntimeError("input tap failed: %s" % (e or o).strip()[:200])
                detail = {"tap": [st["x"], st["y"]]}
            elif act == "swipe":
                rc, o, e = adb_shell(dev, "input swipe %d %d %d %d %d" % (
                    int(st["x1"]), int(st["y1"]), int(st["x2"]), int(st["y2"]), int(st.get("ms", 300))), timeout=20)
                if rc != 0:
                    raise RuntimeError("input swipe failed: %s" % (e or o).strip()[:200])
                detail = {"swipe": [st["x1"], st["y1"], st["x2"], st["y2"]]}
            elif act == "type":
                detail = type_text(dev, st["text"])
            elif act == "key":
                detail = send_key(dev, st["name"])
            elif act == "sleep":
                secs = float(st.get("seconds", st.get("ms", 0) / 1000.0 or 1))
                time.sleep(secs)
                detail = {"slept": secs}
            elif act == "foreground":
                fg = current_focus(dev)
                if st.get("expect") and fg.get("pkg") != st["expect"]:
                    raise RuntimeError("foreground %s != expected %s" % (fg.get("pkg"), st["expect"]))
                detail = {"foreground": fg}
            elif act == "logs":
                detail = dump_logs(dev, os.path.join(out, st.get("file", "logcat_step.txt")),
                                   st.get("lines", 2000), st.get("filter"), st.get("clear", False))
                detail["path"] = st.get("file", "logcat_step.txt")
            else:
                raise RuntimeError("unknown action %r" % act)
            status = "PASS"
        except Exception as e:
            status = "FAIL"
            detail = {"error": str(e)[:300]}
            failed = idx
            try:
                take_shot(dev, os.path.join(out, "99_failure.png"))
            except Exception:
                pass
        results.append({
            "index": idx, "action": act, "status": status,
            "elapsed": round(time.time() - t0, 2), "detail": detail,
        })
        if failed:
            break
    video_ok = False
    if rec:
        video_ok = rec.stop()
    log_info = None
    try:
        log_path = os.path.join(out, "logcat.txt")
        log_info = dump_logs(dev, log_path, sc.get("logcat_lines", 2000), sc.get("logcat_filter"))
        log_info["path"] = "logcat.txt"
    except Exception as e:
        log_info = {"error": str(e)[:200]}
    ok = failed is None
    passed = sum(1 for r in results if r["status"] == "PASS")

    def rel(p):
        return p if not os.path.isabs(p) else p

    md = []
    md.append("# 实机验证记录：%s" % name)
    md.append("")
    md.append("- 时间：%s" % ts)
    md.append("- 设备：%s（MuMu 实例 %s；占用者 %s）" % (
        dev, args.instance, getattr(args, "owner", "") or "-"))
    if sc.get("package"):
        md.append("- 目标 App：`%s`%s" % (
            sc["package"], (" / `%s`" % sc["activity"]) if sc.get("activity") else ""))
    md.append("- 结果：**%s**（%d/%d 步通过）" % ("PASS" if ok else "FAIL", passed, len(steps)))
    md.append("- 录屏：%s" % (("`video.mp4`（%d 字节，%d 帧 @%dfps）" % (
        os.path.getsize(video_path), rec.frames, rec.fps)) if video_ok else
        "未录制（%s）" % ((rec.err if rec else "record=false") or "unknown")))
    md.append("- 日志：`logcat.txt`%s" % (("（%d 行）" % log_info["lines"]) if log_info and "lines" in log_info else ""))
    md.append("")
    md.append("| # | 动作 | 结果 | 耗时(s) | 详情 / 产物 |")
    md.append("|---|---|---|---|---|")
    for r in results:
        det = r["detail"]
        if isinstance(det, dict):
            bits = []
            for k in ("path", "found", "tapped", "typed", "key", "stable", "error", "foreground"):
                if k in det:
                    bits.append("%s=%s" % (k, det[k]))
            if not bits:
                bits.append(json.dumps(det, ensure_ascii=False))
            det_s = "; ".join(bits)
        else:
            det_s = str(det)
        det_s = det_s.replace("|", "\\|").replace("\n", " ")
        md.append("| %d | %s | %s | %.2f | %s |" % (
            r["index"], r["action"], r["status"], r["elapsed"], det_s[:220]))
    if failed:
        md.append("")
        md.append("失败截图：`99_failure.png`")
    md.append("")
    md.append("> 由 mumu.py run 生成；证据目录：`%s`" % out)
    md_path = os.path.join(out, "result.md")
    with open(md_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md) + "\n")

    emit({
        "ok": ok, "name": name, "out_dir": out, "passed": passed,
        "total": len(steps), "failed_step": failed,
        "video": {"ok": video_ok, "path": video_path if video_ok else None,
                  "error": (rec.err if rec and not video_ok else None),
                  "frames": rec.frames if rec else None, "fps": rec.fps if rec else None,
                  "failed_frames": rec.failed_frames if rec else None,
                  "placed_on_secondary": rec.placed_on_secondary if rec else None},
        "logcat": log_info, "result_md": md_path,
        "elapsed": round(time.time() - t_all, 2), "steps": results,
    }, 0 if ok else 2)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        prog="mumu.py",
        description="Drive MuMu emulator: lease/lanes + ensure/shot/ui/tap/type/wait/record/logs/run")
    add_global(p)
    sub = p.add_subparsers(dest="command")

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        add_global(sp, sub=True)
        sp.set_defaults(func=fn)
        return sp

    sp = add("lease", cmd_lease,
             "multi-agent lane lease/queue: status | acquire | renew | release (state dir: "
             "MUMU_LANE_DIR, default F:\\agent-workbench\\Workbench\\mumu-lanes)")
    sp.add_argument("lease_op", choices=["status", "acquire", "renew", "release"])
    sp.add_argument("--force", action="store_true",
                    help="release: force free the lane (only when the holder is confirmed gone)")

    add("doctor", cmd_doctor, "check MuMu/adb/ffmpeg/instance/screen (read-only; needs your lane lease)")
    sp = add("ensure", cmd_ensure, "launch instance if needed and connect adb")
    sp.add_argument("--timeout", type=int, default=240)
    sp.add_argument("--check-ui", action="store_true")
    add("foreground", cmd_foreground, "show current foreground package/activity")

    sp = add("shot", cmd_shot, "screenshot to PNG")
    sp.add_argument("out")

    sp = add("ui", cmd_ui, "dump compact control tree (label | center | bounds | flags | class)")
    sp.add_argument("--find", default=None, help="only nodes containing this text")
    sp.add_argument("--json", action="store_true")

    sp = add("tap-text", cmd_tap_text, "tap the control whose text/content-desc matches")
    sp.add_argument("text")
    sp.add_argument("--exact", action="store_true")
    sp.add_argument("--index", type=int, default=0)
    sp.add_argument("--dry-run", action="store_true")

    sp = add("tap", cmd_tap, "tap by coordinates")
    sp.add_argument("x", type=int)
    sp.add_argument("y", type=int)

    sp = add("swipe", cmd_swipe, "swipe coordinates")
    sp.add_argument("x1", type=int)
    sp.add_argument("y1", type=int)
    sp.add_argument("x2", type=int)
    sp.add_argument("y2", type=int)
    sp.add_argument("--ms", type=int, default=300)

    sp = add("type", cmd_type, "type text into focused field (spaces -> %s)")
    sp.add_argument("text")

    sp = add("key", cmd_key, "send keyevent (back/home/enter/delete/tab/... or number)")
    sp.add_argument("name")

    sp = add("launch", cmd_launch, "launch app by package name (or explicit --activity)")
    sp.add_argument("pkg")
    sp.add_argument("--activity", default=None, help="explicit activity, e.g. .ui.main.MainActivity (needed when app has multiple LAUNCHER entries)")

    sp = add("wait-text", cmd_wait_text, "wait until text appears in UI tree")
    sp.add_argument("text")
    sp.add_argument("--timeout", type=float, default=15)
    sp.add_argument("--interval", type=float, default=1.0)
    sp.add_argument("--exact", action="store_true")

    sp = add("wait-stable", cmd_wait_stable, "wait until screen stops changing")
    sp.add_argument("--timeout", type=float, default=30)
    sp.add_argument("--settle", type=float, default=1.5)
    sp.add_argument("--interval", type=float, default=0.5)

    sp = add("record", cmd_record, "record only the MuMu window to mp4 (PrintWindow capture; no focus steal)")
    sp.add_argument("out")
    sp.add_argument("--duration", type=float, default=10)
    sp.add_argument("--method", choices=["auto", "adb", "window"], default="auto")
    sp.add_argument("--bitrate", type=int, default=6000000)
    sp.add_argument("--fps", type=int, default=30)

    sp = add("logs", cmd_logs, "dump logcat to file (optional regex filter)")
    sp.add_argument("out")
    sp.add_argument("--lines", type=int, default=2000)
    sp.add_argument("--filter", default=None)
    sp.add_argument("--clear", action="store_true")

    sp = add("run", cmd_run, "run a JSON scenario and produce evidence dir (video/screenshots/logcat/result.md)")
    sp.add_argument("scenario")
    sp.add_argument("--out", default=None, help="output dir (default evidence/<timestamp>-<name> under cwd)")
    sp.add_argument("--no-record", action="store_true", help="skip video recording")
    sp.add_argument("--fps", type=int, default=30)
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    if not getattr(args, "command", None):
        parser.print_help()
        return
    if getattr(args, "adb", None):
        _CACHE["adb_override"] = args.adb
    try:
        if args.command == "lease":
            args.func(args)
            return
        inst = _resolve_instance(args, required=True)
        args.instance = inst
        _check_instance_lane(inst)
        if args.command in ("run", "record"):
            owner = _resolve_owner(args, required=False, allow_auto=True)
            args.owner = owner
            purpose = (getattr(args, "purpose", None) or "").strip()
            if not purpose:
                if args.command == "run":
                    try:
                        with open(args.scenario, encoding="utf-8") as f:
                            sc = json.load(f)
                        purpose = str(sc.get("name") or "").strip()
                    except Exception:
                        purpose = ""
                    if not purpose:
                        purpose = os.path.splitext(os.path.basename(args.scenario))[0]
                else:
                    purpose = "record %s" % os.path.basename(args.out)
            res = lease_acquire(inst, owner, purpose, ttl=getattr(args, "ttl", None),
                                wait=getattr(args, "wait", 0.0) or 0.0, auto=True)
            hold_only = bool(res.get("already_held"))
            hb = LeaseHeartbeat(inst, owner, res["lease"].get("ttl") or AUTO_LEASE_TTL)
            hb.start()
            try:
                args.func(args)
            finally:
                hb.stop()
                if not hold_only:
                    _safe_release(inst, owner)
            return
        owner = _resolve_owner(args, required=True)
        args.owner = owner
        lease_pub = require_lane_owner(inst, owner)
        hb = LeaseHeartbeat(inst, owner, lease_pub.get("ttl") or DEFAULT_LEASE_TTL)
        hb.start()
        try:
            args.func(args)
        finally:
            hb.stop()
    except LeaseError as e:
        die(str(e), getattr(e, "code", 3), getattr(e, "extra", None) or None)


if __name__ == "__main__":
    main()
