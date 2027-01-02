"""Adversarial isolation self-check inside a hardened container."""

from __future__ import annotations

import os
import socket
import sys


def main() -> int:
    uid = os.getuid()
    ro_blocked = False
    net_blocked = False

    try:
        with open("/etc/mm-isolation-probe", "w", encoding="utf-8") as f:
            f.write("x")
    except OSError:
        ro_blocked = True

    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=1):
            pass
    except OSError:
        net_blocked = True

    print(f"UID={uid} RO_BLOCKED={ro_blocked} NET_BLOCKED={net_blocked}")
    return 0 if (uid == 65534 and ro_blocked and net_blocked) else 1


if __name__ == "__main__":
    sys.exit(main())
