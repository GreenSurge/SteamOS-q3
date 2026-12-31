"""python -m unittest test_still: when the headset goes to sleep by itself and when it wakes. No headset needed."""
import importlib.machinery, importlib.util, math, pathlib, unittest

path = str(pathlib.Path(__file__).resolve().parent.parent / "steamos/files/opt/q3sound/q3still")
loader = importlib.machinery.SourceFileLoader("q3still", path)
still = importlib.util.module_from_spec(importlib.util.spec_from_loader("q3still", loader))
loader.exec_module(still)


def looking(degrees):
    return math.cos(math.radians(degrees) / 2), 0, math.sin(math.radians(degrees) / 2), 0


class Still(unittest.TestCase):
    def sleeps(self, rotation=lambda t: looking(0), count=lambda t: int(t * 90), buttons=lambda t: 0, received=lambda t: 0, long=900):
        off = still.Off()
        return next((n / 2 for n in range(2 * long) if off.step(n / 2, 300, rotation(n / 2), count(n / 2), buttons(n / 2), received(n / 2))), None)

    def test_sleep(self):
        self.assertAlmostEqual(self.sleeps(), 300, delta=1)
        self.assertAlmostEqual(self.sleeps(rotation=lambda t: looking(.05 * math.sin(t))), 300, delta=1)   # on a desk
        self.assertAlmostEqual(self.sleeps(buttons=lambda t: t == 200), 500, delta=1)
        self.assertAlmostEqual(self.sleeps(received=lambda t: 5e6 * min(t, 400)), 710, delta=11)   # after the download

    def test_no_sleep(self):
        self.assertIsNone(self.sleeps(rotation=lambda t: looking(1.5 * math.sin(t / 20))))   # a head watching a film
        self.assertIsNone(self.sleeps(count=lambda t: 7))   # tracking stopped: nothing can be said
        self.assertIsNone(self.sleeps(received=lambda t: 5e6 * t))

    def wakes(self, rotation, long=60):
        wake = still.Wake()
        return next((n / 2 for n in range(2 * long) if wake.step(looking(rotation(n / 2)))), None)

    def test_wake(self):
        self.assertAlmostEqual(self.wakes(lambda t: 0 if t < 20 else 30 * (t - 20)), 20.5, delta=1)
        self.assertIsNone(self.wakes(lambda t: 0 if t < 20 else 2))   # the desk was bumped
        self.assertIsNone(self.wakes(lambda t: t / 2))   # slow drift
        self.assertIsNone(self.wakes(lambda t: 20 * math.sin(t)))   # put to sleep with the power button while worn


if __name__ == "__main__":
    unittest.main()
