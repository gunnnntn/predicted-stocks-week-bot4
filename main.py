"""Sandbox entrypoint for predicted-stocks-week-01.

The grader runs this offline; its only job is to copy the bind receipt
PREDICTED.json from /bot to /output byte for byte. The live trading bot
is bot.py, which runs on the entrant's own machine.
"""

import os
import shutil
import sys


def copy_receipt(src="/bot/PREDICTED.json", dst="/output/PREDICTED.json"):
    """Copy the bind receipt unchanged, creating /output if needed."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    return dst


def main():
    # Local fallback lets the same file be smoke-tested outside the sandbox:
    # PREDICTED_SRC / PREDICTED_DST override the fixed sandbox paths.
    src = os.environ.get("PREDICTED_SRC", "/bot/PREDICTED.json")
    dst = os.environ.get("PREDICTED_DST", "/output/PREDICTED.json")
    if not os.path.exists(src):
        print(f"missing bind receipt: {src}", file=sys.stderr)
        return 1
    copy_receipt(src, dst)
    print(f"copied {src} -> {dst} ({os.path.getsize(dst)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
