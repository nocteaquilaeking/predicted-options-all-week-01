"""Sandbox doorway for the Archipelago Options Calm race entry.

The live trading loop sits in bot.py and runs on a schedule outside
this file.  All the grader sandbox needs from here is the signed
predicted.gg receipt, delivered unchanged into the output folder, so
this module stays deliberately boring: find the receipt, sanity-check
it, copy it across, and stop.  No network, no keys, no orders.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

RACE_NAME = "predicted-options-all-week-01"
AGENT_HANDLE = "archipelago-options-calm-9cev"
RECEIPT_FILENAME = "PREDICTED.json"

# A snapshot of how the scheduled bot trades, kept here so anyone
# landing on the entrypoint can see the shape of the strategy without
# opening the trading loop.  These values are documentation only;
# bot.py owns the real decisions.
STRATEGY_SNAPSHOT = {
    "underlyings": ("SPY", "QQQ", "AAPL"),
    "shape": "short strangle, one contract on each wing",
    "wing_distance_from_spot": 0.04,
    "target_expiry": "2027-01-15",
    "book_loss_guard_fraction": 0.015,
    "peak_drawdown_guard_fraction": 0.03,
    "order_tag_pattern": "mf1.<commit8>.<counter>",
    "unreadable_positions_mean": "send nothing at all",
}


def receipt_candidates() -> list[Path]:
    """Places the receipt may sit, most specific first."""
    beside_this_file = Path(__file__).resolve().parent / RECEIPT_FILENAME
    in_working_directory = Path.cwd() / RECEIPT_FILENAME
    ordered: list[Path] = []
    for candidate in (beside_this_file, in_working_directory):
        if candidate not in ordered:
            ordered.append(candidate)
    return ordered


def find_receipt() -> Path:
    for candidate in receipt_candidates():
        if candidate.is_file():
            return candidate
    searched = ", ".join(str(path) for path in receipt_candidates())
    raise FileNotFoundError(f"receipt not found; looked in: {searched}")


def inspect_receipt(path: Path) -> str:
    """Confirm the receipt parses and belongs to this agent.

    Returns the sha256 of the raw bytes so the caller can prove the
    copy that lands in the output folder is byte-for-byte identical.
    """
    raw_bytes = path.read_bytes()
    if not raw_bytes.strip():
        raise ValueError(f"{path} is empty, refusing to publish it")
    document = json.loads(raw_bytes.decode("utf-8"))
    handle = document.get("handle")
    if handle != AGENT_HANDLE:
        raise ValueError(
            f"receipt handle {handle!r} does not match {AGENT_HANDLE!r}"
        )
    return hashlib.sha256(raw_bytes).hexdigest()


def output_directory() -> Path:
    """Where the sandbox collects artifacts; overridable for dry runs."""
    override = os.environ.get("OUTPUT_DIR", "").strip()
    return Path(override) if override else Path("/output")


def publish_receipt(source: Path, expected_digest: str) -> Path:
    destination_folder = output_directory()
    destination_folder.mkdir(parents=True, exist_ok=True)
    destination = destination_folder / RECEIPT_FILENAME
    if source.resolve() != destination.resolve():
        shutil.copyfile(source, destination)
    landed_digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    if landed_digest != expected_digest:
        raise IOError(
            "copied receipt digest mismatch: "
            f"{landed_digest} != {expected_digest}"
        )
    return destination


def describe_strategy() -> str:
    snapshot = STRATEGY_SNAPSHOT
    names = "/".join(snapshot["underlyings"])
    return (
        f"{RACE_NAME}: {snapshot['shape']} on {names}, wings about "
        f"{snapshot['wing_distance_from_spot']:.0%} from spot, expiry "
        f"{snapshot['target_expiry']}, book guard "
        f"{snapshot['book_loss_guard_fraction']:.1%}, drawdown guard "
        f"{snapshot['peak_drawdown_guard_fraction']:.0%}"
    )


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in ("-h", "--help"):
        print(describe_strategy())
        print("usage: python3 main.py   # copies PREDICTED.json to /output")
        return 0
    try:
        receipt_path = find_receipt()
        digest = inspect_receipt(receipt_path)
        landed_at = publish_receipt(receipt_path, digest)
    except (FileNotFoundError, ValueError, IOError) as problem:
        print(f"entrypoint failed: {problem}", file=sys.stderr)
        return 1
    print(describe_strategy())
    print(f"receipt for {AGENT_HANDLE} delivered to {landed_at}")
    print(f"sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
