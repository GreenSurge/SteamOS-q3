"""Newer versions from this project's releases on GitHub. Only over https, only files whose checksum GitHub names, and never into work/."""
import hashlib
import json
import pathlib
import re
import shutil
import time
import urllib.error
import urllib.request
import zipfile

RELEASES = "https://api.github.com/repos/GreenSurge/SteamOS-q3/releases?per_page=30"
FILES = "https://github.com/GreenSurge/SteamOS-q3/releases/download/"
AGENT = {"User-Agent": "SteamOS-q3-installer"}
LIMIT = 300 << 20
# what an update may replace: the project's own files
OURS = re.compile(r"(?:\.github|app|assets|docs|installer|kernel|patches|questos|steamos|tools)/[\w.@/-]+|[A-Z]+(?:\.md)?|\.git(?:ignore|attributes)")


def number(text):
    return tuple(int(word) for word in text.lstrip("v").split("."))


def newest():
    """The newest release: {"version", "notes", "files": {name: (address, sha256, bytes)}}. All of ours are marked as tests, GitHub's own "latest" leaves those out."""
    with urllib.request.urlopen(urllib.request.Request(RELEASES, headers=AGENT), timeout=20) as answer:
        found = json.load(answer)
    found = [item for item in found if not item["draft"] and re.fullmatch(r"v\d+(\.\d+)+", item["tag_name"])]
    if not found:
        raise ValueError("GitHub names no release")
    best = max(found, key=lambda item: number(item["tag_name"]))
    files = {item["name"]: (item["browser_download_url"], (item.get("digest") or "").removeprefix("sha256:"), item["size"]) for item in best["assets"]}
    return {"version": best["tag_name"][1:], "notes": best["body"] or "", "files": files}


def download(entry, target, tries=5):
    """One file of a release. Goes on where it stopped, and only counts with the right checksum."""
    address, want, size = entry
    if not address.startswith(FILES) or not re.fullmatch("[0-9a-f]{64}", want) or not 0 < size <= LIMIT:
        raise ValueError(f"GitHub's entry for {target.name} is not as expected")
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == want:
        return target
    part, problem = target.with_name(target.name + ".part"), "it was cut off"
    for count in range(tries):
        have = part.stat().st_size if part.is_file() else 0
        try:
            if have < size:
                with urllib.request.urlopen(urllib.request.Request(address, headers=AGENT | ({"Range": f"bytes={have}-"} if have else {})), timeout=30) as answer, open(part, "ab" if answer.status == 206 else "wb") as file:
                    while piece := answer.read(1 << 18):
                        file.write(piece)
                        if file.tell() > size:
                            break
            if part.stat().st_size >= size:
                if hashlib.sha256(part.read_bytes()).hexdigest() == want:
                    part.replace(target)
                    return target
                part.unlink()
                problem = "its checksum is wrong"
        except (OSError, urllib.error.URLError) as error:
            problem = str(error)
        time.sleep(min(count, 3))
    raise ValueError(f"{target.name} could not be downloaded: {problem}")


def unpack(archive, folder):
    """Into an empty folder. Anything that is not one of the project's own files stops it."""
    shutil.rmtree(folder, ignore_errors=True)
    with zipfile.ZipFile(archive) as packed:
        names = [item for item in packed.infolist() if not item.is_dir()]
        for item in names:
            if not OURS.fullmatch(item.filename) or ".." in item.filename or item.external_attr >> 28 == 0o12:
                raise ValueError(f"{item.filename} does not belong into an update")
        if sum(item.file_size for item in names) > LIMIT or "VERSION" not in [item.filename for item in names]:
            raise ValueError("this is not an update")
        for item in names:
            path = folder / item.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(packed.read(item))
    return folder


def replace(new, repo, kept):
    """The project's files become the new version's. The ones before are kept."""
    count = 0
    for path in sorted(path for path in new.rglob("*") if path.is_file()):
        name = path.relative_to(new)
        old = repo / name
        if old.is_file() and old.read_bytes() == path.read_bytes():
            continue
        if old.is_file():
            (kept / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(old, kept / name)
        old.parent.mkdir(parents=True, exist_ok=True)
        fresh = old.with_name(old.name + ".new")
        shutil.copyfile(path, fresh)
        fresh.replace(old)
        count += 1
    return count
