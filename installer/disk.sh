#!/bin/bash
# disk.sh ROOTFS PAYLOAD TRACKING RESULT (root, in WSL or Linux): SteamOS's disk from Valve's untouched image and our files, as a stream for the headset.
# The headset makes the file system as big as its space at the first start.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); rootfs=$1 payload=$2 tracking=$3 result=$4
valve=f03ef918f226eb76ad99222542c5321daeceb7dc01e397ed92b0aa97801d3503   # SteamOS 0.5.12, from Valve's own list
work=$(mktemp -d /var/tmp/steamos-q3.XXXXXX); at=$work/at; mkdir $at
trap 'mountpoint -q $at && umount $at; rm -f $work/disk.img; rmdir $at $work 2>/dev/null || true' EXIT
free=$(df --output=avail -B1 $work | tail -n 1); [ "$free" -gt $((18 << 30)) ] || { echo "Linux needs 18 GB of free space"; exit 1; }
echo "copying Valve's image"
cp --sparse=never "$rootfs" $work/disk.img
# Only Valve's untouched image: a disk that was in use holds somebody's Steam sign-in and Wi-Fi password.
[ "$(sha256sum < $work/disk.img | cut -c1-64)" = $valve ] || { echo "$rootfs is not Valve's untouched image, delete it and run prepare again"; exit 1; }
echo "making it fit for the headset's kernel"
btrfstune --convert-from-block-group-tree $work/disk.img > $work/tune.txt 2>&1 || grep -qi "doesn't have block-group-tree\|not.*block-group-tree" $work/tune.txt || { cat $work/tune.txt; exit 1; }
rm -f $work/tune.txt
truncate -s 16G $work/disk.img
mount -t btrfs -o loop,nodiscard $work/disk.img $at
btrfs property set -ts $at ro false; btrfs filesystem resize max $at > /dev/null
echo "adding our files"
mkdir -p $at/opt/q3s $at/opt/q3sound $at/var/lib/q3s $at/var/lib/quest3
tar -xf "$payload" -C $at --no-same-owner --keep-directory-symlink
tar -xzf "$tracking" -C $at/opt/q3s --no-same-owner
chattr +i $at/var/lib/quest3/questos-boot.img
sync; umount $at
btrfs check --readonly $work/disk.img > $work/check.txt 2>&1 || { cat $work/check.txt; rm -f $work/check.txt; exit 1; }
rm -f $work/check.txt
echo "packing it"
python3 "$here/make_stream.py" $work/disk.img "$result"
