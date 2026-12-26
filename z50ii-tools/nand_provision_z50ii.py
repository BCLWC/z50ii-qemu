#!/usr/bin/env python3
"""Nikon Z50II (C1.03) NAND provisioning tool (adapted from z5ii-qemu).

Disassembly-verified Z50II C1.03 (eg2295_0103d0.bi) addresses:
  STSQNAND task : 0x40D6D424
  BREAK         : 0x40D6D448 (right before bl 0x40c9d664 Linux NISI loader)
  READ_DONE     : 0x40C9D6B0 (right after bl 0x411530ac unit-0 read)
  WRITE         : 0x411531F8 (ANAND volume 0 write: w0=start_unit, w1=units, x2=src)
"""
import argparse, hashlib, json, os, re, socket, struct, subprocess, sys, time

BREAK = 0x40D6D448
READ_DONE = 0x40C9D6B0
WRITE = 0x411531F8
LI_ADDR = 0xA30000000
WIN_ADDR = 0xA07800000


class Rsp:
    def __init__(self, port):
        for _ in range(100):
            try:
                self.s = socket.create_connection(("127.0.0.1", port), 600)
                break
            except OSError:
                time.sleep(0.2)
        else:
            sys.exit("no gdbstub on port %d" % port)
        self.buf = b""

    def send(self, cmd):
        self.s.sendall(b"$" + cmd + b"#%02x" % (sum(cmd) & 0xFF))
        while True:
            c = self.s.recv(1)
            if c == b"+":
                return
            if not c:
                raise EOFError

    def recv(self):
        while True:
            i = self.buf.find(b"#")
            if i >= 0 and len(self.buf) >= i + 3:
                body = self.buf[self.buf.find(b"$") + 1:i]
                self.buf = self.buf[i + 3:]
                self.s.sendall(b"+")
                return body.decode()
            d = self.s.recv(65536)
            if not d:
                raise EOFError
            self.buf += d

    def cmd(self, c):
        self.send(c)
        return self.recv()

    def regs(self):
        g = self.cmd(b"g")
        return [int.from_bytes(bytes.fromhex(g[i * 16:(i + 1) * 16]), "little") for i in range(34)]

    def setreg(self, n, v):
        r = self.cmd(b"P%x=%s" % (n, v.to_bytes(8, "little").hex().encode()))
        if r != "OK":
            sys.exit("cannot set reg %d: %r" % (n, r))

    def mem(self, addr, n):
        r = self.cmd(b"m%x,%x" % (addr, n))
        return bytes.fromhex(r) if not r.startswith("E") else None

    def run_to(self, addr):
        self.cmd(b"Z0,%x,4" % addr)
        self.send(b"c")
        stop = self.recv()
        self.cmd(b"z0,%x,4" % addr)
        m = re.search(r"thread:([0-9a-fp.]+);", stop)
        if m:
            self.cmd(b"Hg" + m.group(1).encode())
        return m.group(1) if m else "?"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    for a in ("qemu", "eg", "loader", "mcu-image", "snor-user", "li", "nand"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--port", type=int, default=41236)
    a = ap.parse_args()

    li = open(a.li, "rb").read()
    if li[:4] != b"NISI":
        sys.exit("%s is not NISI" % a.li)
    units = 0
    for o in range(0x20, 0x60, 0x10):
        start, count = struct.unpack_from("<II", li, o)
        units = max(units, start + count)

    log = open(a.nand + ".qemu.log", "w")
    q = subprocess.Popen([
        a.qemu, "-machine",
        "nikon-z63,loader=%s,mcu-image=%s,snor-user=%s,nand=%s"
        % (a.loader, a.mcu_image, a.snor_user, a.nand),
        "-cpu", "cortex-a53", "-smp", "4,maxcpus=5", "-bios", a.eg,
        "-device", "loader,file=%s,addr=0x%x,force-raw=on" % (a.li, LI_ADDR),
        "-serial", "null", "-monitor", "none", "-display", "none",
        "-gdb", "tcp:127.0.0.1:%d" % a.port, "-S"], stdout=log, stderr=log)
    try:
        r = Rsp(a.port)
        r.cmd(b"qSupported:multiprocess+")
        r.cmd(b"?")
        th = r.run_to(BREAK)
        head = r.mem(LI_ADDR, 0x10)
        print("stopped in STSQNAND (%s); li intact=%s" % (th, head == li[:0x10]))
        if head != li[:0x10]:
            sys.exit("LI overwritten before STSQNAND")
        regs = r.regs()
        r.setreg(0, 0)
        r.setreg(1, units)
        r.setreg(2, LI_ADDR)
        r.setreg(30, BREAK)
        r.setreg(32, WRITE)
        t0 = time.time()
        r.run_to(BREAK)
        res = r.regs()[0] & 0xFFFFFFFF
        print("ANAND write(0, %d) = %d in %.1fs" % (units, res, time.time() - t0))
        if res != 0:
            sys.exit("ANAND write failed: %d" % res)
        assert r.regs()[31] == regs[31]
        r.run_to(READ_DONE)
        rd = r.regs()[0] & 0xFFFFFFFF
        got = r.mem(WIN_ADDR, 0x10)
        print("unit-0 read = %d, head = %s" % (rd, got[:4] if got else None))
        if rd != 0 or not got or got[:4] != b"NISI":
            sys.exit("readback verify failed")
    finally:
        q.terminate()
        q.wait()
        log.close()
    print("NAND PROVISIONED OK:", a.nand, sha256(a.nand))


if __name__ == "__main__":
    main()
