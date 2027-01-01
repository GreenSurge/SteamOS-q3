import io, pathlib, socket, struct, sys, tempfile, threading, unittest, unittest.mock
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import view

try:
    from PIL import Image
except ImportError:
    Image = None


def flat():
    """A lens that bends nothing: direction = place on the screen."""
    table = [value for _ in range(2) for j in range(97) for i in range(97) for value in (2 * i / 96 - 1, 1 - 2 * j / 96)]
    return bytes(8) + struct.pack(f"<{len(table)}f", *table)


class TestView(unittest.TestCase):
    def headset(self, lens, jpeg=b"picture"):
        ours, theirs = socket.socketpair()
        asked = []

        def answer():
            with theirs:
                while key := theirs.recv(1):
                    asked.append(key)
                    data = lens if key == b"m" else jpeg
                    theirs.sendall(struct.pack(">IHH", len(data), 0, 0) + data)
        threading.Thread(target=answer, daemon=True).start()
        ours.settimeout(5)
        return ours, asked

    def test_lens(self):
        link, _ = self.headset(flat())
        with link, tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(view, "KEPT", pathlib.Path(folder) / "lens.map"):
            lens = view.lens_of(link)
            self.assertIsNotNone(view.kept_lens())
        u, v = lens.place(1, 0.5, 0.5, .5, .5)
        self.assertAlmostEqual(u, .75, 3)
        self.assertAlmostEqual(v, .25, 3)

    def test_no_lens(self):
        for answer in (b"", b"\xff\xd8 a picture from an older version"):
            link, _ = self.headset(answer)
            with link:
                self.assertIsNone(view.lens_of(link))

    def test_eyes(self):
        link, asked = self.headset(b"")
        wanted = iter("rlb")
        with link:
            found = view.pictures(link, lambda: next(wanted))
            self.assertEqual([next(found), next(found)], [("r", b"picture"), ("l", b"picture")])
        self.assertEqual(asked[:2], [b"r", b"l"])

    def test_quest_os(self):
        line = "{} device product:eureka model:Quest_3 device:{} transport_id:1\n"
        for said, found in (("", None), (line.format("ONE", "eureka"), "ONE"), (line.format("PHONE", "other"), None),
                            (line.format("ONE", "eureka") + line.format("PHONE", "other"), "ONE"), (line.format("ONE", "eureka") * 2, None), ("ONE unauthorized transport_id:1\n", None)):
            with unittest.mock.patch("subprocess.run", return_value=unittest.mock.Mock(stdout="List of devices attached\n" + said)):
                self.assertEqual(view.quest_os("adb"), found)

    def test_hung_up(self):
        ours, theirs = socket.socketpair()
        theirs.close()
        with ours, self.assertRaises(OSError):
            view.receive(ours, 8)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_draw(self):
        picture, out = Image.new("RGB", (400, 100), (200, 0, 0)), io.BytesIO()
        picture.paste((0, 0, 200), (200, 0, 400, 100))   # the left eye is in the right half
        picture.save(out, "JPEG")
        for lens in (None, view.Lens(flat())):
            both = view.draw(view.jpeg(out.getvalue()), "b", 400, lens)
            self.assertEqual(both.size, (606, 300))
            self.assertGreater(both.getpixel((150, 150))[2], 150)
            self.assertGreater(both.getpixel((456, 150))[0], 150)
            self.assertEqual(view.draw(view.jpeg(out.getvalue()), "r", 300, lens).size, (300, 300))
            whole = view.jpeg(out.getvalue())   # as Quest OS sends it: both eyes, one is cut out here
            self.assertGreater(view.draw(whole, "l", 300, lens, whole=True).getpixel((150, 150))[2], 150)
            self.assertGreater(view.draw(whole, "r", 300, lens, whole=True).getpixel((150, 150))[0], 150)


if __name__ == "__main__":
    unittest.main()
