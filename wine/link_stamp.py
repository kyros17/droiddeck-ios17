# SPDX-License-Identifier: GPL-3.0-only
"""Keep the loader and the state derived from its link map together."""
import hashlib
from pathlib import Path

here = Path(__file__).resolve().parent
outputs = ("libwindows.dylib", "windows.state")
stamp = here / "out/windows.link"


def inputs():
    h = hashlib.sha256()
    for file in [here / "link.sh", here / "state.py", *sorted(here.glob("*.m")), *sorted(here.glob("*.h"))]:
        h.update(file.name.encode() + b"\0" + hashlib.sha256(file.read_bytes()).digest())
    return h.hexdigest()


def read():
    data = {}
    for name in outputs:
        path = stamp.parent / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise SystemExit(f"Missing or empty {name}. Run bash wine/make.sh link before pack.")
        data[name] = path.read_bytes()
    return data


def receipt(key, data):
    return " ".join([key, *(hashlib.sha256(data[name]).hexdigest() for name in outputs)]) + "\n"


def checked():
    data = read()
    if not stamp.is_file() or stamp.read_bytes() != receipt(inputs(), data).encode():
        raise SystemExit("Missing or stale Windows link. Run bash wine/make.sh link before pack.")
    return data


if __name__ == "__main__":
    import sys
    key = inputs()
    if len(sys.argv) == 1:
        print(key)
    elif sys.argv[1:] == [key]:
        stamp.write_bytes(receipt(key, read()).encode())
    else:
        raise SystemExit("Windows sources changed during link. Run bash wine/make.sh link again.")
