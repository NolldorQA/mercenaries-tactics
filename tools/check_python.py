"""Exit successfully when the current interpreter meets the minimum version."""
import sys


if __name__ == "__main__":
    raise SystemExit(0 if sys.version_info >= (3, 10) else 1)
