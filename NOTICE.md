# Whose work is in here

| Part | From | License |
| --- | --- | --- |
| The port this installs, and what `patches/base.patch` changes in it | [jrvr-cs/quest3-steamos](https://github.com/jrvr-cs/quest3-steamos), based on [URFAVF3MBOY/quest2-steamos](https://github.com/URFAVF3MBOY/quest2-steamos) | MIT |
| `steamos/files/opt/q3look/loading.py` | Changed from the base's `bootanim.py` | MIT |
| `kernel/limit_ufs.py` (changes to Meta's kernel) | [facebookincubator/oculus-linux-kernel](https://github.com/facebookincubator/oculus-linux-kernel) | GPL-2.0 |
| The night sky, the loading ring and the app | Made for this project | MIT |

The parts in the releases (not in the repository):

| File | Source |
| --- | --- |
| `Image`, `modules.tar.gz`, `ufs.tar` | Meta's Linux kernel, commit `68d9bc7a4b905ebe1da6ff706206949c2ab827f3`, with the base's `patches/q3s-*.patch` and configuration, and `kernel/limit_ufs.py`. GPL-2.0. How to build them: [docs/BUILDING.md](docs/BUILDING.md) |
| `q2gl.tar.gz` | [Mesa](https://mesa3d.org), commit `4e1e46921e19f071437d67caaeaa0aa91da8a536`, built by the base's workflow. MIT |
| `q3disk`, `q3setup`, `q3stone`, `picture`, `SteamOS.apk` | `tools/`, `assets/src/` and `app/` in this repository |

Not included, and never to be added: files of Meta, Qualcomm or Valve. SteamOS comes from Valve's servers, the rest from the user's own headset.
