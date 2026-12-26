#!/usr/bin/env python3
"""Apply Z50II C1.03 synthetic sensor version & selector table unblocks to SNOR_USER.

Derived directly from Z50II C1.03 (eg2295_0103d0.bi):
  - Sensor version check at 0x411413b4:
      b0 = record63[0x0DF904], b1 = record63[0x0DF905]
      version = (b0 << 4) | (b1 >> 4)
      Requires version >= 0x104 and b0 == 0x12 (otherwise returns 0x400/0x200).
      We write 0x12, 0x00 -> version = 0x120 -> returns 0.
  - Sensor geometry selector table at 0x41142238:
      Reads 1-byte selector at record63[0x0D81C0 + idx], computes (sel - 1) << 5,
      then indexes 32-byte entries at record63[0x0D81E0].
      If selector == 0, (sel - 1) wraps and faults on live-view config!
      We set 32 selector bytes = 1 and entry #1 = (1024, 0, 0, 0).

Usage:
    snor_user_z50ii_fix.py <snor_in.bin> <snor_out.bin>
"""
import hashlib
import struct
import sys
from pathlib import Path

SNOR_SIZE = 0x2680000
SNOR_BASE = 0x45980000
RECORD63_OFF = 0x47E80000 - SNOR_BASE  # 0x2500000

Z50II_VERSION_OFF = 0x0DF904
Z50II_VERSION_BYTES = b"\x12\x00"

Z50II_SELECTOR_OFF = 0x0D81C0
Z50II_ENTRY_OFF = 0x0D81E0
Z50II_SELECTOR_COUNT = 32
Z50II_ENTRY_SIZE = 1024

# Unchecked 1-based selector tables at 0x4113b5e0..0x4113b71c (indexes 0x110-byte
# entries at record63 + 0x7BA0; selector == 0 wraps to 0xFFFFFFFF and aborts).
Z50II_LV_SEL_START = 0x003E80
Z50II_LV_SEL_END = 0x004160


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    data = bytearray(src.read_bytes())
    if len(data) != SNOR_SIZE:
        sys.exit(f"Expected 0x{SNOR_SIZE:x}-byte SNOR_USER, got 0x{len(data):x}")

    voff = RECORD63_OFF + Z50II_VERSION_OFF
    data[voff:voff + 2] = Z50II_VERSION_BYTES

    soff = RECORD63_OFF + Z50II_SELECTOR_OFF
    eoff = RECORD63_OFF + Z50II_ENTRY_OFF
    data[soff:soff + Z50II_SELECTOR_COUNT] = bytes([1]) * Z50II_SELECTOR_COUNT
    struct.pack_into("<HHHH", data, eoff, Z50II_ENTRY_SIZE, 0, 0, 0)

    lv_s = RECORD63_OFF + Z50II_LV_SEL_START
    lv_e = RECORD63_OFF + Z50II_LV_SEL_END
    lv_cnt = 0
    for i in range(lv_s, lv_e):
        if data[i] == 0:
            data[i] = 1
            lv_cnt += 1

    dst.write_bytes(bytes(data))
    print(f"Patched Z50II record 0x63:")
    print(f"  +0x{Z50II_VERSION_OFF:06x} sensor version = {Z50II_VERSION_BYTES.hex()}")
    print(f"  +0x{Z50II_SELECTOR_OFF:06x} selectors (32B) = 01..")
    print(f"  +0x{Z50II_ENTRY_OFF:06x} entry #1 = (size={Z50II_ENTRY_SIZE}, 0, 0, 0)")
    print(f"  +0x{Z50II_LV_SEL_START:06x}..0x{Z50II_LV_SEL_END:06x} LV selectors = 01.. ({lv_cnt} bytes)")
    print(f"  out sha256 = {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
