#!/usr/bin/env python3
"""Boot Nikon Z50II (C1.03) in QEMU with real live-view pipeline & still capture."""
import argparse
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="lv6")
    ap.add_argument("--zplugin", type=Path, default=None)
    ap.add_argument("--raw", type=Path, default=FW / "bars.raw")
    ap.add_argument("--snor", type=Path, default=FW / "snor_user_lv.bin")
    ap.add_argument("--shoot", action="store_true", help="Press half -> full shutter after live view starts")
    ap.add_argument("--wait", type=float, default=25.0)
    args = ap.parse_args()

    runs = ROOT / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    jdir = runs / f"{args.tag}_jpegs"
    jdir.mkdir(parents=True, exist_ok=True)
    for p in jdir.iterdir():
        p.unlink()

    eg_bin = FW / "eg2295_0103d0.bi"
    if args.zplugin:
        eg_bin = runs / f"{args.tag}_patched_eg.bi"
        subprocess.run(
            [sys.executable, str(APPLY_SCRIPT), str(FW / "eg2295_0103d0.bi"),
             str(args.zplugin), str(eg_bin)],
            check=True,
        )

    snor = runs / f"{args.tag}_snor.bin"
    nand = runs / f"{args.tag}_nand.img"
    shutil.copyfile(args.snor, snor)
    shutil.copyfile(FW / "nand.img", nand)
    sock_path = runs / f"{args.tag}_qmp.sock"
    ppm_path = runs / f"{args.tag}_frame.ppm"
    serial_log = runs / f"{args.tag}_serial.log"
    stderr_log = runs / f"{args.tag}_stderr.log"
    for pth in (sock_path, ppm_path, serial_log, stderr_log):
        if pth.exists():
            pth.unlink()

    machine = (
        f"nikon-z63,loader={FW / 'LOADER'}"
        f",snor-user={snor},nand={nand}"
        f",mcu-image={FW / 'ex2295_010300.bi'}"
        f",mcu-wires=B14=a3:2+E3=a3:3+D12=a4:3+G6=a4:7+D7=a3:7"
        f",mcu-capture-sync=on,gfx-skip-unmodelled=on,power-off=continue"
        f",z9-capture=on,z9-capture-raw={args.raw}"
        f",scanout-dump={ppm_path}"
    )

    env = os.environ.copy()
    env["Z50II_JPEG_DUMP_DIR"] = str(jdir)
    cmd = [
        str(QEMU), "-machine", machine,
        "-cpu", "cortex-a53", "-smp", "4,maxcpus=5",
        "-bios", str(eg_bin),
        "-display", "none",
        "-serial", f"file:{serial_log}",
        "-qmp", f"unix:{sock_path},server,nowait",
    ]

    with open(stderr_log, "wb") as errf:
        p = subprocess.Popen(cmd, stderr=errf, stdout=subprocess.DEVNULL, env=env)
        try:
            for _ in range(150):
                if sock_path.exists():
                    break
                time.sleep(0.1)
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(str(sock_path))
            f = s.makefile("rwb", buffering=0)
            f.readline()
            f.write(b'{"execute":"qmp_capabilities"}\n')
            f.readline()

            def qmp(c, a=None):
                req = {"execute": c}
                if a:
                    req["arguments"] = a
                f.write((json.dumps(req) + "\n").encode())
                while True:
                    line = f.readline()
                    if not line:
                        return None
                    obj = json.loads(line)
                    if "event" not in obj:
                        return obj

            t0 = time.time()
            lv_ok = False
            while time.time() - t0 < args.wait:
                if p.poll() is not None:
                    print(f"QEMU exited early rc={p.returncode}")
                    break
                time.sleep(2.5)
                st = qmp("qom-get", {"path": "/machine/z9lab", "property": "raw-pipeline-state"})
                val = json.loads(st["return"]) if st and "return" in st else {}
                fr = val.get("frames") or 0
                rj = val.get("rejects") or 0
                print(f"t={time.time()-t0:.1f}s ppm={ppm_path.exists()} frames={fr} rejects={rj}", flush=True)
                if fr >= 20 and ppm_path.exists():
                    time.sleep(2.0)
                    lv_ok = True
                    break

            if ppm_path.exists():
                Image.open(ppm_path).save(runs / f"{args.tag}_boot.png")
                print(f"saved {runs / f'{args.tag}_boot.png'}", flush=True)

            st = qmp("qom-get", {"path": "/machine/z9lab", "property": "raw-pipeline-state"})
            if st and "return" in st:
                val = json.loads(st["return"])
                print("outputs:", val.get("outputs"), flush=True)

            if args.shoot and lv_ok:
                print(">>> Pressing half -> half:full -> release", flush=True)
                qmp("qom-set", {"path": "/machine", "property": "mcu-keys", "value": "half"})
                time.sleep(1.5)
                qmp("qom-set", {"path": "/machine", "property": "mcu-keys", "value": "half:full"})
                time.sleep(1.5)
                qmp("qom-set", {"path": "/machine", "property": "mcu-keys", "value": ""})
                for i in range(6):
                    time.sleep(2.0)
                    jpegs = sorted(x.name for x in jdir.iterdir())
                    print(f"post-shutter +{(i+1)*2}s jpegs={jpegs}", flush=True)
                    if jpegs:
                        break
                if ppm_path.exists():
                    Image.open(ppm_path).save(runs / f"{args.tag}_after.png")
                    print(f"saved {runs / f'{args.tag}_after.png'}", flush=True)
            print("final jpegs:", sorted(x.name for x in jdir.iterdir()), flush=True)
        finally:
            p.terminate()
            try:
                p.wait(timeout=3)
            except Exception:
                p.kill()


if __name__ == "__main__":
    main()
