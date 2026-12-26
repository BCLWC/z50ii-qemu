#!/usr/bin/env python3
"""Apply a SAPLUGIN v6 (.zplugin) onto a stock Z50II eg2295_0103d0.bi image.

Usage:
    apply_zplugin.py <stock_eg.bi> <plugin.zplugin> <out_patched_eg.bi>
"""
import hashlib
import struct
import sys
import zlib
from pathlib import Path

MAGIC = b"ZPLUGIN\x00"
VERSION = 6
HEADER = struct.Struct("<8s4H4I32s32s4Q32s32s32s32s")
RECORD = struct.Struct("<IIQQII")


def replay(plugin: bytes, stock: bytes) -> bytes:
    fields = HEADER.unpack_from(plugin, 0)
    (magic, version, hdr_size, rec_size, _r0, count, region, fw, _r1,
     vendor, model, eg_len, table_off, data_off, data_end, _r2,
     orig_sha, res_sha, body_sha) = fields
    if magic != MAGIC or version != VERSION or hdr_size != HEADER.size or rec_size != RECORD.size:
        raise ValueError("Not a SAPLUGIN v6 package")
    if region != 1 or eg_len != len(stock):
        raise ValueError(f"Package region ({region}) or EG size ({eg_len} != {len(stock)}) mismatch")
    if hashlib.sha256(stock).digest() != orig_sha:
        raise ValueError("Stock EG SHA-256 does not match plugin pre-image")
    out = bytearray(stock)
    total_changed = 0
    for idx in range(count):
        r_region, length, off, ptr, orig_crc, new_crc = RECORD.unpack_from(
            plugin, table_off + idx * RECORD.size)
        if r_region != 1 or ptr < data_off or ptr + length > data_end:
            raise ValueError(f"Bad record #{idx}")
        lit = memoryview(plugin)[ptr:ptr + length]
        if (zlib.crc32(lit) & 0xFFFFFFFF) != new_crc:
            raise ValueError(f"Literal CRC mismatch in record #{idx}")
        if (zlib.crc32(memoryview(stock)[off:off + length]) & 0xFFFFFFFF) != orig_crc:
            raise ValueError(f"Stock CRC mismatch in record #{idx}")
        out[off:off + length] = lit
        total_changed += length
    patched = bytes(out)
    if hashlib.sha256(patched).digest() != res_sha:
        raise ValueError("Patched EG SHA-256 mismatch")
    v_name = vendor.rstrip(b"\x00").decode()
    m_name = model.rstrip(b"\x00").decode()
    print(f"Applied {v_name} {m_name} "
          f"fw=0x{fw:08x}: {count} records, {total_changed} bytes changed, "
          f"result sha256={res_sha.hex()[:16]}...")
    return patched


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    stock_p, zp_p, out_p = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    patched = replay(zp_p.read_bytes(), stock_p.read_bytes())
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_bytes(patched)
    print(f"Wrote {out_p} ({len(patched)} bytes)")


if __name__ == "__main__":
    main()
