"""python -m unittest test_setup: which headsets the installer refuses, and that it can only start things from memory. No headset needed."""
import pathlib, re, unittest
import setup

GOOD = """device eureka
build 53145330044500520
slot _a
state orange 0
boot_a sde9 171056 196608
userdata sda11 17994048 972975768
lun 0:0:0:4 0:0:0:0
blocks 4096 4096
data ext4
free 464569688
battery 80 330
mark """ + "11" * 32 + "865300000000000085b3000000000000" + "000000000000" + "5" + "400" + "62006f006f0074005f00610000000000" + "00" * 56 + """
boot_sum """ + "ab" * 32 + """
ours 0
there no
OK
"""


class Setup(unittest.TestCase):
    def test_good(self):
        self.assertEqual(setup.judge(GOOD), [])
        self.assertEqual(setup.judge(GOOD, 100 * 10**9), [])

    def test_refused(self):
        for before, after in (("eureka", "panther"), ("53145330044500520", "53145330099900520"), ("slot _a", "slot _b"), ("orange 0", "green 1"), ("171056", "171064"), ("sde9", "sde10"), ("196608", "196616"),
                              ("sda11", "sda12"), ("0:0:0:4", "0:0:0:5"), ("4096 4096", "512 4096"), ("ext4", "f2fs"), ("0000005400", "0000009400"), ("0000005400", "0000001400"), ("ours 0", "ours 1"), ("battery 80", "battery 14"),
                              ("330", "430"), ("OK\n", ""), ("device eureka\n", ""), ("battery 80 330\n", "battery\n"), ("lun 0:0:0:4 0:0:0:0\n", "")):
            self.assertIn(before, GOOD)
            self.assertTrue(setup.judge(GOOD.replace(before, after)), (before, after))
        self.assertTrue(setup.judge(GOOD.replace("464569688", "90000000"), 100 * 10**9))
        self.assertTrue(setup.judge(GOOD.replace("there no", "there yes"), 100 * 10**9))
        self.assertTrue(setup.judge(""))

    def test_battery(self):
        for level, ready in ((15, True), (14, False), (5, False)):
            self.assertEqual(not setup.judge(GOOD.replace("battery 80", f"battery {level}")), ready, level)

    def test_too_warm(self):
        """The fan is turned on before the installer stops, and only then."""
        for heat, steps in (("330", ["facts"]), ("420", ["facts"]), ("421", ["facts", "cool"])):
            done = []

            class Headset:
                def step(self, name, **more):
                    done.append(name)
                    return GOOD.replace("battery 80 330", f"battery 80 {heat}")
            if len(steps) == 1:
                setup.looked(Headset())
            else:
                with self.assertRaises(SystemExit) as said:
                    setup.looked(Headset())
                self.assertIn("42.1 C", str(said.exception))
            self.assertEqual(done, steps)

    def test_new_files(self):
        patch = (pathlib.Path(setup.__file__).parent.parent / "patches" / "base.patch").read_text(encoding="utf-8", errors="replace")
        found = setup.new_files(patch)
        self.assertEqual(len(found), len(re.findall("^new file mode", patch, re.M)))
        self.assertIn("quest3/usb-root", found)
        self.assertNotIn("image/src/init/init", found)
        self.assertFalse([name for name in found if name.startswith("/") or ".." in name])

    def test_fan_always_full(self):
        image = b"ANDROID!" + b"x" * 40 + b"quest3_steamos=1 q3s_log=0 q3s_fan=auto" + bytes(5000) + b"q3s_fan=auto"
        loud = setup.full_fan(image)
        self.assertEqual(len(loud), len(image))
        self.assertEqual(loud, image.replace(b"q3s_fan=auto", b"q3s_fan=full", 1))   # only in the start line
        self.assertIsNone(setup.full_fan(image.replace(b" q3s_fan=auto", b"", 1)))   # a start from before 0.6.7

    def test_never_flashes(self):
        text = pathlib.Path(setup.__file__).read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r'headset\.fastboot, "-s", \w+(?:\[0\])?, "(\w+)"', text)), {"getvar", "boot"})
        for word in ("flash", "erase", "set_active", "set-active", "oem", "format", "delete-logical"):
            self.assertNotIn(f'"{word}"', text)


if __name__ == "__main__":
    unittest.main()
