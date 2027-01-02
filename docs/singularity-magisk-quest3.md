# Installing Singularity Magisk on a Meta Quest 3

A step-by-step guide to installing **Singularity Magisk** (the Magisk fork for Meta Quest) on a bootloader-unlocked Quest 3.

> ⚠️ **Prerequisites — read first.** This guide assumes the headset is **already bootloader-unlocked and has ADB root** (via QuestUnlocker). If it isn't unlocked yet, that's a separate, bigger step that must be done first.

---

## What you need
- A PC with Android **platform-tools** (`adb` and `fastboot`) on your PATH
- A USB-C cable
- Headset in **Developer Mode**, USB debugging allowed
- The **Singularity Magisk** fork APK (from the `Lumince/singularity-Magisk` releases) — *"The Magic Mask for Meta Quest."* **Not** stock topjohnwu Magisk; stock root won't satisfy Singularity AIO.

Device notes: Quest 3 is Android 14 with `boot_a`/`boot_b` + `vendor_boot` partitions and **no `init_boot`**, so Magisk patches **`boot`**.

---

## Step 1 — Install the fork app
```
adb install singularity-magisk.apk
```
- Manager package: `com.singularity.magisk`
- (Optional) Singularity AIO: `com.lumi.singularity`

## Step 2 — Back up the current boot (critical bailout)
Use the **LIVE** boot from the active slot. On an unlocked + rooted Quest this is the **QuestUnlocker-patched** boot, which contains the "Android boot fix" the unlocked Quest 3 needs to boot. **Do NOT use a stock boot image.**

First find which slot is active:
```
adb reboot bootloader
fastboot getvar current-slot      # note a or b
fastboot reboot
```
Then dump that slot's boot partition with `dd` (ADB root required — on a QuestUnlocker setup `adb shell` is already uid=0; if the prompt is `$` not `#`, run `su` first), and pull it to the PC. Replace `boot_a` with `boot_b` if your active slot is b:
```
adb shell dd if=/dev/block/by-name/boot_a of=/data/local/tmp/boot_backup.img
adb pull /data/local/tmp/boot_backup.img
```
**Keep `boot_backup.img`** — it's both your patch source (Step 3) and your recovery image. Save a copy off the headset.

## Step 3 — Patch the boot image

### Option A — in-app (if the picker works)
Singularity Magisk app → **Install** → **Select and Patch a File** → pick the boot image → it outputs `magisk_patched-….img`.

### Option B — command line (Quest fallback)
In Horizon VR the file picker often won't open. Patch from the shell instead:
```
adb push boot_backup.img /data/local/tmp/
adb shell
# inside the shell:
APK=$(pm path com.singularity.magisk | grep base.apk | sed 's/package://')
cd /data/local/tmp
unzip -o $APK lib/arm64-v8a/lib*.so assets/*.sh assets/stub.apk -d .
mv lib/arm64-v8a/libmagiskboot.so   magiskboot
mv lib/arm64-v8a/libmagiskinit.so   magiskinit
mv lib/arm64-v8a/libmagisk.so       magisk
mv lib/arm64-v8a/libmagiskpolicy.so magiskpolicy
mv lib/arm64-v8a/libbusybox.so      busybox
mv lib/arm64-v8a/libinit-ld.so      init-ld
mv assets/* .                        # boot_patch.sh + helpers must be in the current dir
chmod 755 magiskboot magiskinit magisk magiskpolicy busybox init-ld
KEEPVERITY=true KEEPFORCEENCRYPT=true sh boot_patch.sh boot_backup.img
exit
adb pull /data/local/tmp/new-boot.img
```
This produces `new-boot.img` (~100 MB). The 2–3 `Failed to patch` DTB/fstab lines are **harmless**.

## Step 4 — Flash the patched boot to the active slot
```
adb reboot bootloader
fastboot flash boot new-boot.img      # or boot_a / boot_b to match Step 2
fastboot reboot
```

## Step 5 — Verify
Open the Singularity Magisk app — it should show **installed**. It may run an "additional setup" and auto-reboot once (normal). Root is live after that.

---

## Bailout if it bootloops
```
fastboot flash boot boot_backup.img
fastboot reboot
```

## Two mistakes that bite people
1. **Using a stock boot** instead of the live patched one → bootloop. Always start from the device's own current boot.
2. **Patching a boot from a different OS build** → bootloop. Always patch *their* current boot, never one from elsewhere.
