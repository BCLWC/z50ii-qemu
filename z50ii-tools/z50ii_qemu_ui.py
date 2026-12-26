#!/usr/bin/env python3
"""Headless Nikon Z50II (C1.03) QEMU UI driver & screenshot verifier.

Boots Z50II C1.03 (stock or patched via --zplugin), waits for screen scanout +
Linux shell, drives real ex2295 STM32 MCU keys over QMP, and saves PNG
screenshots at every step.

Example:
    ./z50ii-tools/z50ii_qemu_ui.py \
        --zplugin /path/to/Z50II-C103-combo.zplugin \
        --seq menu,down,down \
        --out runs/combo_verify
"""
import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
QEMU = ROOT / "qemu-src" / "build" / "qemu-system-aarch64"
FW = ROOT / "z50ii-fw"
APPLY_SCRIPT = ROOT / "z50ii-tools" / "apply_zplugin.py"


def qmp_connect(sock_path: Path, timeout: float = 15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if sock_path.exists():
            s = socket.socket(socket.AF_UNIX)
            s.connect(str(sock_path))
            f = s.makefile("rwb")
            f.readline()  # greeting
            f.write(b'{"execute":"qmp_capabilities"}\n')
            f.flush()
            f.readline()
            return s, f
        time.sleep(0.1)
    raise RuntimeError(f"QMP socket did not appear: {sock_path}")


def qmp_set_keys(f, value: str):
    cmd = json.dumps({
        "execute": "qom-set",
        "arguments": {"path": "/machine", "property": "mcu-keys", "value": value},
    })
    f.write(cmd.encode() + b"\n")
    f.flush()
    while True:
        line = f.readline()
        if not line:
            raise RuntimeError("QMP closed unexpectedly")
        msg = json.loads(line)
        if "return" in msg or "error" in msg:
            return msg


def main():
    ap = argparse.ArgumentParser(description="Drive Z50II QEMU UI via QMP keys and save PNGs")
    ap.add_argument("--zplugin", type=Path, default=None, help="Optional .zplugin to replay onto stock EG")
    ap.add_argument("--eg", type=Path, default=None, help="Optional pre-patched eg2295_0103d0.bi")
    ap.add_argument("--seq", type=str, default="menu", help="Comma-separated key sequence (e.g. menu,down,down,ok)")
    ap.add_argument("--out", type=Path, default=ROOT / "runs" / "ui", help="Output prefix for PNGs and logs")
    ap.add_argument("--hold", type=float, default=0.8, help="Key hold seconds (default 0.8)")
    ap.add_argument("--settle", type=float, default=2.0, help="Post-key settle seconds (default 2.0)")
    ap.add_argument("--boot-timeout", type=float, default=45.0, help="Boot timeout seconds (default 45)")
    args = ap.parse_args()

    out_prefix = args.out
    out_prefix.parent.mkdir(parents=True, exist_ok=True)

    eg_bin = args.eg or (FW / "eg2295_0103d0.bi")
    if args.zplugin:
        eg_bin = Path(f"{out_prefix}_patched_eg.bi")
        subprocess.run(
            [sys.executable, str(APPLY_SCRIPT), str(FW / "eg2295_0103d0.bi"),
             str(args.zplugin), str(eg_bin)],
            check=True,
        )

    snor_copy = Path(f"{out_prefix}_snor.bin")
    nand_copy = Path(f"{out_prefix}_nand.img")
    shutil.copyfile(FW / "snor_user.bin", snor_copy)
    shutil.copyfile(FW / "nand.img", nand_copy)

    qmp_sock = Path(f"{out_prefix}_qmp.sock")
    ppm = Path(f"{out_prefix}_frame.ppm")
    serial_log = Path(f"{out_prefix}_serial.log")
    stderr_log = Path(f"{out_prefix}_stderr.log")
    for p in (qmp_sock, ppm, serial_log, stderr_log):
        if p.exists():
            p.unlink()

    machine = (
        f"nikon-z63,loader={FW / 'LOADER'}"
        f",snor-user={snor_copy},nand={nand_copy}"
        f",mcu-image={FW / 'ex2295_010300.bi'}"
        f",mcu-wires=B14=a3:2+E3=a3:3+D12=a4:3+G6=a4:7+D7=a3:7"
        f",mcu-capture-sync=on,gfx-skip-unmodelled=on,power-off=continue"
        f",scanout-dump={ppm}"
    )

    errf = open(stderr_log, "w")
    q = subprocess.Popen(
        [
            str(QEMU), "-machine", machine,
            "-cpu", "cortex-a53", "-smp", "4,maxcpus=5",
            "-bios", str(eg_bin),
            "-display", "none",
            "-serial", f"file:{serial_log}",
            "-qmp", f"unix:{qmp_sock},server,nowait",
        ],
        stdout=subprocess.DEVNULL,
        stderr=errf,
    )

    try:
        s, f = qmp_connect(qmp_sock)
        t0 = time.time()
        def frame_nonblack() -> bool:
            if not ppm.exists():
                return False
            try:
                im = Image.open(ppm)
                ext = im.getextrema()
                return any(hi > 20 for (_, hi) in ext)
            except Exception:
                return False

        def frame_hash():
            try:
                return hashlib.sha256(ppm.read_bytes()).hexdigest()
            except Exception:
                return None

        while time.time() - t0 < args.boot_timeout:
            if q.poll() is not None:
                raise RuntimeError(f"QEMU exited early with code {q.returncode}; see {stderr_log}")
            if not ppm.exists() and time.time() - t0 > 12.0 and stderr_log.exists():
                if "SYSRESETREQ at" in stderr_log.read_text(errors="ignore"):
                    raise RuntimeError("MCU_BOOT_RACE")
            if frame_nonblack() and serial_log.exists() and b"Enter 'help'" in serial_log.read_bytes():
                break
            time.sleep(0.5)
        # Wait for initial boot frame to finish composing and settle
        last_h = frame_hash()
        last_ch = time.time()
        while time.time() - t0 < args.boot_timeout + 15:
            time.sleep(0.4)
            h = frame_hash()
            if h != last_h:
                last_h = h
                last_ch = time.time()
            if frame_nonblack() and time.time() - last_ch >= 2.5:
                break
        print(f"Booted & first HUD rendered in {time.time() - t0:.1f}s (nonblack={frame_nonblack()})")
        if not ppm.exists():
            raise RuntimeError(f"No scanout frame generated; see {stderr_log}")

        def snap(tag: str):
            dst = Path(f"{out_prefix}_{tag}.png")
            Image.open(ppm).save(dst)
            h = hashlib.sha256(ppm.read_bytes()).hexdigest()[:12]
            print(f"  saved {dst} (sha256={h})")

        def key_reports():
            try:
                return [ln for ln in stderr_log.read_text(errors="ignore").splitlines()
                        if "Z63_KEY_REPORT" in ln]
            except Exception:
                return []

        def wait_key_report(prev_count: int, want_idle: bool, timeout: float = 12.0):
            deadline = time.time() + timeout
            while time.time() < deadline:
                reps = key_reports()
                if len(reps) > prev_count:
                    for ln in reps[prev_count:]:
                        is_idle = "(all idle)" in ln
                        if is_idle == want_idle:
                            return ln, len(reps)
                time.sleep(0.1)
            return None, len(key_reports())

        snap("00_boot")
        keys = [k.strip() for k in args.seq.split(",") if k.strip()]
        for idx, k in enumerate(keys, start=1):
            if k.startswith("wait:"):
                time.sleep(float(k.split(":", 1)[1]))
                snap(f"{idx:02d}_wait")
                continue
            before_h = frame_hash()
            n0 = len(key_reports())
            qmp_set_keys(f, k)
            rep_dn, n1 = wait_key_report(n0, want_idle=False, timeout=12.0)
            time.sleep(0.2)
            qmp_set_keys(f, "")
            rep_up, _ = wait_key_report(n1, want_idle=True, timeout=12.0)
            print(f"  key[{idx}]={k}: down={rep_dn.strip() if rep_dn else 'TIMEOUT'} up={'ok' if rep_up else 'TIMEOUT'}")
            # Wait for frame change and settle (up to max(settle, 12s))
            deadline = time.time() + max(args.settle, 12.0)
            last_h = before_h
            last_ch = time.time()
            while time.time() < deadline:
                time.sleep(0.35)
                h = frame_hash()
                if h != last_h:
                    last_h = h
                    last_ch = time.time()
                if last_h != before_h and time.time() - last_ch >= args.settle:
                    break
            snap(f"{idx:02d}_{k}")
    finally:
        q.terminate()
        try:
            q.wait(timeout=3)
        except Exception:
            q.kill()
        errf.close()


if __name__ == "__main__":
    main()
