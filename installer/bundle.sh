#!/bin/bash
# bundle.sh BUNDLE RESULT: takes the list of pieces of SteamOS's disk out of Valve's update file
set -e
command -v unsquashfs btrfstune > /dev/null || { export DEBIAN_FRONTEND=noninteractive; apt-get update -q; apt-get install -yq --no-install-recommends squashfs-tools btrfs-progs; }
at=$(mktemp -d); unsquashfs -q -n -d "$at/out" "$1" rootfs.img.caibx
cp "$at/out/rootfs.img.caibx" "$2/"; rm -f "$at/out/rootfs.img.caibx"; rmdir "$at/out" "$at"
