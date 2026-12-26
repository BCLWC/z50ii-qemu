#!/usr/bin/env python3
"""Build synthetic Nikon Z50II (C1.03) SNOR_USER image (0x45980000..0x48000000).

ENDM sentinels verified directly from eg2295_0103d0.bi SNOR table (0x44ACFEE0..0x44AD0520).
Linux kernel / DTB (0x0A07800000 window) / initramfs extracted from li2295_0103d0.bi.
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path

SNOR_BASE = 0x45980000
SNOR_SIZE = 0x2680000
ENDM_OFFSETS = [
    0x45A3FFFC,  # 0x45a20000 + 0x1fffc
    0x45A5FFFC,  # 0x45a40000 + 0x1fffc
    0x45C58000,  # 0x45aa0000 + 0x1b8000
    0x45D37300,  # 0x45d00000 + 0x37300 (Z50II exact size)
    0x45DBFFF8,  # 0x45da0000 + 0x1fff8
    0x45DDFFF8,  # 0x45dc0000 + 0x1fff8
    0x45DFFFF8,  # 0x45de0000 + 0x1fff8
    0x462DFFFC,  # 0x462a0000 + 0x3fffc
    0x462FFFFC,  # 0x462e0000 + 0x1fffc
    0x4639FFFC,  # 0x46300000 + 0x9fffc
]
KERNEL_ADDR = 0x46400000
DTB_ADDR = 0x469E0000
INITRD_ADDR = 0x46A00000
LINUX_WINDOW = struct.pack(">QQ", 0x0A07800000, 0x0D400000)


def li_members(li: bytes) -> list[bytes]:
    if len(li) < 0x30 or li[:4] != b"NISI":
        sys.exit("input is not a NISI LI container")
    count = struct.unpack_from("<I", li, 0x10)[0]
    members = []
    for i in range(count):
        first, blocks, nbytes = struct.unpack_from("<IIQ", li, 0x20 + i * 16)
        off = first << 11
        if nbytes == 0 or off + nbytes > len(li) or blocks != (nbytes + 0x7FF) // 0x800:
            sys.exit(f"LI member {i} invalid")
        members.append(li[off:off + nbytes])
    return members


def split_li(li: bytes) -> tuple[bytes, bytes, bytes]:
    kernel = initrd = None
    dtbs = []
    for m in li_members(li):
        if len(m) >= 2 and m[:2] == b"\x1f\x8b":
            initrd = m
        elif len(m) >= 0x3C and m[0x38:0x3C] == b"ARM\x64":
            kernel = m
        elif len(m) >= 4 and m[:4] == b"\xd0\x0d\xfe\xed":
            dtbs.append(m)
    matching = [m for m in dtbs if LINUX_WINDOW in m]
    if kernel is None or initrd is None or len(matching) != 1:
        sys.exit(f"LI parse failed: kernel={kernel is not None} initrd={initrd is not None} matching_dtbs={len(matching)}")
    return kernel, matching[0], initrd


def put(snor: bytearray, addr: int, data: bytes, name: str) -> None:
    off = addr - SNOR_BASE
    if off < 0 or off + len(data) > len(snor):
        sys.exit(f"{name} does not fit SNOR_USER at {addr:#x}")
    snor[off:off + len(data)] = data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--li", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    li = Path(a.li).read_bytes()
    kernel, dtb, initrd = split_li(li)
    snor = bytearray(SNOR_SIZE)
    for addr in ENDM_OFFSETS:
        put(snor, addr, b"ENDM", f"ENDM@{addr:#x}")
    # Also set resource 31 +0x120 CAPSEQ field = 1 (safe unblock for normal shutdown)
    put(snor, 0x462E0000 + 0xBC00 + 0x120, (1).to_bytes(4, "little"), "capseq")
    put(snor, KERNEL_ADDR, kernel, "kernel")
    put(snor, DTB_ADDR, dtb, "dtb")
    put(snor, INITRD_ADDR, initrd, "initramfs")

    out = bytes(snor)
    Path(a.out).write_bytes(out)
    print(f"kernel {len(kernel)} B @ {KERNEL_ADDR:#x}")
    print(f"dtb    {len(dtb)} B @ {DTB_ADDR:#x}")
    print(f"initrd {len(initrd)} B @ {INITRD_ADDR:#x}")
    print(f"sha256 {hashlib.sha256(out).hexdigest()}")


if __name__ == "__main__":
    main()
