# Read this first

**This can break your headset. It is experimental, and so far it has run on exactly one Quest 3.** The installer itself has never been run from start to finish on a second headset. Whoever tries it next is the tester.

- It needs an **unlocked bootloader** and **root (Magisk)**. Unlocking erases the headset. This project does not explain how to do either.
- The SteamOS app writes to **`boot_a`**, the partition that starts Quest OS. SteamOS puts Quest OS's own startup back as the first thing it does. If the power goes in the seconds between, the headset may need the [rescue](docs/RESCUE.md) with a PC. **Without the backup on your PC there may be no way back. Copy `work/backup` to a second place.**
- **Never flash or change the bootloader partitions** (`xbl`, `abl`, `tz`, `hyp`, `modem` and so on), and never use "Switch Boot Slot" in the bootloader. Nothing here does.
- **Never run a firmware updater inside SteamOS.** Updating the headset's or the controllers' chips from there can break them for good.
- **After a Quest OS update the app refuses to switch**, and SteamOS has to be installed again. A factory reset of Quest OS erases SteamOS too.
- **Heat:** Quest OS's own heat protection does not run in SteamOS. The fan follows the battery, and the headset restarts at 45 °C at the battery. Do not cover it, and do not leave it running alone.
- **Eyes:** without your own lens table the picture is bent and can give you a headache. Stop when it feels wrong. See [docs/LENS.md](docs/LENS.md).
- It will very likely end your warranty.

There is no warranty of any kind. You do this at your own risk.

This project is not connected to Meta, Valve or Qualcomm. SteamOS, Steam and SteamVR belong to Valve, Quest and Quest OS to Meta.
