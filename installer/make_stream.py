"""make_stream.py DISK RESULT: writes RESULT (the stream), RESULT.ranges and RESULT.sha256"""
import os, sys
import storage

disk, result = sys.argv[1:]
with open(disk, "rb") as file, open(result + ".part", "wb", 1 << 22) as out:
    ranges, checksum = storage.stream(file, os.path.getsize(disk), out)
open(result + ".ranges", "w", newline="\n").write("".join(f"{at} {length}\n" for at, length in ranges))
open(result + ".sha256", "w", newline="\n").write(f"{checksum} {os.path.getsize(disk)}\n")
os.replace(result + ".part", result)
print(f"{sum(length for _, length in ranges) >> 20} MB of SteamOS, {os.path.getsize(result) >> 20} MB to send")
