"""sudo python3 -m unittest test_encrypted (Linux, root, dmsetup): the installer's writing on a file system that is encrypted as a whole,
like Quest OS's /data. Everything happens in a file of this PC."""
import hashlib, io, os, pathlib, random, shutil, subprocess, tempfile, unittest
import storage as S

TOOLS = pathlib.Path(__file__).resolve().parent.parent / "tools"
MIB = 1 << 20


def do(*words, **more):
    return subprocess.run([str(word) for word in words], check=True, capture_output=True, **more).stdout


@unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() == 0 and shutil.which("dmsetup"), "needs root and dmsetup")
class Encrypted(unittest.TestCase):
    def setUp(self):
        self.at = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.at)
        for name in ("q3setup", "q3disk"):
            do("gcc", "-O1", "-g", "-fsanitize=address,undefined", "-o", self.at / name, TOOLS / f"{name}.c")
        with open(self.at / "storage", "wb") as file:
            file.truncate(400 * MIB)
        self.raw = do("losetup", "--show", "-f", self.at / "storage").decode().strip(); self.addCleanup(do, "losetup", "-d", self.raw)
        self.name = f"q3test{os.getpid()}"
        do("dmsetup", "create", self.name, "--table", f"0 {400 * MIB // 512} crypt aes-xts-plain64 {'5a' * 32}{'c3' * 32} 0 {self.raw} 0"); self.addCleanup(do, "dmsetup", "remove", "--retry", self.name)
        self.data = self.at / "data"; self.data.mkdir()
        do("mkfs.ext4", "-q", "-b", "4096", f"/dev/mapper/{self.name}"); do("mount", f"/dev/mapper/{self.name}", self.data)
        self.mounted = True; self.addCleanup(self.umount)
        # other people's files around it, with gaps, so that the space comes in many pieces
        for number in range(180):
            (self.data / f"other{number}").write_bytes(os.urandom(2 * MIB)) if number < 170 else None
        os.sync()
        for number in range(0, 170, 2):
            (self.data / f"other{number}").unlink()
        os.sync()
        self.others = {path: hashlib.sha256(path.read_bytes()).digest() for path in self.data.glob("other*")}
        self.image, self.map = self.data / "disk.img", self.at / "map"
        do("fallocate", "-l", 120 * MIB, self.image)
        self.map.write_bytes(do(self.at / "q3setup", "map", self.image)); self.found = S.pieces(self.map.read_text(), 400 * MIB // 512)
        self.assertGreater(len(self.found), 20)

    def umount(self):
        if self.mounted:
            do("umount", self.data); self.mounted = False

    def run_(self, name, *words, **more):
        return subprocess.run([str(word) for word in (self.at / name, *words)], capture_output=True, env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0"}, **more)

    def setup_(self, step, *more, **options):
        return self.run_("q3setup", step, self.map, self.image, self.raw, *more, **options)

    def test_whole_way(self):
        size = S.room(self.found); source = self.at / "source"
        with open(source, "wb") as file:
            file.truncate(size); file.write(os.urandom(30 * MIB + 4096)); file.seek(40 * MIB); file.write(bytes(8192)); file.seek(size - 4096); file.write(os.urandom(4096))
        out = io.BytesIO()
        with open(source, "rb") as file:
            ranges, want = S.stream(file, size, out)
        # issue 1: a marker that goes through the file system arrives encrypted
        with open(self.image, "r+b") as file:
            file.write(b"Q3-STEAMOS-DISK"); file.flush(); os.fsync(file.fileno())
        with open(self.raw, "rb") as file:
            file.seek(self.found[0][0] * 512); self.assertNotEqual(file.read(15), b"Q3-STEAMOS-DISK")
        self.assertEqual(self.setup_("write", input=out.getvalue()).returncode, 1)          # no markers yet: refused
        self.assertEqual(self.setup_("prove").returncode, 0)
        do("chattr", "+i", self.image); self.addCleanup(lambda: self.mounted and do("chattr", "-i", self.image))
        said = self.setup_("mark"); self.assertEqual(said.returncode, 0, said.stderr)
        self.assertEqual(self.run_("q3disk", "check", self.map, self.raw).returncode, 0)
        portions = list(S.portions(io.BytesIO(out.getvalue()), 7 * MIB)); self.assertGreater(len(portions), 4)
        for portion, count in portions:
            said = self.setup_("write", input=portion); self.assertEqual((said.returncode, said.stdout), (0, b"OK %d bytes\n" % count), said.stderr)
        (self.at / "list").write_text("".join(f"{a} {b}\n" for a, b in ranges))
        back = self.setup_("read", self.at / "list"); self.assertEqual(hashlib.sha256(back.stdout).hexdigest(), want)
        # the bare storage as SteamOS sees it
        with open(self.raw, "rb") as disk, open(source, "rb") as file:
            here = 0
            for start, length in self.found:
                disk.seek(start * 512 + 4096); there, sent = disk.read(length * 512 - 4096), file.read(length * 512 - 4096)
                for at in range(0, len(sent), 4096):   # what was never sent keeps whatever the storage held before
                    if any(first <= here + at < first + many for first, many in ranges):
                        self.assertEqual(there[at:at + 4096], sent[at:at + 4096], (start, at))
                here += len(sent)
        for broken in (out.getvalue()[:-12], out.getvalue()[:-13], out.getvalue()[:5000], S.END.pack(size, 4096) + bytes(4096), b""):
            self.assertEqual(self.setup_("write", input=broken).returncode, 1, broken[:20])
        self.assertEqual(self.run_("q3disk", "check", self.map, self.raw).returncode, 0)
        # Quest OS's own files and its file system are untouched, also after a new start
        do("chattr", "-i", self.image); self.umount(); do("e2fsck", "-fn", f"/dev/mapper/{self.name}"); do("mount", f"/dev/mapper/{self.name}", self.data); self.mounted = True
        self.assertEqual({path: hashlib.sha256(path.read_bytes()).digest() for path in self.data.glob("other*")}, self.others)
        self.assertEqual(self.run_("q3disk", "check", self.map, self.raw).returncode, 0)

    def test_wrong_place(self):
        """A map or a disk that does not belong to the file: nothing may be written."""
        def places():   # the file's own places on the bare storage; the file system's bookkeeping elsewhere changes by itself
            os.sync()
            with open(self.at / "storage", "rb") as file:
                return [(file.seek(a * 512), hashlib.sha256(file.read(b * 512)).digest()) for a, b in self.found]
        before = places(); good = self.map.read_text(); lines = good.splitlines()
        start, length = map(int, lines[3].split())
        for wrong in (lines[:-1], lines[::-1], [*lines[:3], f"{start + 8} {length}", *lines[4:]], [*lines[:3], f"{start} {length + 8}", *lines[4:]]):
            self.map.write_text("\n".join(wrong) + "\n")
            for step in ("prove", "mark", "write"):
                self.assertEqual(self.setup_(step, input=b"").returncode, 2, step)
        self.assertEqual(places(), before)
        self.assertEqual({path: hashlib.sha256(path.read_bytes()).digest() for path in self.data.glob("other*")}, self.others)
        self.map.write_text(good)
        with open(self.at / "elsewhere", "wb") as file:
            file.truncate(400 * MIB)
        shifted = do("losetup", "--show", "-f", "-o", 4096, self.at / "storage").decode().strip()   # the right storage, one block off
        try:
            for disk in (self.at / "elsewhere", shifted):
                said = self.run_("q3setup", "prove", self.map, self.image, disk); self.assertEqual(said.returncode, 1); self.assertIn(b"not where the map says", said.stderr)
        finally:
            do("losetup", "-d", shifted)


if __name__ == "__main__":
    unittest.main()
