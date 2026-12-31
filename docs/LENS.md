# Measuring the lenses

Each headset's lenses sit a little differently. Without a table of your own, straight lines look bent, as if they came towards you, and looking around can give you a headache.

There is no program for this yet that does it by itself. This is how the table was made, with the files in [`lens/`](lens):

1. In Quest OS an ordinary screenshot (`adb exec-out screencap -p`) is the finished picture, with Meta's lens correction in it.
2. `index.html` is a small VR page for Quest OS's browser. It shows stripes whose directions are known: light and dark swapped, for left-right and for up-down, and two ramps that number them. `cdp.js` drives it from the PC.
3. `edges.py` finds the edges of the stripes in 7 screenshots (`qcap/0.png` to `6.png`).
4. `poly.cpp` numbers the edges, fits a smooth curve through them and writes the table (`lens-new.map`). On the first headset it was right to 0.04 degrees.
5. Copy it to `/var/lib/q3s/lens.map` in SteamOS and restart SteamVR.

Do this with the lens wheel where you keep it, and again when you change it. Changing the settings by feel did not work here: use the measurement.

**Screenshots of Quest OS can show your room. Delete them afterwards.**

Making this one command in the installer would be the most useful thing to add.
