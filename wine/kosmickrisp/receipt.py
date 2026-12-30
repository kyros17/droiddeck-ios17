# SPDX-License-Identifier: GPL-3.0-only
"""Tie the cached driver to its build inputs. No Git checkout needed inside Docker."""
import hashlib
from pathlib import Path

driver = "libvulkan_kosmickrisp.dylib"
here = Path(__file__).resolve().parent
madeira = Path("/work/Madeira/build/mesa-ios")


def inputs():
    patches = sorted((madeira / "patches").glob("kosmickrisp-ios-000[1-3]*.patch"))
    if len(patches) != 3:
        raise SystemExit("Expected three Madeira patches. Run wine/make.sh sync first.")
    h = hashlib.sha256()
    for path in [*patches, *sorted(here.glob("*.patch")), here / "build.sh",
                 here / "sdk.py", madeira / "build-kosmickrisp.sh"]:
        h.update(path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def receipt(key, data):
    return key + " " + hashlib.sha256(data).hexdigest() + "\n"


def check(folder, data):
    stamp = folder / (driver + ".stamp")
    if not stamp.is_file() or stamp.read_text() != receipt(inputs(), data):
        raise SystemExit("Missing or stale KosmicKrisp build. Run bash wine/make.sh vulkan before pack.")


if __name__ == "__main__":
    print(inputs())
