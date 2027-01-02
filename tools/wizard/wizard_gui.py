#!/usr/bin/env python3
"""
SteamOS-q3 Setup Wizard (GUI)
=============================

A self-contained windowed front-end for the SteamOS-q3 installer.

- It does NOT unlock or root anything. It checks the headset, and if it isn't
  bootloader-unlocked + rooted it points you to the official projects.
- It can fetch ALL the project files itself from the newest GitHub release
  (the installer code + the SteamOS parts), so an end user needs only this exe.
- If the installer already sits next to the exe (installer/setup.py), it uses
  that instead of downloading.
- It drives the real installer steps with their confirmations:
      Download files  = pull newest release from GitHub (code + parts)
      Install         = prepare + install
      Test boot       = try
      Enable app      = enable
      Update          = update (then Test boot and Enable app again)
      Uninstall       = remove

Build a windowed single-file exe on Windows (from the wizard folder):
    pip install pyinstaller
    pyinstaller --onefile --windowed --name SteamOS-q3-Setup wizard_gui.py

The installer still needs Python present on the machine to run its steps.
"""

import hashlib
import io
import json
import os
import queue
import re
import shutil
import subprocess
import gzip
import struct
import zlib
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
import zipfile
from tkinter import ttk, messagebox, scrolledtext, simpledialog

# ---- project / release ----------------------------------------------------
OWNER_REPO   = "GreenSurge/SteamOS-q3"
API_RELEASES = f"https://api.github.com/repos/{OWNER_REPO}/releases?per_page=30"
DL_PREFIX    = f"https://github.com/{OWNER_REPO}/releases/download/"
AGENT        = {"User-Agent": "SteamOS-q3-installer"}
UNLOCK_GUIDE = "https://github.com/GoshaByte/Quest3Unlocker"
MAGISK_GUIDE = "https://github.com/Lumince/singularity-Magisk"
TOOLS_PAGE   = "https://developer.android.com/tools/releases/platform-tools"
PYTHON_PAGE  = "https://www.python.org/downloads/"
STEAMOS_DIR  = "/data/steamos"
PARTS = "Image modules.tar.gz q2gl.tar.gz ufs.tar q3disk q3setup picture q3stone SteamOS.apk".split()

# Confirmation phrases the installer asks for (see setup.py `ask(...)`).
AGREE, FLASH, DELETE = "I have read the disclaimer", "switch the startup", "delete SteamOS"


_python = None


def python_works(command):
    """Windows has a fake python.exe that only opens the Store: ask it."""
    try:
        said = subprocess.run([command, "-c", "import sys; print(sys.version_info >= (3, 10))"],
                              capture_output=True, text=True, check=False, timeout=30, **_no_window())
    except (OSError, subprocess.SubprocessError):
        return False
    return said.returncode == 0 and "True" in said.stdout


def python_cmd():
    """Interpreter to run the installer with. When frozen, sys.executable is
    THIS exe, so find a real Python instead of re-launching ourselves.
    None when this PC has none."""
    global _python
    if not getattr(sys, "frozen", False):
        return sys.executable
    if _python is None:
        places = [shutil.which(name) for name in ("python", "python3")]
        for top in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python"),
                    os.environ.get("ProgramFiles", "")):
            if os.path.isdir(top):
                places += [os.path.join(top, d, "python.exe")
                           for d in sorted(os.listdir(top), reverse=True) if d.startswith("Python3")]
        _python = next((c for c in places if c and os.path.isfile(c) and python_works(c)), None)
    return _python


def find_tools():
    """adb and fastboot (Google's platform-tools): on PATH, next to this exe, or
    where they are usually unpacked. What is found goes on PATH, where the
    installer looks for it. Returns the names that are missing."""
    names = ("adb", "fastboot")
    if all(shutil.which(n) for n in names):
        return []
    home, here = os.path.expanduser("~"), base_dir()
    tops = [here, os.path.join(home, "Downloads"), os.path.join(home, "Desktop"), home,
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"),
            os.environ.get("SystemDrive", "C:") + os.sep]
    for top in tops:
        # "extract all" makes platform-tools-latest-windows/platform-tools
        for place in (top, os.path.join(top, "platform-tools"), os.path.join(top, "adb"),
                      os.path.join(top, "platform-tools-latest-windows", "platform-tools")):
            if all(shutil.which(n, path=place) for n in names):
                os.environ["PATH"] = place + os.pathsep + os.environ.get("PATH", "")
                return []
    return [n for n in names if not shutil.which(n)]


def child_env():
    """The environment for other programs. The exe carries its own Tcl/Tk and
    says so in TCL_LIBRARY; a Python with another Tcl then can't open a window
    ("version conflict for package Tcl")."""
    env = dict(os.environ)
    # a program that is read through a pipe keeps its messages back until it ends
    env["PYTHONUNBUFFERED"], env["PYTHONIOENCODING"] = "1", "utf-8:replace"
    own = getattr(sys, "_MEIPASS", None)
    if own:
        inside = lambda place: os.path.normcase(os.path.abspath(place)).startswith(os.path.normcase(os.path.abspath(own)))
        for name in ("TCL_LIBRARY", "TK_LIBRARY", "TIX_LIBRARY"):
            env.pop(name, None)
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if p and not inside(p))
    return env


def _no_window():
    """Keep Windows from flashing a console for each child process (which makes
    a GUI app look like malware). No-op off Windows."""
    if sys.platform != "win32":
        return {"env": child_env()}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return {"startupinfo": si, "env": child_env(),
            "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def resolve_repo():
    """Where the installer lives: next to the exe if already there, else a
    'SteamOS-q3' folder beside the exe that we download into."""
    here = base_dir()
    if os.path.isfile(os.path.join(here, "installer", "setup.py")):
        return here
    return os.path.join(here, "SteamOS-q3")


# --------------------------------------------------------------------------
# GitHub download (standalone; mirrors installer/online.py conventions)
# --------------------------------------------------------------------------
def _ver_tuple(tag):
    return tuple(int(w) for w in tag.lstrip("v").split("."))


def fetch_release():
    """Newest non-draft vX.Y release -> (version, {name: (url, sha256, size)})."""
    req = urllib.request.Request(API_RELEASES, headers=AGENT)
    with urllib.request.urlopen(req, timeout=20) as answer:
        rels = json.load(answer)
    rels = [r for r in rels if not r.get("draft")
            and re.fullmatch(r"v\d+(\.\d+)+", r.get("tag_name", ""))]
    if not rels:
        raise ValueError("GitHub lists no SteamOS-q3 release")
    best = max(rels, key=lambda r: _ver_tuple(r["tag_name"]))
    files = {a["name"]: (a["browser_download_url"],
                         (a.get("digest") or "").removeprefix("sha256:"),
                         a["size"])
             for a in best["assets"]}
    return best["tag_name"][1:], files


def download(url, sha, size, dest, log):
    """Download one release asset to dest, verifying sha256 when GitHub gives it."""
    if not url.startswith(DL_PREFIX):
        raise ValueError(f"unexpected download URL for {os.path.basename(dest)}")
    if os.path.isfile(dest) and sha and _sha256(dest) == sha:
        return dest
    req = urllib.request.Request(url, headers=AGENT)
    hasher, got = hashlib.sha256(), 0
    with urllib.request.urlopen(req, timeout=60) as answer, open(dest, "wb") as file:
        while piece := answer.read(1 << 18):
            file.write(piece)
            hasher.update(piece)
            got += len(piece)
            if size:
                log(f"\r  {min(100, 100 * got // size)} %")
    log("\n")
    if sha and hasher.hexdigest() != sha:
        os.remove(dest)
        raise ValueError(f"{os.path.basename(dest)} downloaded wrong (checksum)")
    return dest


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 18), b""):
            h.update(b)
    return h.hexdigest()


def extract_zip(archive, dest, kept=None):
    """kept: a folder for what is replaced, when that should not be lost."""
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            if item.is_dir():
                continue
            if ".." in item.filename or item.filename.startswith(("/", "\\")):
                raise ValueError(f"unsafe path in zip: {item.filename}")
            out = os.path.join(dest, *item.filename.split("/"))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            if kept and os.path.isfile(out):
                copy = os.path.join(kept, *item.filename.split("/"))
                os.makedirs(os.path.dirname(copy), exist_ok=True)
                shutil.copyfile(out, copy)
            with open(out, "wb") as f:
                f.write(z.read(item))


def bootstrap(repo_dir, log):
    """Ensure the installer code and SteamOS parts are present in repo_dir,
    downloading the newest GitHub release if needed."""
    os.makedirs(repo_dir, exist_ok=True)
    tmp = os.path.join(repo_dir, "_download")
    os.makedirs(tmp, exist_ok=True)

    log("Asking GitHub for the newest release...\n")
    version, files = fetch_release()
    log(f"Newest release: {version}\n")

    update_zip = f"SteamOS-q3-update-{version}.zip"
    parts_zip = f"SteamOS-q3-parts-{version}.zip"

    # 1. installer code (the 'update' asset is the full project tree)
    if not os.path.isfile(os.path.join(repo_dir, "installer", "setup.py")):
        if update_zip not in files:
            raise ValueError(f"release {version} has no {update_zip}")
        log("Downloading the installer files...\n")
        download(*files[update_zip], os.path.join(tmp, update_zip), log)
        extract_zip(os.path.join(tmp, update_zip), repo_dir)
        log("Installer files ready.\n")

    # 2. the big SteamOS parts
    parts_dir = os.path.join(repo_dir, "work", "parts")
    if not all(os.path.isfile(os.path.join(parts_dir, p)) for p in PARTS):
        if parts_zip not in files:
            raise ValueError(f"release {version} has no {parts_zip}")
        log("Downloading the SteamOS parts (larger, one time)...\n")
        download(*files[parts_zip], os.path.join(tmp, parts_zip), log)
        os.makedirs(parts_dir, exist_ok=True)
        extract_zip(os.path.join(tmp, parts_zip), parts_dir)
        log("SteamOS parts ready.\n")

    log(f"All files for {version} are in place.\n")
    return True


# --------------------------------------------------------------------------
# updating
# --------------------------------------------------------------------------
_newest = (0, None)


def newest_version():
    """The newest release's version, or None when GitHub does not answer. Every check
    asks for it, and GitHub only answers 60 times an hour: kept for 10 minutes."""
    global _newest
    if _newest[1] is None or time.time() - _newest[0] > 600:
        try:
            _newest = time.time(), fetch_release()[0]
        except Exception:  # noqa: BLE001
            return None
    return _newest[1]


def older(one, other):
    """True when both versions are known and the first is the older one. "" is 0.5 or older."""
    if one is None or not other:
        return False
    try:
        return _ver_tuple(one or "0") < _ver_tuple(other)
    except ValueError:
        return False


def knows_update(installer):
    """Installers before 0.6 have no "update"."""
    try:
        with open(installer, encoding="utf-8", errors="replace") as f:
            return '"update": update' in f.read()
    except OSError:
        return False


def files_version(repo_dir):
    """The version of the installer files on this PC, or None."""
    try:
        with open(os.path.join(repo_dir, "VERSION"), encoding="utf-8") as f:
            return f.read().strip() or None
    except (OSError, UnicodeDecodeError):
        return None


def newer(github, here):
    """Files that were handed over can be newer than what is on GitHub."""
    return here if github and here and older(github, here) else github or here


def replace_installer(repo_dir, log):
    """The newest installer over one that cannot update itself. work/ stays, and so do copies of the old files."""
    version, files = fetch_release()
    name = f"SteamOS-q3-update-{version}.zip"
    if name not in files:
        raise ValueError(f"release {version} has no {name}")
    tmp = os.path.join(repo_dir, "_download")
    os.makedirs(tmp, exist_ok=True)
    log(f"This installer is too old to update itself. Downloading {version}...\n")
    download(*files[name], os.path.join(tmp, name), log)
    extract_zip(os.path.join(tmp, name), repo_dir, kept=os.path.join(repo_dir, "work", "installer-before-" + version))


class UpdateTalk:
    """Answers the installer's questions during "update", and remembers what it said.

    Each answer only goes out when its question is there. The installer starts itself
    again after "download", with the same input: an answer given too early would be
    swallowed by the first one."""
    def __init__(self, newest=None):
        self.newest, self.there, self.brings = newest, None, None
        self.lines, self.refused, self.current, self.done = [], None, False, False

    def __call__(self, line):
        line = line.strip().removeprefix("> ")   # what comes after a question stands behind its "> "
        self.lines.append(line)
        got = re.fullmatch(r"On the headset: (.+?)\. This installer: (\S+)", line)
        if got:
            self.there, self.brings = "" if "older" in got[1] else got[1], got[2]
        self.current = self.current or line == "This headset has this version already."
        self.done = self.done or line.startswith("Updated. Next: try")
        if line == 'Type "download" to go on, anything else stops.':
            return "download"
        if line == 'Type "update" to go on, anything else stops.':
            # without GitHub the installer goes on with its own version, and that can be an older one
            if older(self.brings, self.there) or older(self.brings, self.newest):
                self.refused = (f"The newest version could not be downloaded, this PC only has {self.brings}. "
                                "Nothing was changed. Check the internet connection, then click Update again.")
                return ""
            return "update"
        return None

    def stopped(self):
        """The installer's own reason, without the word before it."""
        at = next((i for i, line in enumerate(self.lines) if line.startswith("STOPPED:")), None)
        return "" if at is None else "\n".join(self.lines[at:]).removeprefix("STOPPED:").strip()

    def half_done(self):
        """Interrupted between the new start and its checksum: only "undo" leads on from there."""
        said = self.stopped()
        return "A startup file is damaged" in said and "Was an update interrupted?" in said

    def problem(self):
        """Why it did not finish, in words for a window."""
        said = self.stopped()
        warm = re.search(r"too warm(?: \(([\d.]+) C\))?", said)
        if self.refused:
            return self.refused
        if warm:
            return ("The headset is too warm" + (f": {warm[1]} C" if warm[1] else "") + f". It must be {WARMEST:.0f} C or less.\n\n"
                    + ("Its fan is on full now, leave the headset on. " if "fan is on" in said else "")
                    + "Take it off your head, lay it down with nothing on it, and click Update again in a few minutes.")
        if said:
            return said + ("" if "needs a new installation" in said else "\n\nWhen that is solved, click Update again. Games, saves and the sign-in are still there.")
        return "The update was interrupted. Check the cable, then click Update again: it goes on."


# --------------------------------------------------------------------------
# adb helpers
# --------------------------------------------------------------------------
def _adb(*args, timeout=30):
    return subprocess.run(["adb", *args], capture_output=True, text=True,
                          check=False, timeout=timeout, **_no_window()).stdout


def headset_version():
    """SteamOS-q3's version on the headset. "": 0.5 or older, they did not write it down. None: not readable."""
    try:
        said = _adb("shell", "su", "-c", f"'cat {STEAMOS_DIR}/version 2>/dev/null; echo; echo END'").split()
    except Exception:  # noqa: BLE001
        return None
    if said == ["END"]:
        return ""
    return said[0] if len(said) == 2 and said[1] == "END" and re.fullmatch(r"\d+(\.\d+)+", said[0]) else None


def headset_state():
    st = {"connected": None, "unlocked": None, "rooted": None, "steamos": None}
    st["missing"] = find_tools()
    if "adb" in st["missing"]:
        return st
    try:
        said = [l.split("\t")[-1].strip() for l in _adb("devices").splitlines()[1:] if "\t" in l]
        st["connected"] = "device" in said
        st["waiting"] = "unauthorized" in said
    except Exception as e:  # noqa: BLE001
        st["error"] = str(e)
    if not st["connected"]:
        return st
    try:
        # Root is via Magisk's su (what the installer checks), not plain adb shell.
        st["rooted"] = "uid=0" in _adb("shell", "su", "-c", "id")
    except Exception:  # noqa: BLE001
        st["rooted"] = None
    try:
        v = _adb("shell", "getprop", "ro.boot.flash.locked").strip()
        st["unlocked"] = True if v == "0" else (False if v == "1" else None)
    except Exception:  # noqa: BLE001
        st["unlocked"] = None
    if st["rooted"]:
        try:
            out = _adb("shell", "su", "-c",
                       f"test -d {STEAMOS_DIR} && echo yes || echo no")
            st["steamos"] = True if "yes" in out else (False if "no" in out else None)
        except Exception:  # noqa: BLE001
            st["steamos"] = None
    return st


# What the installer asks for (installer/setup.py, judge): it stops otherwise, but only after the long copying
COPYING = "wizard-copying"   # there while "prepare" runs: left over, it did not finish
SPARE_GB, LEAST_GB, USUAL_GB, WARMEST, EMPTIEST = 12, 40, 100, 42.0, 15


def room_and_heat():
    """Free GB inside Quest OS, battery in percent and its heat in C. None: not readable."""
    found = {"free": None, "level": None, "heat": None}
    try:
        line = _adb("shell", "df", "-k", "/data").strip().splitlines()[-1].split()
        found["free"] = int(line[3]) * 1024 / 1e9
    except Exception:  # noqa: BLE001
        pass
    try:
        said = _adb("shell", "dumpsys", "battery")
        for key, name, part in (("level", "level", 1), ("heat", "temperature", 10)):
            got = re.search(rf"(?m)^\s*{name}: (\d+)\s*$", said)
            found[key] = int(got[1]) / part if got else None
    except Exception:  # noqa: BLE001
        pass
    return found


def most_gb(free):
    """The largest SteamOS that fits, 1 GB kept back because Quest OS keeps writing."""
    return int(free - SPARE_GB - 1)


def ask_program(words, seconds, feed=""):
    """-> (exit code or None, what it said). Comes back in time for sure: what the
    program started can keep a pipe open after it is ended, so it writes to a file."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as given:
        given.write(feed.encode())
        given.seek(0)
        try:
            proc = subprocess.Popen(words, stdin=given, stdout=out, stderr=subprocess.STDOUT, **_no_window())
        except OSError as e:
            return None, str(e)
        code = None
        try:
            code = proc.wait(seconds)
        except subprocess.TimeoutExpired:
            if sys.platform == "win32":   # with everything it started
                subprocess.Popen(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_no_window())
            else:
                proc.kill()
        out.seek(0)
        # wsl.exe itself writes UTF-16, programs inside Linux UTF-8
        return code, out.read().replace(b"\0", b"").decode("utf-8", "replace").strip()


INSTALL_WSL = ("In PowerShell as administrator:\n"
               "        wsl --install -d Ubuntu\n"
               "    Restart the PC, then open Ubuntu from the Start menu once and let it finish.")


# Given to bash in Ubuntu. "btrfstune" has to know a word that only 6.3 and newer know.
LINUX_TOOLS = r"""
main() {
  lacks() {
    command -v unsquashfs > /dev/null || echo squashfs-tools
    { command -v btrfs && btrfstune --help 2>&1 | grep -q convert-from-block-group-tree; } > /dev/null 2>&1 || echo btrfs-progs
    command -v python3 > /dev/null || echo python3
    command -v chattr > /dev/null || echo e2fsprogs
  }
  need=$(lacks)
  if [ -n "$need" ]; then
    export DEBIAN_FRONTEND=noninteractive
    { apt-get update -q; apt-get install -yq --no-install-recommends $need; } > /tmp/q3-apt.txt 2>&1 || tail -n 4 /tmp/q3-apt.txt
    echo "INSTALLED" $need
    echo "LACKS" $(lacks)
  else echo "LACKS"; fi
  echo "FREE $(df --output=avail -B1000000000 /var/tmp | tail -n 1 | tr -d ' ')"
  . /etc/os-release; echo "SYSTEM $PRETTY_NAME"
}
main < /dev/null
"""
LINUX_FREE_GB = 20


def linux_lacks(log):
    """Installs the tools the installer needs inside Ubuntu, and looks at the space there."""
    log("  its tools, missing ones are installed now (up to 5 minutes) ... ")
    code, said = ask_program(["wsl", "-u", "root", "--", "bash", "-s"], 300, LINUX_TOOLS)
    found = {line.split(" ", 1)[0]: line.split(" ")[1:] for line in said.splitlines() if line.strip()}
    if code != 0 or "FREE" not in found:
        log("NO\n")
        return ["The tools inside Ubuntu could not be checked" + (", it took too long" if code is None else "") +
                ". Try again." + (f"\n    Ubuntu said: {said[-400:]}" if said else "")]
    lacks = []
    left = [w for w in found.get("LACKS", []) if w]
    if left:
        log("NO\n")
        system = " ".join(found.get("SYSTEM", []))
        lacks.append(f"{' and '.join(left)} could not be installed in {system or 'Ubuntu'}, or is too old there.\n"
                     "    Is this PC online? btrfs-progs must be 6.3 or newer, Ubuntu 24.04 has that. For an older Ubuntu:\n"
                     "        wsl --install -d Ubuntu-24.04\n        wsl --set-default Ubuntu-24.04"
                     f"\n    Ubuntu said: {said[:400]}")
    else:
        log("yes" + (f", installed {' '.join(found['INSTALLED'])}" if found.get("INSTALLED") else "") + "\n")
    free = int(found["FREE"][0])
    if free < LINUX_FREE_GB:
        lacks.append(f"Ubuntu has only {free} GB free, it needs {LINUX_FREE_GB}.")
    return lacks


def pc_lacks(log=lambda text: None, linux=True):
    """What the installer needs on this PC besides adb and Python. Without WSL,
    Windows would wait for an answer that nobody sees. An update needs no Linux."""
    lacks = []
    log("  git ... ")
    if shutil.which("git"):
        log("yes\n")
    else:
        log("NO\n")
        lacks.append("git is missing. Install it from https://git-scm.com/download/win and start this program again.")
    if sys.platform != "win32" or not linux:
        return lacks
    log("  WSL (Linux for Windows) ... ")
    code, said = ask_program(["wsl", "-l", "-q"], 20)
    names = said.split() if code == 0 else []
    if not names:
        log("NO\n")
        lacks.append("WSL with Ubuntu is not installed"
                     + (" or does not answer" if code is None else "") + ". " + INSTALL_WSL)
        return lacks
    log(", ".join(names) + "\n  Starting it, up to a minute ... ")
    code, said = ask_program(["wsl", "-u", "root", "--", "bash", "-c", "command -v apt-get"], 60)
    if code == 0 and "apt-get" in said:
        log("yes\n")
        return lacks + linux_lacks(log)
    log("NO\n")
    ubuntu = next((n for n in names if n.lower().startswith("ubuntu")), None)
    if ubuntu is None:
        lacks.append("WSL is there, but without Ubuntu. " + INSTALL_WSL)
    else:
        lacks.append(("WSL does not answer" if code is None else "WSL does not start Ubuntu") + ". In PowerShell:\n"
                     f"        wsl --shutdown\n        wsl --set-default {ubuntu}\n        wsl -u root -- echo ok\n"
                     "    The last one must answer ok. If it does not, restart the PC."
                     + (f"\n    WSL said: {said[:300]}" if said else ""))
    return lacks


def too_warm(found):
    return found["heat"] is not None and found["heat"] > WARMEST


def copied_already(repo):
    """True when "prepare" is done for this headset, its Quest OS and this installer.
    The installer compares the headset and its own files once more."""
    work = os.path.join(repo, "work")
    try:
        if os.path.exists(os.path.join(work, COPYING)):
            return False
        with open(os.path.join(work, "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        with open(os.path.join(work, "collected.json"), encoding="utf-8") as f:
            collected = json.load(f)
        with open(os.path.join(repo, "patches", "base.patch"), "rb") as f:
            patch = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
        with open(os.path.join(work, "base", ".ready"), encoding="utf-8") as f:
            base = f.read().split()[-1]
        # first line: Quest OS build 53145...
        with open(os.path.join(os.path.dirname(collected["tracking"]), "report.txt"), encoding="utf-8") as f:
            copied_from = f.readline().split()[-1]
        serial = _adb("get-serialno").strip()
        build = _adb("shell", "getprop", "ro.build.version.incremental").strip()
        return bool(serial and build and state.get("rootfs") and base == patch
                    and state.get("serial") == hashlib.sha256(serial.encode()).hexdigest()
                    and copied_from == build
                    and os.path.isfile(os.path.join(work, "rootfs.img"))
                    and os.path.exists(collected["tracking"]) and os.path.exists(os.path.join(work, "sound")))
    except Exception:  # noqa: BLE001
        return False


def fast_charging(on):
    """Charging alone can keep the headset too warm. Off only until it is set back or the headset restarts."""
    try:
        _adb("shell", "su", "-c", f"'echo {0 if on else 1} > /sys/class/qcom-battery/restrict_chg'")
    except Exception:  # noqa: BLE001
        pass


def not_now(found, heat=True):
    """Why an installation would stop now. Empty: nothing known against it."""
    why = []
    if heat and too_warm(found):
        why.append(f"The headset is too warm: {found['heat']:.1f} C, it must be {WARMEST:.0f} C or less.\n"
                   "    Take it off, lay it down with nothing on it and let the screen go off.")
    if found["level"] is not None and found["level"] < EMPTIEST:
        why.append(f"The battery is at {found['level']:.0f} %, it must be {EMPTIEST} % or more. Charge it first.")
    if found["free"] is not None and most_gb(found["free"]) < LEAST_GB:
        why.append(f"Only {found['free']:.0f} GB are free in the headset. The smallest SteamOS needs "
                   f"{LEAST_GB + SPARE_GB + 1} GB. Delete something in Quest OS first.")
    return why


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Wi-Fi for SteamOS's first start, when the PC does not see SteamOS over the cable
WIFI_HOOK = b"""
if [ -s /etc/q3wifi ]; then
  mkdir -p $NR/etc/NetworkManager/system-connections
  ( umask 077; cat /etc/q3wifi > $NR/etc/NetworkManager/system-connections/q3-setup.nmconnection ) && log "Wi-Fi from the PC is saved"
fi
"""
# The installer's own "try", only with another image for the memory start
TRY_WITH = ("import sys; sys.path.insert(0, sys.argv[1]); import setup; start = setup.memory_start; image = sys.argv[2]; "
            "setup.memory_start = lambda headset, _: start(headset, image); sys.argv = ['setup.py', 'try', *sys.argv[3:]]; setup.main()")


def wifi_problem(name, password):
    if not 1 <= len(name.encode()) <= 32:
        return "A Wi-Fi name has 1 to 32 characters."
    if password and not (re.fullmatch(r"[ -~]{8,63}", password) or re.fullmatch(r"[0-9a-fA-F]{64}", password)):
        return "A Wi-Fi password has 8 to 63 characters, without accents or emoji."
    return None


def wifi_file(name, password):
    """A saved network the way NetworkManager keeps it. The name as numbers: nothing in it can be misread."""
    text = ("[connection]\nid=Wi-Fi from setup\nuuid=5b3c1f0e-7a52-4d0e-9a57-71337c0de003\ntype=wifi\n\n"
            f"[wifi]\nmode=infrastructure\nhidden=true\nssid={''.join(f'{b};' for b in name.encode())}\n\n")
    if password:
        text += "[wifi-security]\nkey-mgmt=wpa-psk\npsk=" + password.replace("\\", "\\\\").replace(" ", "\\s") + "\n\n"
    return (text + "[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n").encode()


def _cpio(name, data, mode, number):
    path = name.encode() + b"\0"
    head = b"070701" + b"".join(b"%08X" % v for v in (number, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0))
    out = head + path
    out += bytes(-len(out) % 4) + data
    return out + bytes(-len(out) % 4)


def _from_cpio(archive, wanted):
    """The last file of that name in an unpacked start archive."""
    at, found = 0, None
    while archive[at:at + 6] == b"070701":
        fields = [int(archive[at + 6 + 8 * k:at + 14 + 8 * k], 16) for k in range(13)]
        size, length = fields[6], fields[11]
        name = archive[at + 110:at + 109 + length]
        start = at + 110 + length
        start += -start % 4
        if name == wanted.encode():
            found = archive[start:start + size]
        at = start + size
        at += -at % 4
        if name == b"TRAILER!!!":
            while archive[at:at + 1] == b"\0":
                at += 1
    return found


def start_with_wifi(image, name, password):
    """The start image plus the Wi-Fi. What is added comes last in its start archive, so it wins."""
    page = 4096
    if image[:8] != b"ANDROID!" or image[-64:-60] != b"AVBf":
        raise ValueError("start.img is not the start image this program knows")
    kernel, ramdisk = struct.unpack_from("<2I", image, 8)
    at = page + kernel + -kernel % page
    packed, script = image[at:at + ramdisk], None
    rest = packed
    while rest.strip(b"\0"):
        rest = rest.lstrip(b"\0")
        unpack = zlib.decompressobj(31)
        found = _from_cpio(unpack.decompress(rest), "etc/q3s")
        script, rest = found or script, unpack.unused_data
    if not script:
        raise ValueError("start.img has no place for the Wi-Fi")
    more = (_cpio("etc/q3wifi", wifi_file(name, password), 0o100600, 0x7F01) + _cpio("etc/q3s", script.rstrip(b"\n") + b"\n" + WIFI_HOOK, 0o100644, 0x7F02)
            + _cpio("TRAILER!!!", b"", 0, 0))
    packed += bytes(-len(packed) % 4) + gzip.compress(more, 9, mtime=0)
    # the signature block behind it moves along, like the installer does it
    _, where, size = struct.unpack(">QQQ", image[-52:-28])
    new = bytearray(image[:at] + packed)
    struct.pack_into("<I", new, 12, len(packed))
    new += bytes(-len(new) % page)
    end = len(new)
    if image[where:where + 4] != b"AVB0" or end + size > len(image) - page:
        raise ValueError("the Wi-Fi does not fit into start.img")
    new += image[where:where + size]
    new += bytes(len(image) - len(new))
    new[-64:] = image[-64:-52] + struct.pack(">QQQ", end, end, size) + image[-28:]
    return bytes(new)


def headset_wifi():
    """The name of the Wi-Fi Quest OS is in now, or nothing."""
    try:
        got = re.search(r'SSID: "([^"\n]{1,32})"', _adb("shell", "cmd", "wifi", "status"))
        return got[1] if got else ""
    except Exception:  # noqa: BLE001
        return ""


def headset_fan():
    """Was "always on full" chosen for SteamOS's fan, here or in the app?"""
    try:
        return _adb("shell", "su -c 'cat /data/steamos/fan'").strip() == "full"
    except Exception:  # noqa: BLE001
        return False


class WifiDialog(simpledialog.Dialog):
    """result: None = cancelled, () = without, (name, password). fan: always on full? None: these installer files cannot do that"""
    def __init__(self, parent, name, fan=None):
        self.start, self.fan = name, fan
        super().__init__(parent, "Wi-Fi for SteamOS")

    def body(self, master):
        ttk.Label(master, justify="left", wraplength=400, text=(
            "SteamOS needs Wi-Fi. Type it here and SteamOS connects by itself, "
            "also if this PC shows only black windows.\n\nThe password goes only into the headset.")).grid(columnspan=2, sticky="w", pady=(0, 10))
        ttk.Label(master, text="Wi-Fi name").grid(row=1, column=0, sticky="w")
        ttk.Label(master, text="Password").grid(row=2, column=0, sticky="w")
        self.name, self.password, self.shown = ttk.Entry(master, width=36), ttk.Entry(master, width=36, show="\u2022"), tk.BooleanVar()
        self.name.insert(0, self.start)
        self.name.grid(row=1, column=1, pady=3)
        self.password.grid(row=2, column=1, pady=3)
        ttk.Checkbutton(master, text="Show password", variable=self.shown,
                        command=lambda: self.password.configure(show="" if self.shown.get() else "\u2022")).grid(row=3, column=1, sticky="w")
        if self.fan is not None:
            self.full = tk.BooleanVar(value=self.fan)
            ttk.Checkbutton(master, text="Fan always on full in SteamOS (louder, cooler)", variable=self.full,
                            command=lambda: setattr(self, "fan", self.full.get())).grid(row=4, columnspan=2, sticky="w", pady=(10, 0))
        return self.password if self.start else self.name

    def buttonbox(self):
        box = ttk.Frame(self)
        ttk.Button(box, text="Start SteamOS", command=self.ok, default="active").pack(side="left", padx=5, pady=8)
        ttk.Button(box, text="Wi-Fi is set up already", command=self.without).pack(side="left", padx=5, pady=8)
        ttk.Button(box, text="Cancel", command=self.cancel).pack(side="left", padx=5, pady=8)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)
        box.pack()

    def validate(self):
        why = wifi_problem(self.name.get(), self.password.get())
        if not why and not self.password.get() and not messagebox.askyesno("Wi-Fi for SteamOS", "Is this Wi-Fi really without a password?", parent=self):
            return False
        if why:
            messagebox.showwarning("Wi-Fi for SteamOS", why, parent=self)
        return not why

    def apply(self):
        self.result = self.name.get(), self.password.get()

    def without(self):
        self.result = ()
        self.cancel()


class WizardApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SteamOS-q3 Setup")
        self.geometry("800x620")
        self.minsize(800, 520)   # all buttons in one row

        self.repo_dir = resolve_repo()
        self.log_queue = queue.Queue()
        self.busy = False
        self.view_proc = None
        self.waiting = False
        self.state = {k: None for k in ("connected", "unlocked", "rooted", "steamos")}

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._drain_log)
        self.after(300, self.on_check)

    def _on_close(self):
        if self.view_proc and self.view_proc.poll() is None:
            try:
                self.view_proc.terminate()
            except Exception:  # noqa: BLE001
                pass
        self.destroy()

    def installer_path(self):
        return os.path.join(self.repo_dir, "installer", "setup.py")

    def have_installer(self):
        return os.path.isfile(self.installer_path())

    # ---- layout ----------------------------------------------------------
    def _build_ui(self):
        ttk.Label(self, text="SteamOS-q3 Setup",
                  font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=12, pady=(12, 2))
        ttk.Label(self, justify="left", wraplength=680,
                  text=("Installs SteamOS as a reversible internal dual-boot "
                        "alongside Quest OS. Your Quest apps and data stay. Keep "
                        "the headset plugged in with a good USB-C cable.")
                  ).pack(anchor="w", padx=12)

        status = ttk.LabelFrame(self, text="Headset")
        status.pack(fill="x", padx=12, pady=8)
        self.lbl = {}
        for key, text in [("connected", "Connected"), ("unlocked", "Unlocked"),
                          ("rooted", "Rooted"), ("steamos", "SteamOS installed")]:
            self.lbl[key] = ttk.Label(status, text=f"{text}:  ?")
            self.lbl[key].pack(anchor="w", padx=10, pady=1)

        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=12, pady=4)
        self.btn = {}
        for key, text, cmd in [
                ("check", "Re-check", self.on_check),
                ("files", "Download files", self.on_download),
                ("view", "Show displays", self.on_view),
                ("install", "Install SteamOS", self.on_install),
                ("try", "Test boot", self.on_try),
                ("enable", "Enable app", self.on_enable),
                ("update", "Update", self.on_update),
                ("remove", "Uninstall", self.on_remove)]:
            self.btn[key] = ttk.Button(btns, text=text, command=cmd)
            self.btn[key].pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="Quit", command=self.destroy).pack(side="right")

        self.log = scrolledtext.ScrolledText(self, height=16, wrap="word",
                                             state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, padx=12, pady=8)
        self.work = ttk.Frame(self)
        self.work.pack(fill="x", padx=12, pady=(0, 10))
        self.bar = ttk.Progressbar(self.work, mode="indeterminate", length=180)
        self.clock = ttk.Label(self.work, text="")
        self.clock.pack(side="left")
        self.step, self.began, self.heard = None, 0, 0
        self.after(1000, self._tick)
        self._log(f"Installer files: {'found' if self.have_installer() else 'not downloaded yet'}.\n")
        self._refresh_buttons()

    def _tick(self):
        """Shows that a step runs, for how long, and when it last said something."""
        if self.step:
            now = time.time()
            took, quiet = int(now - self.began), int(now - self.heard)
            text = f"Working: {self.step}, {took // 60}:{took % 60:02d}"
            if quiet >= 60:
                text += f"   (no news for {quiet // 60} min, some parts are quiet: leave it running)"
            self.clock.configure(text=text)
            if not self.bar.winfo_ismapped():
                self.bar.pack(side="left", padx=(0, 10), before=self.clock)
                self.bar.start(15)
        elif self.bar.winfo_ismapped():
            self.bar.stop()
            self.bar.pack_forget()
            self.clock.configure(text="")
        self.after(1000, self._tick)

    # ---- logging (thread-safe; supports \r progress) ---------------------
    def _log(self, text):
        self.log_queue.put(text)

    def _drain_log(self):
        while True:
            try:
                text = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.log.configure(state="normal")
            if text.startswith("\r"):
                # overwrite the current line (progress %)
                self.log.delete("end-1l", "end")
                self.log.insert("end", "\n" + text[1:])
            else:
                self.log.insert("end", text)
            self.log.see("end")
            self.log.configure(state="disabled")
        self.after(100, self._drain_log)

    # ---- status + buttons ------------------------------------------------
    def _set_labels(self):
        words = {True: "yes", False: "NO", None: "?"}
        base = {"connected": "Connected", "unlocked": "Unlocked",
                "rooted": "Rooted", "steamos": "SteamOS installed"}
        for k, text in base.items():
            more = ""
            if k == "steamos" and self.state[k]:
                more = f"   (version {self._words(self.state.get('version'))}, newest {self.state.get('newest') or 'unknown'})"
            self.lbl[k].configure(text=f"{text}:  {words[self.state[k]]}{more}")

    @staticmethod
    def _words(version):
        return "unknown" if version is None else version or "0.5 or older"

    def _refresh_buttons(self):
        st = self.state
        ready = bool(st["connected"] and st["unlocked"] and st["rooted"]
                     and not st.get("missing") and python_cmd())
        installed = st["steamos"] is True
        files = self.have_installer()
        off = self.busy

        def en(key, cond):
            self.btn[key].configure(state=("disabled" if (off or not cond) else "normal"))

        self.btn["check"].configure(state=("disabled" if off else "normal"))
        self.btn["files"].configure(state=("disabled" if off else "normal"))
        # Show displays is independent (detached window) — allowed during a step.
        self.btn["view"].configure(
            state=("normal" if (files and st["connected"] and python_cmd()) else "disabled"))
        en("install", ready and files and not installed)
        en("try", ready and files and installed)
        en("enable", ready and files and installed)
        en("remove", ready and files and installed)
        en("update", ready and installed)   # gets the installer itself when it is missing

    def _set_busy(self, busy):
        self.busy = busy
        self._refresh_buttons()

    # ---- check -----------------------------------------------------------
    def on_check(self):
        if self.busy:
            return
        self._set_busy(True)
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self):
        try:
            self._check()
        except Exception as e:  # noqa: BLE001
            self._log(f"\nThe check failed: {e}\n")
        finally:
            self.after(0, lambda: self._set_busy(False))

    def _check(self):
        st = headset_state()
        if st["steamos"] is True:
            st["version"], st["newest"] = headset_version(), newer(newest_version(), files_version(self.repo_dir))
        self.state = st
        self.after(0, self._set_labels)
        if st.get("missing"):
            self._log(f"\nThis PC has no {' and no '.join(st['missing'])}, so the headset can't be "
                      + ("checked.\n" if "adb" in st["missing"] else "installed to.\n") +
                      "They are Google's free 'SDK Platform-Tools':\n"
                      f"  1. Download them for Windows:  {TOOLS_PAGE}\n"
                      "  2. Unpack the zip, and put the 'platform-tools' folder next to this program:\n"
                      f"     {base_dir()}\n"
                      "  3. Click Re-check.\n")
        if python_cmd() is None:
            self._log("\nThis PC has no Python 3.10 or newer, which the installer needs.\n"
                      f"  Install it from {PYTHON_PAGE}\n"
                      "  (tick 'Add python.exe to PATH'), then click Re-check.\n")
        if "adb" in st.get("missing", ()):
            pass
        elif st["connected"] is None:
            self._log(f"\nadb gave no answer: {st.get('error', 'unknown')}\n"
                      "Unplug the headset, plug it in again, then click Re-check.\n")
        elif st.get("waiting") and not st["connected"]:
            self._log("\nThe headset is plugged in but has not allowed this PC yet.\n"
                      "Put it on, choose 'Always allow from this computer', then click Re-check.\n")
        elif st["connected"] is False:
            self._log("\nNo headset detected over USB.\n"
                      "  - Plug the Quest 3 in with a data USB-C cable.\n"
                      "  - Approve the 'Allow USB debugging' prompt in the headset.\n"
                      "Then click Re-check.\n")
        elif not (st["unlocked"] and st["rooted"]):
            self._log("\nThis headset isn't ready for SteamOS yet:\n")
            if not st["unlocked"]:
                self._log("  - Bootloader is LOCKED (needs unlocking).\n" if st["unlocked"] is False
                          else "  - Could not read whether the bootloader is unlocked.\n")
            if not st["rooted"]:
                self._log("  - Root (Singularity Magisk) not detected.\n")
            self._prereqs()
        else:
            self._log("\nHeadset is unlocked and rooted.\n")
            if not self.have_installer():
                self._log("Click \u201cDownload files\u201d to fetch SteamOS-q3 from GitHub.\n")
            elif st["steamos"] is True:
                self._log("SteamOS IS installed. You can Test boot, Enable the app, Update, or Uninstall.\n")
            elif st["steamos"] is False:
                self._log("SteamOS is NOT installed yet. Click Install SteamOS.\n")
                found = room_and_heat()
                if None not in found.values():
                    self._log(f"Free in the headset: {found['free']:.0f} GB, battery {found['level']:.0f} %, {found['heat']:.1f} C.\n")
            if st["steamos"] is True:
                there, newest = st["version"], st["newest"]
                if newest is None:
                    self._log("The newest version could not be read from GitHub.\n")
                elif older(there, newest):
                    self._log(f"An update is there: {newest}, the headset has {self._words(there)}. Click Update. "
                              "Games, saves and the sign-in stay.\n")
                elif there:
                    self._log(f"The headset has the newest version already ({there}).\n")

    def _prereqs(self):
        self._log("\nTwo one-time things must be done FIRST, by you:\n"
                  f"  1. Bootloader unlock + ADB root:  {UNLOCK_GUIDE}\n"
                  f"  2. Singularity Magisk (root):     {MAGISK_GUIDE}\n"
                  "This wizard does not do these (they carry real risk). Follow\n"
                  "those projects' own instructions, then click Re-check.\n")

    # ---- dependencies ----------------------------------------------------
    def _ensure_deps(self):
        """Make sure the installer's Python packages are importable; pip-install
        them if not. Returns True when ready."""
        probe = ["-c", "import PIL.ImageTk, tkinter, zstandard; tkinter.Tcl()"]
        r = subprocess.run([python_cmd(), *probe], capture_output=True,
                           text=True, **_no_window())
        if r.returncode == 0:
            return True
        self._log("\nInstalling required Python packages (pillow, zstandard)...\n")
        ins = subprocess.run([python_cmd(), "-m", "pip", "install", "--user",
                              "pillow", "zstandard"], capture_output=True,
                             text=True, **_no_window())
        self._log((ins.stdout or "") + (ins.stderr or "") + "\n")
        r = subprocess.run([python_cmd(), *probe], capture_output=True,
                           text=True, **_no_window())
        if r.returncode != 0:
            self._log("Still missing packages. tkinter ships with Python; if it's "
                      "absent, reinstall Python with the tcl/tk option.\n"
                      + (r.stderr or ""))
            return False
        return True

    # ---- show displays ---------------------------------------------------
    def on_view(self):
        if not self.have_installer():
            self._log("\nClick \u201cDownload files\u201d first.\n")
            return
        if self.view_proc and self.view_proc.poll() is None:
            self._log("\nThe display window is already open.\n")
            return
        threading.Thread(target=self._view_worker, daemon=True).start()

    def _view_worker(self):
        if not self._ensure_deps():
            return
        self._log("\nOpening the display window — shows the headset in both Quest "
                  "OS and SteamOS, follows across restarts.\n"
                  "(For the Quest OS view you also need ffmpeg on PATH. "
                  "Keys: L/R/B eyes, +/- size, F fullscreen, M sound.)\n")
        try:
            self.view_proc = subprocess.Popen(
                [python_cmd(), self.installer_path(), "view"], cwd=self.repo_dir,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, bufsize=1, **_no_window())
        except Exception as e:  # noqa: BLE001
            self._log(f"\nCouldn't open the display window: {e}\n")
            return
        for line in self.view_proc.stdout:   # surface any error until it closes
            self._log(line)

    # ---- download files --------------------------------------------------
    def on_download(self):
        self._run_in_thread(self._download_flow)

    def _download_flow(self):
        self._log("\n" + "=" * 60 + "\nDownloading SteamOS-q3 from GitHub\n" + "=" * 60 + "\n")
        try:
            bootstrap(self.repo_dir, self._log)
        except Exception as e:  # noqa: BLE001
            self._log(f"\nDownload failed: {e}\n"
                      "Check your internet connection and try again.\n")

    # ---- step runner -----------------------------------------------------
    def _run_step(self, command, initial_feed=None, prompt=None, extra=(), program=None, talk=None):
        """talk: gets every line, what it returns is typed."""
        installer = self.installer_path()
        if not os.path.isfile(installer):
            self._log("\nERROR: installer not found. Click \u201cDownload files\u201d first.\n")
            return 1
        try:
            proc = subprocess.Popen(
                [python_cmd(), *(program or (installer, command)), *extra], cwd=self.repo_dir,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, **_no_window())
        except Exception as e:  # noqa: BLE001
            self._log(f"\nERROR launching the installer: {e}\n")
            return 1

        def say(text):
            try:
                proc.stdin.write((text.rstrip("\n") + "\n").encode())
                proc.stdin.flush()
            except Exception:  # noqa: BLE001
                pass
        self.began = self.heard = time.time()
        self.step = command
        try:
            if initial_feed is not None:
                say(initial_feed)
            # newline="": a line that ends in \r is progress and replaces the one before
            progress = False
            for line in io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace", newline=""):
                self.heard = time.time()
                if line.endswith("\r"):
                    if line.strip():
                        self._log("\r" + line.rstrip())
                        progress = True
                    continue
                self._log(("\r" if progress else "") + line.rstrip("\r\n") + "\n")
                progress = False
                if prompt and prompt[0] in line:
                    _, title, message, yes_phrase = prompt
                    say(yes_phrase if self._ask_main(title, message) else "")
                    prompt = None
                answer = talk(line) if talk else None
                if answer is not None:
                    say(answer)
            try:
                proc.stdin.close()
            except Exception:  # noqa: BLE001
                pass
            proc.wait()
        finally:
            self.step = None
        return proc.returncode

    def _ask_main(self, title, message):
        result = queue.Queue(maxsize=1)
        self.after(0, lambda: result.put(messagebox.askyesno(title, message)))
        return result.get()

    def _run_in_thread(self, fn):
        if self.busy:
            return
        self._set_busy(True)
        def wrapper():
            try:
                fn()
            finally:
                self.after(0, self._finish_action)
        threading.Thread(target=wrapper, daemon=True).start()

    def _finish_action(self):
        # Clear busy BEFORE re-checking, or on_check's early-out would skip the
        # re-read and leave the buttons frozen (looks like the headset vanished).
        self.busy = False
        self.on_check()

    # ---- actions ---------------------------------------------------------
    def on_install(self):
        if self.waiting:            # the button says "Stop waiting" now
            self.waiting = False
            return
        found = room_and_heat()
        why = not_now(found, heat=False)
        if why:
            self._log("\nNot installing yet:\n" + "".join(f"  - {w}\n" for w in why) + "Then click Install SteamOS again.\n")
            messagebox.showwarning("Install SteamOS", "\n\n".join(why))
            return
        most = most_gb(found["free"]) if found["free"] is not None else USUAL_GB
        size = simpledialog.askinteger(
            "Size of SteamOS",
            (f"{found['free']:.0f} GB are free in the headset.\n" if found["free"] is not None else "") +
            f"How many GB should SteamOS get, with all its games?\n\nFrom {LEAST_GB} to {most}. Quest OS keeps the rest.\n"
            "It can only be changed later by installing again.",
            parent=self, minvalue=LEAST_GB, maxvalue=most, initialvalue=min(USUAL_GB, most // 10 * 10))
        if size is None:
            return
        again = True
        if copied_already(self.repo_dir):
            again = not messagebox.askyesno(
                "Files are already copied",
                "The files from this headset are already on this PC from last time.\n\n"
                "Yes: use them, this saves some minutes.\nNo: copy them again.")
        warm = (f"\n\nThe headset is {found['heat']:.1f} C warm now. The installation waits until it is "
                f"{WARMEST:.0f} C or less, then goes on by itself. Lay the headset down with nothing on it."
                if too_warm(found) else "")
        if not messagebox.askyesno(
            "Install SteamOS",
            f"This downloads SteamOS (~10 GB to this PC, only once), reserves {size} GB inside "
            "Quest OS and installs SteamOS there. Your Quest apps and data stay. "
            f"It can take a while and needs the headset plugged in.{warm}\n\nProceed?"):
            return
        self._run_in_thread(lambda: self._install_flow(size, again))

    def _wait_until_cool(self):
        """True when it is cool enough. Waits as long as it takes, the button ends it."""
        found = room_and_heat()
        if not too_warm(found):
            return True
        self._log(f"\nThe headset is too warm. Waiting until it is {WARMEST:.0f} C or less, then it goes on by itself.\n"
                  "Lay it down with nothing on it, and leave the cable in. Its screen goes off and fast\n"
                  "charging pauses until then.\n\n")
        self.waiting = True
        self.after(0, lambda: self.btn["install"].configure(text="Stop waiting", state="normal"))
        silent, cool = 0, False
        fast_charging(False)
        try:
            _adb("shell", "input", "keyevent", "223")   # screen off
        except Exception:  # noqa: BLE001
            pass
        try:
            while self.waiting:
                found = room_and_heat()
                if found["heat"] is None:
                    silent += 1
                    if silent >= 6:
                        self._log("\nThe headset does not answer any more. Check the cable, then click Install SteamOS again.\n")
                        break
                else:
                    silent = 0
                    self._log(f"\r  now {found['heat']:.1f} C, goes on at {WARMEST:.0f} C")
                    if found["heat"] <= WARMEST:
                        cool = True
                        break
                for _ in range(10):
                    if self.waiting:
                        time.sleep(1)
            else:
                self._log("\nStopped waiting. Nothing was installed.\n")
        finally:
            fast_charging(True)
            self.waiting = False
            self.after(0, lambda: self.btn["install"].configure(text="Install SteamOS", state="disabled"))
        if cool:
            self._log("\nCool enough, going on.\n")
        return cool

    def _prepare(self):
        """Copies everything needed. What an interrupted copy leaves is not used later."""
        work = os.path.join(self.repo_dir, "work")
        os.makedirs(work, exist_ok=True)
        mark = os.path.join(work, COPYING)
        open(mark, "w").close()
        if self._run_step("prepare") != 0:
            return False
        os.remove(mark)
        return True

    def _install_flow(self, size, again=True):
        if not self._ensure_deps():
            self._log("\nCan't install without the required Python packages.\n")
            return
        self._log("\nChecking what this PC needs:\n")
        lacks = pc_lacks(self._log)
        if lacks:
            self._log("Not installing yet, on this PC:\n" + "".join(f"  - {w}\n" for w in lacks) + "Then click Install SteamOS again.\n")
            return
        if again:
            # the installer checks the heat before copying too
            if not self._wait_until_cool():
                return
            self._log("\n" + "=" * 60 + "\nSTEP: prepare (download + copy, changes nothing)\n" + "=" * 60 + "\n")
            if not self._prepare():
                self._log("\nprepare didn't finish. Fix the issue above and retry.\n")
                return
        else:
            self._log("\nUsing the files copied from this headset last time.\n")
        if not self._wait_until_cool():   # the copying takes long and warms it up
            return
        why = not_now(room_and_heat())
        if why:
            self._log("\nPrepared, but not installing yet:\n" + "".join(f"  - {w}\n" for w in why) +
                      "Then click Install SteamOS again. The copied files are kept.\n")
            return
        if self._run_step("install", initial_feed=AGREE, extra=("--size", str(size))) != 0:
            self._log("\ninstall didn't finish cleanly. You can retry, or Uninstall a partial install.\n")
            return
        self._log("\nInstalled. Next: Test boot, then Enable app.\n")

    def on_try(self):
        if not messagebox.askyesno(
            "Test boot",
            "The headset will restart into SteamOS from memory (nothing on disk "
            "changes except SteamOS's own). Holding power 10s always returns to Quest OS.\n\nStart the "
            "test boot now?"):
            return
        dialog = WifiDialog(self, headset_wifi(), headset_fan() if self._knows_fan() else None)
        wifi, fan = dialog.result, dialog.fan
        if wifi is None:
            return
        self._run_in_thread(lambda: self._try_flow(wifi, fan))

    def _knows_fan(self):
        """Installer files before 0.6.7 have no --fan."""
        try:
            with open(self.installer_path(), encoding="utf-8") as f:
                return '"--fan"' in f.read()
        except OSError:
            return False

    def _try_flow(self, wifi=(), fan=None):
        self._log("\n" + "=" * 60 + "\nSTEP: try (test boot)\n" + "=" * 60 + "\n")
        work = os.path.join(self.repo_dir, "work")
        ours, program = os.path.join(work, "start-wifi.img"), None
        try:
            if wifi:
                try:
                    with open(os.path.join(work, "start.img"), "rb") as f:
                        image = start_with_wifi(f.read(), *wifi)
                    with open(ours, "wb") as f:
                        f.write(image)
                except (OSError, ValueError, zlib.error, struct.error) as e:
                    self._log(f"\nThe Wi-Fi could not be added: {e}\nNothing was started.\n")
                    return
                program = ("-c", TRY_WITH, os.path.dirname(self.installer_path()), ours)
                self._log("SteamOS gets the Wi-Fi with this start. You do not need the black windows or the terminal:\n"
                          "Steam appears in the headset after some minutes. Sign in with the QR code and the Steam app on a phone.\n"
                          "No Steam after 10 minutes? Then the name or password was wrong: hold power 10 s and do the test boot again.\n\n")
            code = self._run_step(
                "try", initial_feed="start", program=program, extra=() if fan is None else ("--fan", "full" if fan else "auto"),
                prompt=("Did SteamOS start", "Test boot",
                        "Answer this at the very end, leave it open until then.\n\nDid SteamOS start, AND did Quest OS come back after a "
                        "restart?\n\nClick Yes only if BOTH worked.", "both worked"))
        finally:
            try:
                os.remove(ours)   # the password is in it
            except OSError:
                pass
        self._log("\nTest passed. Next: Enable app.\n" if code == 0
                  else "\nTest didn't complete. You can do it again.\n")

    def on_enable(self):
        if not messagebox.askyesno(
            "Enable the Start SteamOS app",
            "This lets the SteamOS app in Quest OS switch the startup by itself. "
            "SteamOS restores Quest OS's startup on every boot.\n\nEnable it?"):
            return
        self._run_in_thread(lambda: self._simple_step(
            "enable", FLASH, "Enabled. Open the SteamOS app in the headset; keep "
            "the cable in the first time."))

    def on_update(self):
        there, newest = self.state.get("version"), self.state.get("newest")
        if there and newest and not older(there, newest):
            self._log(f"\nThe headset has the newest version already ({there}).\n")
            messagebox.showinfo("Update", f"The headset has the newest version already ({there}).\n\n"
                                "Was it updated just now? Then do Test boot and Enable app, if you have not yet.")
            return
        level = room_and_heat()["level"]   # the heat is the installer's: it also turns the fan on
        if level is not None and level < EMPTIEST:
            why = f"The battery is at {level:.0f} %, it must be {EMPTIEST} % or more. Charge it first."
            self._log(f"\nNot updating yet:\n  - {why}\nThen click Update again.\n")
            messagebox.showwarning("Update", why)
            return
        if not messagebox.askyesno(
            "Update SteamOS",
            f"On the headset: {self._words(there)}\nNewest: {newest or 'unknown, GitHub did not answer'}\n\n"
            "This downloads the newest version and puts it onto the headset. Your games, saves, the Steam "
            "sign-in and Wi-Fi stay. Keep the headset plugged in and in Quest OS.\n\n"
            "If it is interrupted, click Update again and it goes on.\n\n"
            "Afterwards do Test boot and Enable app once more: until then the SteamOS app in the headset "
            "is switched off.\n\nUpdate now?"):
            return
        self._run_in_thread(lambda: self._update_flow(newest))

    def _update_flow(self, newest=None):
        def tell(why):
            self._log(f"\nNot updated:\n{why}\n")
            self.after(0, lambda: messagebox.showwarning("Update", why))
        self._log("\n" + "=" * 60 + "\nSTEP: update\n" + "=" * 60 + "\n")
        if not self._ensure_deps():
            tell("The Python packages the installer needs are missing, see the text in the window.")
            return
        lacks = pc_lacks(self._log, linux=False)
        if lacks:
            tell("\n".join(lacks))
            return
        try:
            if not self.have_installer():
                bootstrap(self.repo_dir, self._log)
            elif not knows_update(self.installer_path()):
                replace_installer(self.repo_dir, self._log)
        except Exception as e:  # noqa: BLE001
            tell(f"The download failed: {e}\n\nCheck the internet connection, then click Update again.")
            return
        talk = UpdateTalk(newest)
        code = self._run_step("update", talk=talk)
        if code != 0 and talk.half_done():
            if not self._ask_main("Update", "The last update was interrupted in the middle of a file. The version before it has to be "
                                  "put back first, then the update starts again. Games, saves and the sign-in stay.\n\nGo on?"):
                self._log("\nNot updated. Click Update again to go on.\n")
                return
            talk = UpdateTalk(newest)
            if self._run_step("undo", initial_feed="undo", talk=talk) != 0:
                tell("The version before is not back yet, do not start SteamOS now.\n\n" + talk.problem())
                return
            talk = UpdateTalk(newest)
            code = self._run_step("update", talk=talk)
        if code == 0 and talk.current:
            self._log("\nNothing to update, the headset has this version already.\n")
        elif code == 0 and talk.done:
            self._log("\nUpdated. Next: Test boot, then Enable app. In Test boot choose \u201cWi-Fi is set up already\u201d.\n")
            self.after(0, lambda: messagebox.showinfo(
                "Update", "The update is on the headset.\n\nNext: click Test boot and choose \u201cWi-Fi is set up already\u201d. "
                "When SteamOS has started and Quest OS is back, click Enable app."))
        else:
            tell(talk.problem())

    def on_remove(self):
        if not messagebox.askyesno(
            "Uninstall SteamOS",
            "This DELETES SteamOS and everything in it — games, saves, settings. "
            "Quest OS stays exactly as it is and gets the space back.\n\nThis "
            "cannot be undone. Uninstall SteamOS?"):
            return
        self._run_in_thread(lambda: self._simple_step(
            "remove", DELETE, "SteamOS removed. The space is back with Quest OS."))

    def _simple_step(self, command, feed, done_msg):
        self._log("\n" + "=" * 60 + f"\nSTEP: {command}\n" + "=" * 60 + "\n")
        if self._run_step(command, initial_feed=feed) == 0:
            self._log(f"\n{done_msg}\n")
        else:
            self._log(f"\n{command} didn't finish cleanly (see above).\n")


def main():
    app = WizardApp()
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import ctypes   # programs started from here must not find the exe's own DLLs first
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    app.mainloop()


if __name__ == "__main__":
    main()
