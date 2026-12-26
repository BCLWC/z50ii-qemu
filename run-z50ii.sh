#!/usr/bin/env bash
# Nikon Z50II (C1.03) Full-System QEMU Emulator Launcher (macOS)
#
# Usage:
#   ./run-z50ii.sh                              # Boot stock Z50II C1.03 in interactive macOS window
#   ./run-z50ii.sh --zplugin /path/to/foo.zplugin  # Replay .zplugin onto stock EG and boot patched firmware
#   ./run-z50ii.sh --sd /path/to/card.raw       # Attach a raw FAT32 virtual SD card image (slot A:)
#   ./run-z50ii.sh --headless                   # Headless mode (writes runs/live_frame.ppm + QMP socket)
#
# Interactive window keyboard controls (when running with -display cocoa):
#   M            MENU
#   Enter        OK
#   Arrow keys   Up / Down / Left / Right
#   I            i-menu
#   P            Playback
#   D            DISP
#   Backspace    Delete
#   H / Space    Half-press / Full-press shutter
#   F1 / F2      Fn1 / Fn2
#   R            Movie record
#   A            AF-ON
#   = / -        Zoom in / Zoom out

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
QEMU="$ROOT/qemu-src/build/qemu-system-aarch64"
PY="${PY:-$ROOT/.deps/root/envs/qemu-build/bin/python3}"
[[ -x "$PY" ]] || PY="$(command -v python3)"
FW="$ROOT/z50ii-fw"
RUNS="$ROOT/runs"
mkdir -p "$RUNS"

EG_BIN="$FW/eg2295_0103d0.bi"
DISPLAY_ARGS=(-display cocoa)
EXTRA_MACHINE=""
QMP_ARGS=()
SD_ARGS=()
ZPLUGIN=""
TAG="interactive"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --zplugin)
            ZPLUGIN="$2"
            shift 2
            ;;
        --eg)
            EG_BIN="$2"
            shift 2
            ;;
        --sd)
            SD_ARGS=(-drive "if=sd,file=$2,format=raw")
            shift 2
            ;;
        --headless)
            DISPLAY_ARGS=(-display none)
            EXTRA_MACHINE=",scanout-dump=$RUNS/headless_frame.ppm"
            QMP_ARGS=(-qmp "unix:$RUNS/z50ii_qmp.sock,server,nowait")
            TAG="headless"
            shift
            ;;
        --help|-h)
            sed -n '2,25p' "$0"
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
done

if [[ -n "$ZPLUGIN" ]]; then
    EG_BIN="$RUNS/eg2295_patched_${TAG}.bi"
    echo "[z50ii-qemu] Replaying plugin: $ZPLUGIN"
    "$PY" "$ROOT/z50ii-tools/apply_zplugin.py" "$FW/eg2295_0103d0.bi" "$ZPLUGIN" "$EG_BIN"
fi

SNOR_COPY="$RUNS/snor_${TAG}.bin"
NAND_COPY="$RUNS/nand_${TAG}.img"
if [[ ! -f "$SNOR_COPY" ]]; then
    cp "$FW/snor_user.bin" "$SNOR_COPY"
fi
if [[ ! -f "$NAND_COPY" ]]; then
    cp "$FW/nand.img" "$NAND_COPY"
fi

MACHINE="nikon-z63"
MACHINE+=",loader=$FW/LOADER"
MACHINE+=",snor-user=$SNOR_COPY"
MACHINE+=",nand=$NAND_COPY"
MACHINE+=",mcu-image=$FW/ex2295_010300.bi"
MACHINE+=",mcu-wires=B14=a3:2+E3=a3:3+D12=a4:3+G6=a4:7+D7=a3:7"
MACHINE+=",mcu-capture-sync=on,gfx-skip-unmodelled=on,power-off=continue"
MACHINE+="$EXTRA_MACHINE"

echo "[z50ii-qemu] Booting Z50II C1.03 ($(basename "$EG_BIN"))..."
echo "[z50ii-qemu] Serial log -> $RUNS/serial_${TAG}.log"
echo "[z50ii-qemu] Wait ~25-35s for RTOS + Linux boot and screen scanout."

exec "$QEMU" \
    -machine "$MACHINE" \
    -cpu cortex-a53 -smp 4,maxcpus=5 \
    -bios "$EG_BIN" \
    "${DISPLAY_ARGS[@]}" \
    -serial "file:$RUNS/serial_${TAG}.log" \
    "${SD_ARGS[@]}" \
    "${QMP_ARGS[@]}"
