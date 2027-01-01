"""python -m unittest test_online: getting a new version, from a pretend GitHub on this computer."""
import hashlib, http.server, io, json, pathlib, shutil, tempfile, threading, unittest, zipfile
import online, setup

REPO = pathlib.Path(online.__file__).resolve().parent.parent


class GitHub(http.server.BaseHTTPRequestHandler):
    files, releases, cut, ranges = {}, [], 0, []

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path.startswith("/releases"):
            data = json.dumps(self.releases).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(data)
            return
        data, at = self.files[self.path.rsplit("/", 1)[1]], 0
        if self.headers["Range"]:
            at = int(self.headers["Range"][6:-1]); GitHub.ranges.append(at)
        self.send_response(206 if at else 200); self.send_header("Content-Length", str(len(data) - at)); self.end_headers()
        if GitHub.cut:
            GitHub.cut -= 1
            self.wfile.write(data[at:at + len(data) // 3])   # the connection breaks
            return
        self.wfile.write(data[at:])


def packed(files):
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return held.getvalue()


class Online(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.place = pathlib.Path(tempfile.mkdtemp())
        front = f"http://127.0.0.1:{self.server.server_port}"
        self.change(online, RELEASES=f"{front}/releases", FILES=f"{front}/files/")
        self.front, GitHub.files, GitHub.releases, GitHub.cut, GitHub.ranges = front, {}, [], 0, []
        self.addCleanup(shutil.rmtree, self.place)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def change(self, module, **new):
        for name, value in new.items():
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, value)

    def release(self, tag, files=None, digest=None, **more):
        assets = []
        for name, data in (files or {}).items():
            GitHub.files[name] = data
            assets.append({"name": name, "browser_download_url": f"{self.front}/files/{name}", "digest": "sha256:" + (digest or hashlib.sha256(data).hexdigest()), "size": len(data)})
        GitHub.releases.append({"tag_name": tag, "draft": False, "prerelease": True, "body": "what is new", "assets": assets} | more)

    def test_newest(self):
        for tag in ("v0.9", "v0.10", "v0.2", "other"):
            self.release(tag)
        self.release("v9.0", draft=True)
        self.assertEqual(online.newest()["version"], "0.10")

    def test_cut_off(self):
        data = bytes(range(256)) * 4000
        self.release("v0.7", {"a.zip": data})
        GitHub.cut = 2
        target = online.download(online.newest()["files"]["a.zip"], self.place / "a.zip")
        self.assertEqual(target.read_bytes(), data)
        self.assertEqual(GitHub.ranges[0], len(data) // 3)
        self.assertEqual([path.name for path in self.place.iterdir()], ["a.zip"])

    def test_refused(self):
        self.change(online.time, sleep=lambda _: None)
        self.release("v0.7", {"a.zip": b"changed on the way"}, digest="ab" * 32)
        entry = online.newest()["files"]["a.zip"]
        for wrong in (entry, ("http://elsewhere/a.zip", *entry[1:]), (entry[0], "", entry[2]), (entry[0], entry[1], 1 << 40)):
            with self.assertRaises(ValueError):
                online.download(wrong, self.place / "a.zip", 2)
        self.assertFalse((self.place / "a.zip").exists())
        for name in ("../outside", "work/state.json", "/etc/passwd", "installer/../../x", "C:/x", "installer\\..\\x"):
            (self.place / "b.zip").write_bytes(packed({"VERSION": "0.7", name: "x"}))
            with self.assertRaises(ValueError, msg=name):
                online.unpack(self.place / "b.zip", self.place / "new")
        self.assertFalse((self.place / "new").exists())

    def old(self):
        repo = self.place / "repo"
        for name, text in {"VERSION": "0.6", "installer/setup.py": "old", "docs/INSTALL.md": "same", "work/state.json": "mine", "work/backup/boot_a.img": "precious"}.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text)
        self.asked = []
        self.change(setup, REPO=repo, WORK=repo / "work", VERSION="0.6", ask=self.asked.append)
        return repo

    def test_renew(self):
        repo = self.old()
        self.release("v0.7", {"SteamOS-q3-update-0.7.zip": packed({"VERSION": "0.7", "installer/setup.py": "new", "installer/more.py": "more", "docs/INSTALL.md": "same"})})
        self.assertTrue(setup.renew())
        self.assertEqual(self.asked, ["download"])
        self.assertEqual([(repo / name).read_text() for name in ("VERSION", "installer/setup.py", "installer/more.py", "work/state.json", "work/backup/boot_a.img")], ["0.7", "new", "more", "mine", "precious"])
        self.assertEqual((repo / "work/installer-0.6/installer/setup.py").read_text(), "old")
        self.assertFalse((repo / "work/installer-0.6/docs").exists())

    def test_nothing_new(self):
        self.old()
        self.release("v0.6")
        self.assertFalse(setup.renew())
        self.release("v0.7")   # without a file for updates
        with self.assertRaises(SystemExit):
            setup.renew()
        self.change(online, RELEASES="http://127.0.0.1:9/")
        self.assertFalse(setup.renew())   # no network: it goes on with what is here
        self.assertEqual(self.asked, [])

    def test_every_file_is_ours(self):
        for path in REPO.rglob("*"):
            name = path.relative_to(REPO).as_posix()
            if path.is_file() and not name.startswith((".git/", "work/")) and name != ".git" and "__pycache__" not in name:
                self.assertRegex(name, online.OURS)


if __name__ == "__main__":
    unittest.main()
