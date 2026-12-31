#!/bin/bash
# build-ufs.sh SRC OUT RESULT: the storage drivers for the kernel that was built from SRC (Meta's source with the base's patches) into OUT.
# They are kept apart from the other modules, only the dual boot image loads them.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); src=$1 out=$2 result=$3
make="make -C $src ARCH=arm64 LLVM=1 LLVM_IAS=1 CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_COMPAT=arm-linux-gnueabi- REAL_CC=clang O=$out"
python3 "$here/limit_ufs.py" "$src/drivers/scsi/ufs/ufs-qcom.c"
$make -j"$(nproc)" modules > "$out/../ufs-build.log" 2>&1 || { grep -E 'error:|\*\*\*' "$out/../ufs-build.log" | head -20; exit 1; }
mkdir -p "$result/ufs"
for name in crypto-qti-hwkm crypto-qti-common ufshcd-crypto-qti phy-qcom-ufs phy-qcom-ufs-qmp-v4-anarok ufs_qcom; do
  file=$(find "$out" -name "$name.ko" | head -n 1); [ -n "$file" ] || { echo "$name.ko is missing"; exit 1; }
  llvm-strip --strip-debug -o "$result/ufs/$name.ko" "$file"
done
[ "$(grep -c 'Q3STEAMOS-TABLE' "$result/ufs/ufs_qcom.ko")" -ge 1 ] || { echo "the table is not in the driver"; exit 1; }
tar -C "$result" --sort=name --owner=0 --group=0 --mtime=@0 -cf "$result/ufs.tar" ufs
echo "$result/ufs.tar"
