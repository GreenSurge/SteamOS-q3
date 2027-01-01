"""A window on the PC with what the headset's screens show, over the cable, in SteamOS (with sound) and in Quest OS. It follows a restart
from one to the other by itself. Quest OS's picture comes from Android's own screenrecord through adb, and needs ffmpeg on the PC.
Keys: L left eye, R right eye, B both, + and - size, F full screen, Esc leaves it, M sound."""
import ctypes
import io
import pathlib
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

import terminal

PICTURES, SOUND, MAP_SIZE = 10813, 10816, 8 + 2 * 97 * 97 * 2 * 4
CELLS, WIDE = 30, .82
MARK = 20000001   # bits a second; the odd number marks our own recording
WIDTH, HEIGHT = 2064, 1104   # Quest OS's picture, both eyes: half of the screens' pixels
KEPT = pathlib.Path(__file__).resolve().parent.parent / "work" / "lens.map"   # SteamOS hands over the headset's own lens table, Quest OS has none
NAMES = {"l": "left eye", "r": "right eye", "b": "both eyes"}


def receive(link, count):
    data = bytearray()
    while len(data) < count:
        part = link.recv(count - len(data))
        if not part:
            raise OSError("the headset hung up")
        data += part
    return bytes(data)


def find(port):
    """A connection to the headset, or None."""
    for family, place in [(socket.AF_INET, (terminal.V4, port))] + [(socket.AF_INET6, (terminal.ADDRESS, port, 0, index)) for index, _ in socket.if_nameindex()]:
        link = socket.socket(family, socket.SOCK_STREAM)
        link.settimeout(0.5)
        try:
            link.connect(place)
        except OSError:
            link.close()
            continue
        link.settimeout(5)
        link.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return link


class Lens:
    """Takes the lens correction out again, with the headset's own measured table. Without one the picture stays bent."""
    def __init__(self, data):
        self.table = struct.unpack_from(f"<{2 * 97 * 97 * 2}f", data, 8)
        self.grids = [self.grid(eye) for eye in (0, 1)]   # 1 = the right eye, in the left half of the memory

    def ray(self, eye, u, v):
        a, b = min(max(u, 0), 1) * 96, min(max(v, 0), 1) * 96
        i, j = min(int(a), 95), min(int(b), 95)
        a, b = a - i, b - j
        at = lambda i, j, k: self.table[((eye * 97 + j) * 97 + i) * 2 + k]
        return [(at(i, j, k) * (1 - a) + at(i + 1, j, k) * a) * (1 - b) + (at(i, j + 1, k) * (1 - a) + at(i + 1, j + 1, k) * a) * b for k in (0, 1)]

    def place(self, eye, x, y, u, v):
        """Where on the screen a direction is (Newton's method)."""
        for _ in range(12):
            p, q, r = self.ray(eye, u, v), self.ray(eye, u + .004, v), self.ray(eye, u, v + .004)
            a, b, c, d = (q[0] - p[0]) / .004, (r[0] - p[0]) / .004, (q[1] - p[1]) / .004, (r[1] - p[1]) / .004
            size = a * d - b * c
            if abs(size) < 1e-6:
                break
            dx, dy = x - p[0], y - p[1]
            u, v = min(1, max(0, u + (d * dx - b * dy) / size)), min(1, max(0, v + (a * dy - c * dx) / size))
            if abs(dx) + abs(dy) < 1e-4:
                break
        return u, v

    def grid(self, eye):
        rows = []
        for j in range(CELLS + 1):
            row = []
            for i in range(CELLS + 1):   # a little towards the ear: on the nose side the screen ends earlier
                u, v, x, y = .5, .5, (2 * i / CELLS - 1) * WIDE + (.17 if eye else -.17), (1 - 2 * j / CELLS) * WIDE
                for k in range(1, 6):   # from the middle outwards
                    u, v = self.place(eye, x * k / 5, y * k / 5, u, v)
                row.append((u, v))
            rows.append(row)
        return rows

    def straight(self, picture, eye, left, width, size):
        from PIL import Image
        grid, cells, edge = self.grids[eye], [], [round(k * size / CELLS) for k in range(CELLS + 1)]
        at = lambda spot: (left + spot[0] * width, spot[1] * picture.height)
        for j in range(CELLS):
            for i in range(CELLS):
                cells.append(((edge[i], edge[j], edge[i + 1], edge[j + 1]), (*at(grid[j][i]), *at(grid[j + 1][i]), *at(grid[j + 1][i + 1]), *at(grid[j][i + 1]))))
        return picture.transform((size, size), Image.Transform.MESH, cells, Image.Resampling.BILINEAR)


def draw(picture, eyes, size, lens, whole=False):
    """A picture of the headset as the window shows it. eyes: l, r or b. whole: both eyes are in it, whatever was asked for."""
    from PIL import Image
    half = picture.width // 2

    def one(eye, left, width, size):
        if lens:
            return lens.straight(picture, eye, left, width, size)
        return picture.crop((left, 0, left + width, picture.height)).resize((size, size), Image.Resampling.BILINEAR)
    if eyes != "b" and whole:
        return one(1, 0, half, size) if eyes == "r" else one(0, half, half, size)
    if eyes != "b":
        return one(int(eyes == "r"), 0, picture.width, size)
    size = size * 3 // 4
    both = Image.new("RGB", (2 * size + 6, size))
    both.paste(one(0, half, half, size), (0, 0))
    both.paste(one(1, 0, half, size), (size + 6, 0))
    return both


class Sound:
    """The headset's sound on this PC's normal output."""
    RATE, PIECE, COUNT = 48000, 3840, 24

    class Format(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("tag", ctypes.c_uint16), ("channels", ctypes.c_uint16), ("rate", ctypes.c_uint32), ("bytes", ctypes.c_uint32), ("align", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("extra", ctypes.c_uint16)]

    class Head(ctypes.Structure):
        _fields_ = [("data", ctypes.c_void_p), ("size", ctypes.c_uint32), ("got", ctypes.c_uint32), ("user", ctypes.c_void_p), ("flags", ctypes.c_uint32), ("loops", ctypes.c_uint32), ("next", ctypes.c_void_p), ("reserved", ctypes.c_void_p)]

    def __init__(self):
        self.on, self.played = True, 0
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        player = None if sys.platform == "win32" else next((command for command in (["pacat", "--latency-msec=80", "--format=s16le", "--rate=48000", "--channels=2"], ["aplay", "-q", "-f", "S16_LE", "-r", "48000", "-c", "2"]) if shutil.which(command[0])), None)
        if sys.platform != "win32" and not player:
            return
        while True:
            link = find(SOUND)
            if link:
                try:
                    with link:
                        self.windows(link) if not player else self.linux(link, player)
                except OSError:
                    pass
            time.sleep(1)

    def linux(self, link, player):
        with subprocess.Popen(player, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as running:
            try:
                while True:
                    data = receive(link, self.PIECE)
                    running.stdin.write(data if self.on else bytes(self.PIECE))
                    running.stdin.flush()
                    self.played += 1
            finally:
                running.kill()

    def windows(self, link):
        out, handle, size = ctypes.WinDLL("winmm"), ctypes.c_void_p(), ctypes.sizeof(self.Head)
        wanted = self.Format(1, 2, self.RATE, self.RATE * 4, 4, 16, 0)
        if out.waveOutOpen(ctypes.byref(handle), ctypes.c_uint(0xFFFFFFFF), ctypes.byref(wanted), None, None, 0):
            raise OSError("no sound output")
        buffers = [ctypes.create_string_buffer(self.PIECE) for _ in range(self.COUNT)]
        heads = [self.Head(ctypes.cast(buffer, ctypes.c_void_p).value, self.PIECE) for buffer in buffers]
        at = 0

        def put(data):
            nonlocal at
            ctypes.memmove(buffers[at], data, self.PIECE)
            heads[at].flags &= ~1
            out.waveOutWrite(handle, ctypes.byref(heads[at]), size)
            at = (at + 1) % self.COUNT
        try:
            for head in heads:
                out.waveOutPrepareHeader(handle, ctypes.byref(head), size)
                head.flags |= 1
            while True:
                data = receive(link, self.PIECE)
                waiting = sum(not head.flags & 1 for head in heads)
                if not waiting:
                    for _ in range(3):   # 60 ms in hand
                        put(bytes(self.PIECE))
                if waiting < 5:
                    put(data if self.on else bytes(self.PIECE))
                    self.played += 1
        finally:
            out.waveOutReset(handle)
            out.waveOutClose(handle)


def pictures(link, eyes):
    """Endless: (which eyes, JPEG). eyes() says which are wanted."""
    asked = eyes()
    link.sendall(asked.encode())
    while True:
        count, _, _ = struct.unpack(">IHH", receive(link, 8))
        data, got, asked = receive(link, count), asked, eyes()
        link.sendall(asked.encode())   # the next one is on its way while this one is drawn
        if data:
            yield got, data


def jpeg(data):
    from PIL import Image
    picture = Image.open(io.BytesIO(data))
    picture.load()
    return picture


def quest_os(adb):
    """The serial number of the one Quest 3 that runs Quest OS, or None."""
    try:
        said = subprocess.run([adb, "devices", "-l"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = [line.split()[0] for line in said.splitlines() if " device " in line and "device:eureka" in line]
    return found[0] if len(found) == 1 else None


def stop_recording(adb, serial):
    """While the headset sleeps, screenrecord does not notice by itself that nobody listens any more. Only ours is stopped."""
    try:
        subprocess.run([adb, "-s", serial, "shell", f"pkill -INT -f 'bit-rate {MARK}'"], stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def quest_pictures(adb, ffmpeg, serial, patience=6):
    """Endless: Quest OS's pictures, both eyes, turned like SteamOS's. Ends when the headset sleeps or restarts."""
    from PIL import Image
    # exec-out and not "shell": that one changes line ends on Windows. It ends after 10 minutes at the latest, and is started again then
    source = subprocess.Popen([adb, "-s", serial, "exec-out", f"screenrecord --time-limit 600 --output-format=h264 --bit-rate {MARK} --size {WIDTH}x{HEIGHT} - 2>/dev/null"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    decoder = subprocess.Popen([ffmpeg, "-nostdin", "-v", "error", "-flags", "low_delay", "-probesize", "200000", "-analyzeduration", "0", "-f", "h264", "-i", "-",
                                "-vf", "framestep=3,hflip,vflip", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               stdin=source.stdout, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    source.stdout.close()
    seen, ended = [time.monotonic()], threading.Event()

    def watch():
        while not ended.wait(1):
            if time.monotonic() - seen[0] > patience:
                decoder.kill()
                return
    threading.Thread(target=watch, daemon=True).start()
    try:
        while len(data := decoder.stdout.read(WIDTH * HEIGHT * 3)) == WIDTH * HEIGHT * 3:
            seen[0] = time.monotonic()
            yield Image.frombytes("RGB", (WIDTH, HEIGHT), data)
    finally:
        ended.set()
        decoder.kill()
        decoder.wait()
        decoder.stdout.close()
        source.kill()
        source.wait()
        stop_recording(adb, serial)


def kept_lens():
    return Lens(KEPT.read_bytes()) if KEPT.is_file() and KEPT.stat().st_size == MAP_SIZE else None


def lens_of(link):
    link.sendall(b"m")
    count, _, _ = struct.unpack(">IHH", receive(link, 8))
    data = receive(link, count)
    if len(data) != MAP_SIZE:
        return None
    try:   # for Quest OS's picture
        if KEPT.parent.is_dir():
            KEPT.write_bytes(data)
    except OSError:
        pass
    return Lens(data)


class View:
    def __init__(self):
        import tkinter
        self.window = tkinter.Tk()
        self.window.title("Quest 3 - waiting for the headset")
        self.adb, self.ffmpeg, self.system, self.waiting, self.serial = shutil.which("adb"), shutil.which("ffmpeg"), "", "waiting for the headset", None
        self.window.configure(background="black")
        self.eyes, self.size, self.new, self.photo, self.count, self.full, self.bent = "r", 900, None, None, 0, False, False
        self.label = tkinter.Label(self.window, borderwidth=0, background="black", foreground="white", text="Waiting for the headset. Keep the cable in.", width=60, height=30)
        self.label.pack(expand=True)
        for key in "lrb":
            for name in (key, key.upper()):
                self.window.bind(name, lambda _, key=key: setattr(self, "eyes", key))
        for name, step in (("<plus>", 100), ("<equal>", 100), ("<KP_Add>", 100), ("<minus>", -100), ("<KP_Subtract>", -100)):
            self.window.bind(name, lambda _, step=step: setattr(self, "size", min(1600, max(300, self.size + step))))
        for name in "fF":
            self.window.bind(name, lambda _: self.screen(not self.full))
        self.window.bind("<Escape>", lambda _: self.screen(False))
        self.sound = Sound()
        for name in "mM":
            self.window.bind(name, lambda _: setattr(self.sound, "on", not self.sound.on))
        self.window.bind("<<Picture>>", self.show)
        self.window.after(0, threading.Thread(target=self.receive, daemon=True).start)
        self.window.after(2000, self.title)

    def screen(self, on):
        self.full = on
        self.window.attributes("-fullscreen", on)

    def receive(self):
        while True:
            serial = quest_os(self.adb) if self.adb else None
            if serial:
                self.quest(serial)
                time.sleep(1)
                continue
            self.waiting, self.serial = "waiting for the headset", None
            link = find(PICTURES)
            if link:
                self.system = "SteamOS"
                try:
                    with link:
                        lens = lens_of(link) or kept_lens()
                        self.bent = not lens
                        for eyes, data in pictures(link, lambda: self.eyes):
                            self.put(draw(jpeg(data), eyes, self.size, lens))
                except OSError:
                    pass
            time.sleep(1)

    def quest(self, serial):
        if not self.ffmpeg:
            self.waiting = "Quest OS's picture needs ffmpeg on this PC"
            return
        self.waiting, self.system, lens = "the headset sleeps, or its picture is not there yet", "Quest OS", kept_lens()
        self.bent = not lens
        self.serial = serial
        for picture in quest_pictures(self.adb, self.ffmpeg, serial):
            self.put(draw(picture, self.eyes, self.size, lens, whole=True))

    def put(self, picture):
        self.new = picture
        self.count += 1
        self.window.event_generate("<<Picture>>", when="tail")

    def show(self, _):
        from PIL import ImageTk
        picture, self.new = self.new, None
        if picture is None:
            return
        if not self.photo or (self.photo.width(), self.photo.height()) != picture.size:
            self.photo = ImageTk.PhotoImage(picture)
            self.label.configure(image=self.photo, width=picture.width, height=picture.height)
        else:
            self.photo.paste(picture)

    def title(self):
        sound = ("on" if self.sound.on else "off") if self.sound.played else "none" if self.system == "Quest OS" else "waiting"
        state = f"{self.system}, {NAMES[self.eyes]}{' (lenses not measured)' if self.bent else ''} - {self.count / 2:.0f} pictures/s - sound {sound} - keys L R B, + -, F, M"
        self.window.title("Quest 3 - " + (state if self.count else self.waiting))
        self.count = self.sound.played = 0
        self.window.after(2000, self.title)


if __name__ == "__main__":
    view = View()
    view.window.mainloop()
    if view.serial:
        stop_recording(view.adb, view.serial)
