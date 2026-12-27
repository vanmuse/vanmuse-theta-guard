"""Sandbox entrypoint for predicted-options-all-week-01.

The make.fun sandbox runs this file offline, twice, and expects a
byte-identical /output/PREDICTED.json both times. All it does is copy the
bind receipt committed next to it; the live bot (bot.py) runs outside the
sandbox on the entrant's own machine.
"""

import os
import shutil
import sys


def find_bind_file(here: str) -> str:
    """The bind receipt sits next to this file in the repo, and at
    /bot/PREDICTED.json inside the make.fun sandbox image."""
    for candidate in (os.path.join(here, "PREDICTED.json"), "/bot/PREDICTED.json"):
        if os.path.exists(candidate):
            return candidate
    raise FileNotFoundError("PREDICTED.json not found next to main.py or at /bot")


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    src = find_bind_file(here)
    out_dir = "/output" if os.path.isdir("/output") else os.path.join(here, "output")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, "PREDICTED.json")
    with open(src, "rb") as f:
        data = f.read()
    with open(dst, "wb") as f:
        f.write(data)
    print(f"copied {len(data)} bytes to {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
