# Setup wizard for Windows

A window around `installer/setup.py`: it checks the headset and the PC, downloads the files, installs, does the test boot, switches the app on and uninstalls.

**Get it:** `SteamOS-q3-Setup.exe` under [Releases](https://github.com/GreenSurge/SteamOS-q3/releases). Put it into an empty folder on a drive with about 40 GB free and start it. Windows may warn about it, because it is not signed.

**It needs:**

- a Quest 3 that is already unlocked and rooted: the wizard does neither
- Python 3.10 or newer, git, and adb with fastboot
- WSL with Ubuntu (`wsl --install -d Ubuntu`), with 20 GB free. Missing tools inside Ubuntu are installed by the wizard

**Test boot** also has **Fan always on full in SteamOS**: louder, but cooler. The choice also counts for the SteamOS app, where you can change it at any time.

**Test boot** asks for your Wi-Fi and hands it to SteamOS, so SteamOS also gets online when the PC shows only black windows. The password goes into a temporary start image on your PC, which is deleted after the test boot, and into SteamOS's saved networks.

**Tested:** the checks with made-up PCs and headsets, and handing over the Wi-Fi on one Quest 3. New and not tested much: read what it says before you click.

Build it: `pip install pyinstaller`, then `pyinstaller --noconfirm SteamOS-q3-Setup.spec` in this folder. Test it: `python test_wizard.py`.
