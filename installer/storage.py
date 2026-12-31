"""The parts of the installer that decide where something may be written. No headset needed, tests in test_storage.py."""
import hashlib
import os
import struct

BLOCK = 4096
MAX = 4096
MARK = b"Q3STEAMOS-TABLE\0"
HEAD, PIECE = struct.Struct("<16sIIQQ"), struct.Struct("<QII")
BOOT_SIZE = 96 << 20
OURS = b"q3s_rootdev=dm-0"          # only our start image has this in its command line
ZEROS = 1 << 31
PART = 1 << 20
END = struct.Struct("<QI")


def pieces(text, size):
    """The map of q3setup as [(start, length)] in 512-byte sectors, checked against the partition's and the file's size."""
    found = [tuple(int(word) for word in line.split()) for line in text.splitlines()]
    if not 0 < len(found) <= MAX or any(len(piece) != 2 for piece in found):
        raise ValueError(f"the reserved file has {len(found)} pieces, 1 to {MAX} are possible")
    end = 0
    for start, length in sorted(found):
        if start % 8 or length % 8 or length < 16 or start < end or start + length > size:
            raise ValueError(f"the piece at {start} is not possible")
        end = start + length
    return found


def room(found):
    """Bytes of SteamOS's disk: everything but the markers."""
    return sum(length * 512 - BLOCK for _, length in found)


def driver(module, found, userdata, boot):
    """The driver with its table filled in. userdata and boot: (first sector, sectors) of the partitions on their disks."""
    if module.count(MARK) != 1:
        raise ValueError("this ufs_qcom.ko has no table, or more than one")
    at = module.index(MARK)
    mark, version, count, first, last = HEAD.unpack_from(module, at)
    table = module[at + HEAD.size:at + HEAD.size + MAX * PIECE.size]
    if version != 1 or count or first or last or len(table) != MAX * PIECE.size or any(table):
        raise ValueError("the driver's table is not empty")
    if any(number % 8 for number in (*userdata, *boot)) or boot[1] * 512 != BOOT_SIZE or not boot[0]:
        raise ValueError("the partitions are not where they should be")
    pieces("\n".join(f"{start} {length}" for start, length in found), userdata[1])
    rows = [PIECE.pack((userdata[0] + start) // 8, length // 8, 0) for start, length in sorted(found)]
    filled = HEAD.pack(MARK, 1, len(rows), boot[0] // 8, (boot[0] + boot[1]) // 8 - 1) + b"".join(rows)
    return module[:at] + filled + module[at + len(filled):]


def start_image(image, stock):
    """Our image for the whole boot_a, with the signature block of Quest OS's own behind it, the way Magisk leaves it."""
    if len(stock) != BOOT_SIZE or stock[:8] != b"ANDROID!" or stock[-64:-60] != b"AVBf":
        raise ValueError("the copy of boot_a does not look like Quest OS's")
    if OURS in stock[:BLOCK]:
        raise ValueError("boot_a holds SteamOS's start, not Quest OS's")
    if image[:8] != b"ANDROID!" or OURS not in image[:BLOCK]:
        raise ValueError("this is not our start image")
    at, size = struct.unpack(">QQ", stock[-44:-28])
    end = len(image) + -len(image) % BLOCK
    if stock[at:at + 4] != b"AVB0" or end + size > BOOT_SIZE - BLOCK:
        raise ValueError(f"the start image has {len(image)} bytes, that does not fit into boot_a")
    full = bytearray(image.ljust(end, b"\0") + stock[at:at + size])
    full += bytes(BOOT_SIZE - len(full))
    full[-64:] = stock[-64:-52] + struct.pack(">QQQ", end, end, size) + stock[-28:]
    return bytes(full)


def data(file, size):
    """(offset, bytes) for everything that was ever written to the disk image, holes are left out."""
    at = 0
    while at < size:
        try:
            at = os.lseek(file.fileno(), at, os.SEEK_DATA) // BLOCK * BLOCK
        except OSError:
            return
        end = min(size, -(-os.lseek(file.fileno(), at, os.SEEK_HOLE) // BLOCK) * BLOCK)
        while at < end:
            part = os.pread(file.fileno(), min(PART, end - at), at)
            yield at, part
            at += len(part)


def stream(file, size, out):
    """Writes the stream for "q3setup write". Returns its ranges and the checksum "q3setup read" has to give for them."""
    if size % BLOCK:
        raise ValueError("the disk's size is not whole blocks")
    ranges, found, total = [], hashlib.sha256(), 0
    for at, part in data(file, size):
        empty = not any(part)
        out.write(END.pack(at, len(part) | (ZEROS if empty else 0)) + (b"" if empty else part))
        found.update(part)
        total += len(part)
        if ranges and sum(ranges[-1]) == at:
            ranges[-1][1] += len(part)
        else:
            ranges.append([at, len(part)])
    out.write(END.pack(total, 0))
    return ranges, found.hexdigest()


def portions(file, limit=64 << 20):
    """The stream in portions of about limit bytes, each a whole stream of its own: (bytes, what "q3setup write" has to count)."""
    held, count, total = [], 0, 0

    def out():
        return b"".join(held) + END.pack(count, 0), count
    while True:
        head = file.read(END.size)
        if len(head) != END.size:
            raise ValueError("the stream ended too early")
        at, length = END.unpack(head)
        if not length:
            if at != total:
                raise ValueError("bytes are missing in the stream")
            if held:
                yield out()
            return
        size = length & ~ZEROS
        body = b"" if length & ZEROS else file.read(size)
        if not length & ZEROS and len(body) != size:
            raise ValueError("the stream ended too early")
        if held and sum(map(len, held)) + len(body) > limit:
            yield out()
            held, count = [], 0
        held += [head, body]
        count += size
        total += size
