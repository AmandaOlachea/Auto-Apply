"""Fetch official Windows Android SDK packages for local builds and optional emulator tests."""

import argparse
import hashlib
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / ".runtime/android-sdk"
BASE = "https://dl.google.com/android/repository/"
PACKAGES = {"platforms;android-36": "android.jar", "build-tools;36.0.0": "aapt2.exe"}


def install(item):
    name, url, size, checksum, marker = item
    dest = ROOT.joinpath(*name.split(";"))
    if (dest / marker).is_file():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        archive = Path(tmp) / "archive.zip"
        with urlopen(BASE + url, timeout=120) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)
        with archive.open("rb") as src:
            digest = hashlib.file_digest(
                src, "sha1" if len(checksum) == 40 else "sha256"
            )
        if digest.hexdigest() != checksum or archive.stat().st_size != size:
            raise RuntimeError("SDK download failed integrity check: " + name)
        extracted = Path(tmp) / "extracted"
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(extracted)
        package = next(extracted.rglob(marker)).parent
        package.rename(dest)
        print("Installed " + name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--emulator",
        action="store_true",
        help="also install the Android 15 test emulator and image",
    )
    options = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    catalogs = [("", "repository2-3.xml", dict(PACKAGES))]
    if options.emulator:
        catalogs[0][2].update({"emulator": "emulator.exe", "platform-tools": "adb.exe"})
        catalogs.append(
            (
                "sys-img/android/",
                "sys-img2-3.xml",
                {"system-images;android-35;default;x86_64": "system.img"},
            )
        )
    packages = []
    for subpath, filename, wanted in catalogs:
        with urlopen(BASE + subpath + filename, timeout=60) as response:
            manifest = ET.parse(response)
        for name, marker in wanted.items():
            entry = manifest.find(f".//remotePackage[@path='{name}']")
            package = next(
                a
                for a in entry.findall("archives/archive")
                if a.findtext("host-os") in (None, "windows")
            )
            spec = package.find("complete")
            packages.append(
                (
                    name,
                    subpath + spec.findtext("url"),
                    int(spec.findtext("size")),
                    spec.findtext("checksum"),
                    marker,
                )
            )
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(install, packages))
