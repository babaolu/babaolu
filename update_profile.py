"""Thin backwards-compatible wrapper invoking `python -m portfolio weekly`."""

import sys

from portfolio.cli import main

if __name__ == "__main__":
    sys.exit(main(["weekly"]))
