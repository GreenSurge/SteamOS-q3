# The headset does not start any more

Try these in order. **Do not flash anything, and do not use "Switch Boot Slot" in the bootloader.**

1. **Hold power for 10 seconds**, let go, and press it again. Wait two minutes. If SteamOS was on, this alone brings Quest OS back.
2. **Get Quest OS back from the PC:**
   1. Run `python installer/setup.py rescue`.
   2. Hold **power and volume down** until a text menu appears, then plug the headset into the PC.
   3. The PC starts Quest OS from your backup, only from memory. When it is up, the same command puts Quest OS's startup back.
   4. Wait for "OK Quest OS's startup is back", only then restart.
3. **Quest OS came up but there is no root:** leave the headset on, open Magisk, allow "Shell", and run `python installer/setup.py rescue` again from step 2.

You need `work/backup/boot_a.img` from your installation. Someone else's will not do.

## Messages in the app

| Message | What to do |
| --- | --- |
| The app has no root | Allow SteamOS in Magisk |
| Quest OS is not marked as started well yet | Wait a minute, press "Check again" |
| Quest OS's startup has changed | There was an update, or Magisk changed. Install again |
| SteamOS's space has moved, or is damaged | Run `remove`, then install again |
| The headset is too warm | SteamOS only starts below 42 °C at the battery. The fan goes to full by itself (since 0.6.4). For SteamOS itself you can choose "Fan always on full" in the SteamOS app (since 0.6.7). Take the headset off, unplug the charger, leave it on, and try again in a few minutes |
| The battery is too low | Charge it |
| DO NOT RESTART | Keep the headset on, plug it in, and run `sh /data/steamos/switch.sh back` as root over adb |

## Messages while SteamOS starts

| Message | What it means |
| --- | --- |
| SteamOS's space is gone or changed | Nothing was written. Quest OS starts by itself. Install again |
| Checking the disk | SteamOS's disk did not open and is being checked. Leave the headset on, this can take some minutes |
| SteamOS did not start, and a line such as "checksum verify failed" | SteamOS's disk does not open. What can be repaired safely was tried already, nothing else was changed. Send us a photo of the message: the second line is the reason. Hold power for 10 seconds to get back to Quest OS |
| Quest OS's startup could not be put back | SteamOS starts anyway. **Do not restart.** Plug in the PC first, then follow step 2 |

## Other problems

| | |
| --- | --- |
| The ring stays for minutes | It gives up after 150 seconds and shows the desktop. The reason is in `/var/log/q3s/loading.txt` |
| The left screen is black after sleep | Fixed in 0.5. Before that: restart, and leave automatic sleep off |
| A game such as Beat Saber is upside down | Fixed in 0.5: SteamVR did not know a room |
| The picture sticks to your head, the controllers do nothing | Head tracking is not running. Update to 0.6.8 or newer first: before, it did not start on Quest 3 headsets with the AS5510 lens distance sensor. `cat /run/quest3-tracking` in the terminal should say `ready` |
| The controllers move, but the buttons of one or both do nothing | Fixed in 0.6: some Touch Plus controllers call themselves by another type |
| The window on the PC stays black ("waiting for the desktop") | The PC blocks the cable's network. `python installer/setup.py terminal`, then `wifi`: [INSTALL.md](INSTALL.md#the-first-start) |
| The PC shows a new Ethernet adapter without an address | That is the cable to the headset. It only carries SteamOS's desktop to the PC (`setup.py try`), there is no internet on it. Since 0.6.1 the PC gets an address there |
| A USB network adapter in the headset does nothing | Not supported: the USB port only works towards a PC. Use Wi-Fi |
| It restarts by itself while playing | The battery got too hot: 45 °C before 0.6.8. Since 0.6.8 it slows down from 42 °C and restarts at 50 °C, since 0.6.9 at 55 °C. Let it cool down, use 72 Hz |
