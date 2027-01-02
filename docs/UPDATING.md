# Updating

Games, saves, the Steam sign-in, Wi-Fi, measured lenses and settings you changed all stay. You do **not** need `remove` or a new installation.

**Which version do you have?** Look into the file `VERSION` in your SteamOS-q3 folder on the PC. No such file means 0.5 or older.

| You have | Do this |
| --- | --- |
| 0.6 or newer | [Update](#from-06-or-newer) |
| 0.3, 0.4 or 0.5 | [Get the new installer once](#from-03-04-or-05), then update |
| 0.1 or 0.2 | These could not finish an installation. Get the newest version, run `python installer/setup.py remove`, then [install](INSTALL.md) |
| Nothing yet | [Install](INSTALL.md) |

**On Windows with the setup wizard:** download the newest `SteamOS-q3-Setup.exe` from the [releases](https://github.com/GreenSurge/SteamOS-q3/releases), put it where your old one is, and click **Update**. Then **Test boot** (choose that Wi-Fi is set up already), and **Enable app**. The rest of this page is the same with the command line.

## Before you start

- The headset is in **Quest OS**, switched on and plugged into the PC. Coming from SteamOS, restart it and wait a minute.
- Its battery has at least 15 %, and it stays plugged in. If it is too warm, the installer turns the fan on and tells you to try again in a few minutes.
- Open a command line in your SteamOS-q3 folder, the one that contains `installer`.

## From 0.6 or newer

Run these one after the other. Each one tells you what to type to go on.

1. `python installer/setup.py update`

   It shows what is new. Type `download`, then `update`. If you already have the newest version, it says so and stops.

2. `python installer/setup.py try`

   Type `start`. The headset restarts into SteamOS, which takes a minute or two. Look if everything works, then restart the headset. When Quest OS is back, type `both worked` on the PC.

3. `python installer/setup.py enable`

   Type `switch the startup`. The button in the SteamOS app works again.

Until step 3 is done, the app's button stays switched off. That is on purpose: the new version has to start once first.

## From 0.3, 0.4 or 0.5

These versions have no `update` yet, so the new installer has to come onto the PC by hand. Only this once.

**If you downloaded a ZIP:**

1. On the [project's page](https://github.com/GreenSurge/SteamOS-q3), press **Code**, then **Download ZIP**, and unpack it to a new place. You get a folder `SteamOS-q3-main`.
2. Copy the folder `work` from your old SteamOS-q3 folder into `SteamOS-q3-main`, so that `work` lies next to `installer`.
3. Open a command line in `SteamOS-q3-main` and follow [the three steps above](#from-06-or-newer). From now on, use only this folder.

Keep the old folder until everything works. `work/backup` in it is the way back to Quest OS if something goes wrong.

**If you used `git clone`:** run `git pull` in your folder, then follow [the three steps above](#from-06-or-newer). Your `work` folder stays where it is.

**You no longer have the old `work` folder?** It works without it: `update` copies what it needs from the headset and downloads the rest, about 70 MB.

The notes of 0.4 and 0.5 say that you have to remove SteamOS and install it again. That is no longer so.

## Something went wrong

- **The update was interrupted:** run `update` again, it goes on.
- **It stops with `STOPPED:`** and a reason: do not work round it. [RESCUE.md](RESCUE.md) explains the common ones.
- **"this version brings another SteamOS or other drivers":** only then a new installation is needed, and that deletes games and saves. No version so far needs this.
- **"Quest OS's startup has changed":** Quest OS was updated, or Magisk changed. An update of SteamOS-q3 cannot fix that, see [INSTALL.md](INSTALL.md#after-a-quest-os-update-or-a-change-in-magisk).

## Back to the version before

Only the version right before the last update is kept.

1. Start SteamOS with the cable in. On the PC, run `python installer/setup.py terminal`, and type `q3undo` in it.
2. Restart the headset into Quest OS.
3. Run `python installer/setup.py undo`, then `try` and `enable`.

If SteamOS does not start any more, leave out step 1.

## What has been tested

Updates from 0.6.1 and 0.6.2 ran on a real headset. The way from 0.3, 0.4 and 0.5, and `undo`, have only been tested on a PC with a pretend headset so far. Did it work for you, or not? Please [tell us](https://github.com/GreenSurge/SteamOS-q3/issues).
