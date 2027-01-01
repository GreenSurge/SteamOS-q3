"""The check's messages and buttons for made-up PCs and headsets. No headset and no window needed."""
import os, sys, tempfile, shutil
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wizard_gui as w

def check(missing=(), python="py", devices="", su="uid=0(root)", locked="0", there="yes", fail=None):
    def adb(*a, timeout=30):
        if fail: raise fail
        if a[0] == "devices": return "List of devices attached\n" + devices
        return locked if "getprop" in a else su if a[-1] == "id" else there
    log, app = [], mock.Mock()
    app.have_installer = lambda: True; app._log = log.append; app.busy = False; app.after = lambda ms, f: f()
    app.btn = {k: mock.Mock() for k in "check files view install try enable remove".split()}
    app._prereqs = lambda: w.WizardApp._prereqs(app); app._check = lambda: w.WizardApp._check(app)
    app._set_busy = lambda b: w.WizardApp._refresh_buttons(app)
    with mock.patch.object(w, "find_tools", lambda: list(missing)), mock.patch.object(w, "python_cmd", lambda: python), mock.patch.object(w, "_adb", adb):
        w.WizardApp._check_worker(app)
    return "".join(log), {k for k, b in app.btn.items() if b.configure.call_args[1]["state"] == "normal"}

OK, always = "1WMHH\tdevice\n", {"check", "files"}
for name, args, words, on in (
    ("no adb (the report)", dict(missing=["adb", "fastboot"]), "no adb and no fastboot", always),
    ("no adb, no python", dict(missing=["adb", "fastboot"], python=None), "no Python", always),
    ("only fastboot missing", dict(missing=["fastboot"], devices=OK), "no fastboot", always | {"view"}),
    ("no python", dict(python=None, devices=OK), "no Python", always),
    ("adb hangs", dict(fail=TimeoutError("timed out")), "no answer: timed out", always),
    ("nothing plugged in", dict(), "No headset detected", always),
    ("not allowed yet", dict(devices="1WMHH\tunauthorized\n"), "not allowed this PC", always),
    ("locked", dict(devices=OK, locked="1"), "LOCKED", always | {"view"}),
    ("lock unknown", dict(devices=OK, locked=""), "Could not read", always | {"view"}),
    ("no root", dict(devices=OK, su="denied"), "Root (Singularity Magisk) not detected", always | {"view"}),
    ("ready", dict(devices=OK, there="no"), "Click Install SteamOS", always | {"view", "install"}),
    ("installed", dict(devices=OK), "SteamOS IS installed", always | {"view", "try", "enable", "remove"})):
    said, got = check(**args)
    assert words in said, (name, said); assert got == on, (name, got)
    assert ("is unlocked and rooted" in said) == (name in ("only fastboot missing", "no python", "ready", "installed")), (name, said)
    print("ok  ", name)
for sub in ("", "platform-tools", os.path.join("platform-tools-latest-windows", "platform-tools")):   # next to the exe, unpacked in each usual way
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"PATH": "", "LOCALAPPDATA": d, "SystemDrive": d}), mock.patch.object(w, "base_dir", lambda: d), mock.patch("os.path.expanduser", lambda p: d):
        with mock.patch("os.getcwd", lambda: d): assert w.find_tools() == ["adb", "fastboot"]
        os.makedirs(os.path.join(d, sub), exist_ok=True)
        for n in ("adb.exe", "fastboot.exe") if sys.platform == "win32" else ("adb", "fastboot"):
            open(os.path.join(d, sub, n), "w").close(); os.chmod(os.path.join(d, sub, n), 0o755)
        assert w.find_tools() == [] and shutil.which("adb"); print("ok   finds adb in", sub or "the exe's own folder")
# the size and the heat
def press(df, batt, answer=None, yes=True, copied=False, stop=0, lacks=()):
    """-> (the size dialog's limits, what the installer was started with, log)"""
    log, runs, app = [], [], mock.Mock(); app._log = log.append; app.waiting = False; app.repo_dir = tempfile.mkdtemp(); naps = []; adbs = []
    batts = [batt] if isinstance(batt, str) else list(batt); app._wait_until_cool = lambda: w.WizardApp._wait_until_cool(app); app._prepare = lambda: w.WizardApp._prepare(app)
    def nap(s):
        naps.append(s)
        if stop and len(naps) >= stop: app.waiting = False
    def adb(*a, timeout=30):
        adbs.append(" ".join(a))
        return df if "df" in a else (batts.pop(0) if len(batts) > 1 else batts[0]) if "dumpsys" in a else ""; app._ensure_deps = lambda: True
    app._run_step = lambda c, initial_feed=None, prompt=None, extra=(): runs.append((c, *extra)) or 0
    app._run_in_thread = lambda f: f(); app._install_flow = lambda size, again: w.WizardApp._install_flow(app, size, again)
    with mock.patch.object(w, "_adb", adb), mock.patch.object(w.time, "sleep", nap), mock.patch.object(w, "copied_already", lambda repo: copied), mock.patch.object(w, "pc_lacks", lambda log: list(lacks)), mock.patch.object(w, "messagebox") as box, mock.patch.object(w.simpledialog, "askinteger", return_value=answer) as ask:
        box.askyesno.return_value = yes; w.WizardApp.on_install(app)
    charge = [a.split("echo ")[1][0] for a in adbs if "restrict_chg" in a]
    assert charge in ([], ["1", "0"], ["1", "0"] * 2), charge   # always set back
    assert app.waiting is False; shutil.rmtree(app.repo_dir)
    k = ask.call_args[1] if ask.called else None
    return k and (k["minvalue"], k["initialvalue"], k["maxvalue"]), runs, "".join(log)
df = lambda gb: f"Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/sda11 480000000 1 {int(gb * 1e9 / 1024)} 1% /data\n"
batt = lambda heat, level=90: f"Current Battery Service state:\n  level: {level}\n  scale: 100\n  temperature: {heat}\n"
go = lambda n: [("prepare",), ("install", "--size", str(n))]
for name, args, limits, runs, words in (
    ("106 GB free (the report)", (df(106.5), batt(380), 90), (40, 90, 93), go(90), ""), ("plenty free", (df(300), batt(380), 100), (40, 100, 287), go(100), ""),
    ("smallest", (df(53.5), batt(420), 40), (40, 40, 40), go(40), ""), ("too little", (df(52), batt(380)), None, [], "Only 52 GB"),
    ("warm, cools down", (df(106.5), [batt(431), batt(431), batt(431), batt(425), batt(420)], 90), (40, 90, 93), go(90), "Cool enough"),
    ("copying warms it up", (df(300), [batt(380), batt(380), batt(440), batt(440), batt(415)], 100), (40, 100, 287), go(100), "now 41.5"),
    ("copied already, cool", (df(106.5), batt(380), 90, True, True), (40, 90, 93), go(90)[1:], "last time"), ("copied already, warm", (df(106.5), [batt(431)] * 4 + [batt(419)], 90, True, True), (40, 90, 93), go(90)[1:], "Cool enough"),
    ("stop waiting", (df(300), batt(431), 100, True, False, 15), (40, 100, 287), [], "Stopped waiting"), ("unplugged while waiting", (df(300), [batt(431), batt(431), ""], 100), (40, 100, 287), [], "does not answer"), ("no WSL", (df(300), batt(380), 100, True, False, 0, ["WSL with Ubuntu is missing"]), (40, 100, 287), [], "WSL with Ubuntu is missing"), ("battery low", (df(300), batt(380, 49)), None, [], "49 %"),
    ("size dialog cancelled", (df(300), batt(380), None), (40, 100, 287), [], ""), ("unreadable", ("", "", 100), (40, 100, 100), go(100), ""), ("said no", (df(300), batt(380), 100, False), (40, 100, 287), [], "")):
    got = press(*args); assert got[:2] == (limits, runs) and words in got[2], (name, got); print("ok  ", name)
# are the files copied already?
def copied(change=lambda d: None, serial="1WMHH", build="53145330044500520"):
    with tempfile.TemporaryDirectory() as d:
        put = lambda name, text: (os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True), open(os.path.join(d, name), "w", newline="\n").write(text))
        put("patches/base.patch", "a\nb\n"); put("work/base/.ready", "c0mmit " + hashlib.sha256(b"a\nb\n").hexdigest()); put("work/rootfs.img", "x"); put("work/sound/a", "x"); put("work/tracking/tracking.tar.gz", "x"); put("work/tracking/report.txt", "Quest OS build 53145330044500520\n691 files, 369 MB\n")
        put("work/collected.json", json.dumps({"version": "c806113b", "tracking": os.path.join(d, "work", "tracking", "tracking.tar.gz")})); put("work/state.json", json.dumps({"rootfs": "r", "serial": hashlib.sha256(b"1WMHH").hexdigest()})); change(lambda n, t=None: put(n, t) if t is not None else os.remove(os.path.join(d, n)))
        with mock.patch.object(w, "_adb", lambda *a, timeout=30: serial if "get-serialno" in a else build): return w.copied_already(d)
import hashlib, json
assert copied(); assert not copied(serial="other"); assert not copied(serial=""); assert not copied(build="999"); assert not copied(lambda f: f("work/" + w.COPYING, "")); assert not copied(lambda f: f("work/rootfs.img")); assert not copied(lambda f: f("work/state.json")); assert not copied(lambda f: f("patches/base.patch", "newer")); print("ok   copied files: only this headset, this Quest OS, this installer, and finished")
# a real child: its messages come at once, progress replaces itself, questions are answered
import time
with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, "installer")); open(os.path.join(d, "installer", "setup.py"), "w", encoding="utf-8").write("""import sys,time
print('argv', sys.argv[1:]); print('first \u00b0'); time.sleep(1.5)
for i in range(3): print(f'\\r{i}/3 chunks', end='')
print(); print('fed', input()); print('Did SteamOS start'); print('said', repr(input())); sys.exit(3)""")
    for yes in (True, False):
        app, log, t0 = mock.Mock(), [], time.time(); app.repo_dir = d; app.installer_path = lambda: os.path.join(d, "installer", "setup.py"); app._log = lambda x: log.append((time.time() - t0, x)); app._ask_main = lambda *a: yes
        code = w.WizardApp._run_step(app, "try", "start", ("Did SteamOS start", "t", "m", "both worked"), ("--size", "90")); said = [x for _, x in log]
        assert code == 3 and app.step is None and said[0] == "argv ['try', '--size', '90']\n" and said[1] == "first \u00b0\n", said
        assert log[2][0] - log[1][0] > 1.2, log; assert "\r0/3 chunks" in said and "fed start\n" in said and ("said 'both worked'\n" if yes else "said ''\n") in said, said
print("ok   messages come at once")
if sys.platform == "win32":
    for name, git, answers, words in (
        ("no wsl.exe", 1, [(None, "not found")], "not installed or does not answer"), ("no distribution", 1, [(1, "no installed distributions")], "is not installed. In"),
        ("wsl hangs at once", 1, [(None, "")], "does not answer"), ("only docker", 1, [(0, "docker-desktop"), (1, "bash: not found")], "without Ubuntu"),
        ("Ubuntu hangs (the report)", 1, [(0, "Ubuntu"), (None, "")], "WSL does not answer. In PowerShell"), ("Ubuntu fails", 1, [(0, "docker-desktop\nUbuntu-24.04"), (1, "0x80370102")], "--set-default Ubuntu-24.04"),
        ("no git", 0, [(0, "Ubuntu"), (0, "/usr/bin/apt-get")], "git is missing")):
        with mock.patch.object(w.shutil, "which", lambda n: git or None), mock.patch.object(w, "linux_lacks", lambda log: []), mock.patch.object(w, "ask_program", side_effect=answers): got = w.pc_lacks()
        assert len(got) == 1 and words in got[0], (name, got); print("ok  ", name)
    for name, code, said, words, count in (("tools there", 0, "LACKS\nFREE 935\nSYSTEM Ubuntu 24.04", "", 0), ("btrfs-progs installed (the report)", 0, "INSTALLED btrfs-progs\nLACKS\nFREE 935\nSYSTEM U", "", 0),
        ("offline or old Ubuntu", 0, "E: no net\nINSTALLED btrfs-progs\nLACKS btrfs-progs\nFREE 935\nSYSTEM Ubuntu 22.04.5 LTS", "installed in Ubuntu 22.04.5 LTS", 1), ("Ubuntu full", 0, "LACKS\nFREE 11\nSYSTEM U", "only 11 GB", 1), ("apt hangs", None, "", "took too long", 1)):
        with mock.patch.object(w, "ask_program", return_value=(code, said)): got = w.linux_lacks(lambda t: None)
        assert len(got) == count and words in "".join(got), (name, got); print("ok  ", name)
# a program whose own child keeps running and holds the output: back in time all the same
t0 = time.time(); got = w.ask_program([sys.executable, "-c", "import subprocess,sys;print('x',flush=True);subprocess.run([sys.executable,'-c','import time;time.sleep(25)'])"], 2); assert got == (None, "x") and time.time() - t0 < 4, (got, time.time() - t0); print("ok   a hanging program is given up in time")
print("ok   WSL or git missing; on this PC:", w.pc_lacks() or "nothing missing")
assert not w.python_works(os.path.join(tempfile.gettempdir(), "nothing.exe")) and w.python_works(sys.executable); # Wi-Fi in the start image: everything else stays the same, NetworkManager gets name and password exactly
import gzip, struct, zlib, io
real = os.path.join(os.path.dirname(os.path.abspath(w.__file__)), "..", "usb", "x86gpu", "start-now.img")
if os.path.exists(real):
    old = open(real, "rb").read(); name, word = "Käse; \\1 [x]", r" a\b c;#=12 "
    new = w.start_with_wifi(old, name, word); k, r0 = struct.unpack_from("<2I", old, 8); r1 = struct.unpack_from("<I", new, 12)[0]; at = 4096 + k + -k % 4096
    assert len(new) == len(old) and new[:12] == old[:12] and new[16:at + r0] == old[16:at + r0]; tail = new[at + r0:at + r1].lstrip(b"\0"); more = gzip.decompress(tail)
    assert w._from_cpio(more, "etc/q3wifi") == w.wifi_file(name, word) and w._from_cpio(more, "etc/q3s").endswith(w.WIFI_HOOK) and len(w._from_cpio(more, "etc/q3s")) > 5000
    where, size = struct.unpack(">QQ", new[-44:-28]); assert new[where:where + 4] == b"AVB0" and new[:at + r1].find(b"AVB0", at) != where; print("ok   Wi-Fi in the start image, the rest unchanged")
for n, p, good in (("a", "12345678", True), ("a", "", True), ("", "12345678", False), ("a", "1234567", False), ("x" * 33, "12345678", False), ("a", "f" * 64, True), ("a", "g" * 64, False), ("a", "pässword1", False)): assert (w.wifi_problem(n, p) is None) == good, (n, p)
for broken in (b"ANDROID!" + bytes(9000), b""):
    try: w.start_with_wifi(broken, "a", "12345678"); assert False
    except ValueError: pass
# the installer's own "try" gets the other image
with tempfile.TemporaryDirectory() as d:
    open(os.path.join(d, "setup.py"), "w").write("import sys\ndef memory_start(h, i): print('image', i)\ndef main(): print(sys.argv); memory_start(1, 'start.img')\n")
    import subprocess; out = subprocess.run([sys.executable, "-c", w.TRY_WITH, d, "other.img"], capture_output=True, text=True).stdout; assert "image other.img" in out and "['setup.py', 'try']" in out, out
print("ok   Wi-Fi checks, and try starts the image with it")
print("ALL PASS")
