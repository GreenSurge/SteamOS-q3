"""python -m unittest test_terminal: the terminal over the cable, without a headset."""
import io, os, sys, time, unittest
import terminal


class Port:
    def __init__(self, breaks=False):
        self.got, self.out, self.breaks = b"", [b"hello "], breaks

    def read(self):
        time.sleep(0.01)
        if self.breaks and not self.out:
            raise OSError("the headset is gone")
        return self.out.pop(0) if self.out else b""

    def write(self, data):
        self.got += data
        self.out.append(data)


class Keys:
    def __init__(self, *typed):
        self.typed = list(typed)

    def read(self):
        time.sleep(0.03)
        return self.typed.pop(0) if self.typed else b""


class Terminal(unittest.TestCase):
    def test_talk(self):
        port, out = Port(), io.BytesIO()
        self.assertEqual(terminal.talk(port, Keys(b"wifi\r", b"", terminal.LEAVE), out), "closed")
        self.assertEqual(port.got, b"\rwifi\r")
        self.assertTrue(out.getvalue().startswith(b"hello "))

    def test_gone(self):
        self.assertEqual(terminal.talk(Port(True), Keys(), io.BytesIO()), "the headset is gone")

    def test_ports(self):
        found = [("VID_1D6B&PID_0104&MI_00", "COM5"), ("VID_0403&PID_6001", "COM3")]
        self.assertEqual(terminal.windows_ports(found), ["COM5"])

    def test_none(self):
        self.addCleanup(setattr, terminal, "ports", terminal.ports)
        terminal.ports = lambda: []
        with self.assertRaises(ValueError):
            terminal.open_terminal()

    @unittest.skipIf(sys.platform == "win32", "Linux's side")
    def test_linux_port(self):
        import pty, tty
        ours, theirs = pty.openpty()
        tty.setraw(ours)
        port, out = terminal.Port(os.ttyname(theirs)), io.BytesIO()
        os.write(ours, b"[root@quest3 /]# ")

        class Slow(Keys):
            def read(self):
                time.sleep(0.15)
                return super().read()
        self.assertEqual(terminal.talk(port, Slow(b"wi", b"fi\r", b"", terminal.LEAVE), out), "closed")
        self.assertEqual(os.read(ours, 100), b"\rwifi\r")
        self.assertEqual(out.getvalue(), b"[root@quest3 /]# ")
        port.close()


if __name__ == "__main__":
    unittest.main()
