"""Sandbox entrypoint for predicted-options-all-week-01 (Python 3.13).

The grading sandbox has no network and no secrets, so this program does
the one job it is allowed to do: ferry PREDICTED.json, the signed bind
receipt for the Archipelago Options Calm agent, from the repository
root to /output. The live strategy itself is bot.py, run on the
entrant's own machine against predicted.gg.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def receipt_paths() -> tuple[Path, Path]:
    repo = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    return repo / "PREDICTED.json", output / "PREDICTED.json"


def main() -> int:
    source, destination = receipt_paths()
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(source, destination)
    except OSError as exc:
        print(f"could not copy {source} to {destination}: {exc}", file=sys.stderr)
        return 1
    print(f"bind receipt copied to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
