#!/usr/bin/env python3
"""Check the unmodified upstream validator; this does not validate the factory."""

from hashlib import sha256
from pathlib import Path
import sys


EXPECTED = "a9fe7f062a260e00075f96232dcf820855ae29192b1176866834a625183fa897"
VALIDATOR = Path(__file__).with_name("validate_factory_files.py")


def main() -> int:
    try:
        actual = sha256(VALIDATOR.read_bytes()).hexdigest()
    except OSError as error:
        print(f"Cannot read vendored validator: {error}", file=sys.stderr)
        return 1
    if actual != EXPECTED:
        print(
            "Vendored validator differs from its pinned upstream version. "
            "Review the upstream change and update the checksum and notice together.",
            file=sys.stderr,
        )
        return 1
    print("Vendored validator checksum matches. Factory validation has not run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
