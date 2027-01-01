#!/bin/bash
# release.sh PARTS OUT: the two files of a release. The small one is for "setup.py update", the big one has the parts for a new installation.
set -euo pipefail
cd "$(dirname "$0")/.."; parts=$(cd "$1" && pwd) out=$(cd "$2" && pwd); version=$(cat VERSION)
[ -z "$(git status --porcelain)" ] || { echo "commit first"; exit 1; }
(cd "$parts" && sha256sum -c - < "$OLDPWD/installer/parts.sha256")
git -c core.autocrlf=false archive --format=zip -o "$out/SteamOS-q3-update-$version.zip" HEAD
rm -f "$out/SteamOS-q3-parts-$version.zip"; python3 - "$parts" "$out/SteamOS-q3-parts-$version.zip" installer/parts.sha256 <<'END'
import pathlib, sys, zipfile
with zipfile.ZipFile(sys.argv[2], "w", zipfile.ZIP_DEFLATED) as packed:
    for line in open(sys.argv[3]):
        packed.write(pathlib.Path(sys.argv[1]) / line.split()[1], line.split()[1])
END
ls -l "$out"/SteamOS-q3-*-"$version".zip
