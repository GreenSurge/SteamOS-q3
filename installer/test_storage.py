"""python3 -m unittest test_storage (Linux: needs gcc, and MODULE=ufs_qcom.ko for the driver's own test)"""
import ctypes, io, os, pathlib, random, re, struct, subprocess, tempfile, unittest
import storage as S

HERE = pathlib.Path(__file__).resolve().parent
BOOT, USER = (171056, 196608), (17994048, 1 << 28)


class Storage(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); self.at = pathlib.Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def module(self):
        path = os.environ.get("MODULE")
        return pathlib.Path(path).read_bytes() if path else b"ELF" * 99 + S.HEAD.pack(S.MARK, 1, 0, 0, 0) + bytes(S.MAX * S.PIECE.size) + b"end"

    def test_maps(self):
        self.assertEqual(S.pieces("80 16\n8 16\n", 1000), [(80, 16), (8, 16)])
        for bad in ("", "8 16\n16 16", "4 16", "8 12", "8 8", "8 16 3", "992 16", "x 8"):
            with self.assertRaises(ValueError, msg=bad):
                S.pieces(bad, 1000)

    def test_driver_refuses(self):
        good = self.module(); full = S.driver(good, [(80, 16)], USER, BOOT)
        self.assertEqual(len(full), len(good))
        for module, user, boot in ((b"nothing", USER, BOOT), (good + good, USER, BOOT), (full, USER, BOOT), (good, (4, 800), BOOT), (good, USER, (171056, 8)), (good, USER, (0, 196608)), (good, (8, 88), BOOT)):
            with self.assertRaises(ValueError):
                S.driver(module, [(80, 16)], user, boot)

    def test_driver_rule(self):
        """The rule in the C code itself, with the table the installer filled in, against a plain list of allowed blocks."""
        text = (HERE.parent / "kernel" / "limit_ufs.py").read_text(encoding="utf-8")
        table = re.search(r"static const volatile struct \{.*?\} q3_table", text, re.S)[0]; rule = text[text.index("/* q3_allowed: begin */"):text.index("/* q3_allowed: end */")]
        code = f"#include <stdint.h>\n#include <stdbool.h>\ntypedef uint32_t u32; typedef uint64_t u64;\n#define Q3_PIECES 4096\n#define Q3_BOOT_LUN 4\n#define READ_ONCE(x) x\n{table.replace('const ', '')};\n{rule}\nint size(void) {{ return sizeof q3_table; }}\nvoid *where(void) {{ return (void *)&q3_table; }}\nint ask(u64 l, u64 a, u64 n, int b) {{ return q3_allowed(l, a, n, b); }}\n"
        (self.at / "rule.c").write_text(code); subprocess.run(["gcc", "-shared", "-fPIC", "-Wall", "-o", self.at / "rule.so", self.at / "rule.c"], check=True)
        lib = ctypes.CDLL(str(self.at / "rule.so")); lib.where.restype = ctypes.c_void_p; lib.ask.argtypes = [ctypes.c_uint64] * 3 + [ctypes.c_int]
        self.assertEqual(lib.size(), S.HEAD.size + S.MAX * S.PIECE.size)
        for count in (0, 1, 2, 809, 4096):
            random.seed(count); found, here = [], 8
            for _ in range(count):
                here += 8 * random.choice((0, 1, 50)); length = 8 * random.randint(2, 40); found.append((here, length)); here += length
            random.shuffle(found)
            if count:
                full = S.driver(self.module(), found, USER, BOOT); table = full[full.index(S.MARK):][:lib.size()]
            else:
                table = S.HEAD.pack(S.MARK, 1, 0, 0, 0).ljust(lib.size(), b"\0")
            ctypes.memmove(lib.where(), table, lib.size())
            piece = {}
            for number, (start, length) in enumerate(found):
                for block in range((USER[0] + start) // 8 + 1, (USER[0] + start + length) // 8):
                    piece[block] = number
            first, last = USER[0] // 8 - 5, (USER[0] + here) // 8 + 60
            for _ in range(30000):
                a, n = random.randint(first, last), random.choice((0, 1, 1, 2, 5, 30))
                want = n > 0 and a in piece and all(piece.get(b) == piece[a] for b in range(a, a + n))
                self.assertEqual(bool(lib.ask(0, a, n, random.randint(0, 1))), want, (count, a, n))
            low, high = BOOT[0] // 8, sum(BOOT) // 8 - 1
            for a, n in ((low, 1), (high, 1), (low, high - low + 1), (low - 1, 1), (low - 1, 2), (high, 2), (high + 1, 1), (0, 1), (low, 0), (2**64 - 1, 2)):
                inside = bool(count) and n > 0 and low <= a and a + n - 1 <= high
                self.assertEqual(bool(lib.ask(4, a, n, 1)), inside, (a, n)); self.assertFalse(lib.ask(4, a, n, 0)); self.assertFalse(lib.ask(3, a, n, 1)); self.assertFalse(lib.ask(1, a, n, 1))

    def test_portions(self):
        file = lambda *parts: io.BytesIO(b"".join(parts)); one, zero = S.END.pack(0, 4096) + b"a" * 4096, S.END.pack(8192, 8192 | S.ZEROS); two = S.END.pack(20480, 4096) + b"b" * 4096
        self.assertEqual(list(S.portions(file(one, zero, two, S.END.pack(16384, 0)), 5000)), [(one + zero + S.END.pack(12288, 0), 12288), (two + S.END.pack(4096, 0), 4096)])
        self.assertEqual(len(list(S.portions(file(one, zero, two, S.END.pack(16384, 0))))), 1); self.assertEqual(list(S.portions(file(S.END.pack(0, 0)))), [])
        for broken in ((one, two), (one, S.END.pack(8192, 0)), (one[:-1],), ()):
            with self.assertRaises(ValueError):
                list(S.portions(file(*broken)))

    def stock(self):
        body = b"ANDROID!" + os.urandom(9992); sign = b"AVB0" + os.urandom(700)
        return (body.ljust(12288, b"\0") + sign).ljust(S.BOOT_SIZE - 64, b"\0") + b"AVBf" + struct.pack(">IIQQQ", 1, 0, 12288, 12288, len(sign)) + bytes(28), sign

    def test_start_image(self):
        stock, sign = self.stock(); ours = (b"ANDROID!" + bytes(100) + S.OURS).ljust(5000, b"\0") + os.urandom(70001)
        full = S.start_image(ours, stock); at, size = struct.unpack(">QQ", full[-44:-28])
        self.assertEqual((len(full), full[:len(ours)], full[at:at + size], full[-64:-60]), (S.BOOT_SIZE, ours, sign, b"AVBf"))
        for image, old in ((ours, full), (stock, stock), (ours, stock[:-1]), (ours, stock[:-64] + bytes(64)), (ours + bytes(S.BOOT_SIZE), stock)):
            with self.assertRaises(ValueError):
                S.start_image(image, old)


if __name__ == "__main__":
    unittest.main()
