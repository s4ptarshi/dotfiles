#!/usr/bin/env python3
"""Apply or reset NVIDIA GTX 1650 Ti clock offsets via NVML (requires root)."""
import argparse
import ctypes
import sys


class ClockOffset(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint),
        ("type", ctypes.c_uint),    # 0=GRAPHICS, 1=SM, 2=MEM
        ("pstate", ctypes.c_uint),  # 0=P0
        ("clockOffsetMHz", ctypes.c_int),
        ("minClockOffsetMHz", ctypes.c_int),
        ("maxClockOffsetMHz", ctypes.c_int),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Set NVIDIA GPU clock offsets via NVML")
    parser.add_argument("--core", type=int, default=115, help="Core clock offset in MHz (default: +115)")
    parser.add_argument("--mem", type=int, default=400, help="Memory clock offset in MHz (default: +400)")
    parser.add_argument("--reset", action="store_true", help="Reset offsets to 0")
    parser.add_argument("--status", action="store_true", help="Query current offsets only")
    args = parser.parse_args()

    core = 0 if args.reset else args.core
    mem = 0 if args.reset else args.mem

    lib = ctypes.CDLL("libnvidia-ml.so.1")
    lib.nvmlErrorString.restype = ctypes.c_char_p
    rc = lib.nvmlInit_v2()
    if rc != 0:
        print(f"nvmlInit_v2 failed: {lib.nvmlErrorString(rc).decode()}", file=sys.stderr)
        return 1

    try:
        handle = ctypes.c_void_p()
        rc = lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(handle))
        if rc != 0:
            print(f"nvmlDeviceGetHandleByIndex_v2 failed: {lib.nvmlErrorString(rc).decode()}", file=sys.stderr)
            return 1

        ver = ctypes.sizeof(ClockOffset) | (1 << 24)
        if not args.status:
            for name, ctype, offset in [("GRAPHICS", 0, core), ("MEM", 2, mem)]:
                req = ClockOffset(version=ver, type=ctype, pstate=0, clockOffsetMHz=offset)
                rc = lib.nvmlDeviceSetClockOffsets(handle, ctypes.byref(req))
                if rc != 0:
                    print(f"Set {name} ({offset:+d} MHz) failed: {lib.nvmlErrorString(rc).decode()}", file=sys.stderr)
                    return 1

        for name, ctype in [("GRAPHICS", 0), ("MEM", 2)]:
            info = ClockOffset(version=ver, type=ctype, pstate=0)
            rc = lib.nvmlDeviceGetClockOffsets(handle, ctypes.byref(info))
            if rc == 0:
                print(f"{name}: {info.clockOffsetMHz:+d} MHz (allowed: {info.minClockOffsetMHz}..+{info.maxClockOffsetMHz})")
    finally:
        lib.nvmlShutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
