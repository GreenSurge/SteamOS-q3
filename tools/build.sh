#!/bin/bash
# build.sh RESULT: the two small programs of the headset side, static for arm64
set -e
cd "$(dirname "$0")"; mkdir -p "$1"
for name in q3disk q3setup; do aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -o "$1/$name" $name.c; aarch64-linux-gnu-strip "$1/$name"; done
