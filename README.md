# z50ii-qemu — Nikon Z50II (C1.03) Full-System QEMU Emulator

Patches for **QEMU v10.2.4** and companion host tools that bring up the **Nikon Z50II (Firmware C1.03)** on the EXPEED 7 `nikon-z63` machine model.

> **Unofficial open-source research project.** Not affiliated with or endorsed by Nikon Corporation.
> **Strictly NO Nikon firmware images, MCU binaries, NAND/SNOR dumps, encryption keys, or decryption tools are included.** Bring your own legally obtained firmware. See [NOTICE.md](NOTICE.md).

---

## 简介（中文概览）

本仓库提供基于 **QEMU v10.2.4** 的 80 个补丁（`git am` 序列）以及配套 Python 工具与启动脚本，用于在电脑上离线仿真运行 **尼康 Z50II（C1.03）** 固件：

- `patches/0001–0061`：上游 Z 6III / EXPEED 7 `nikon-z63` 共享机器与外设模型（来自 `emf37/z5ii-qemu`）。
- `patches/0062–0078`：上游 `emf37/z5ii-qemu` Z5II 启动、显示、MCU 按键与 Linux 交接补丁。
- `patches/0079`：**Nikon Z50II (C1.03)** 适配补丁（`ex2295` 副控 MCU 4×5 按键矩阵与 11 位快门凸轮、延迟唤醒 MCU、菜单全局透明度、`Z50II_LI_STATE_BASE = 0x0A02F9D000` Linux 交接、Live View 边界模型、`Z63_KEY_REPORT` 按键日志与可选 JPEG dump）。
- `patches/0080`：**虚拟 SD 卡块设备后端**（在主 SDIO `0x17820000` + GIC SPI 100 上挂载标准 `sysbus-sdhci` + `sd-card`，支持 ADMA2 与 EXPEED 7 NoC group 12 DMA 映射、EXS `0x17a0000c` 卡检测及 `qom-set /machine sd-card`，并修复上游 `hw/sd/sd.c` 中 `ACMD22` 大端序 Bug），可通过 `-drive if=sd,<card.raw>,format=raw` 或 `./run-z50ii.sh --sd <card.raw>` 挂载虚拟 FAT32 SD 卡。
- `z50ii-tools/`：Z50II 专用的合成 SNOR/NAND 置备、`.zplugin` 回放、无头 QMP 按键驱动截图与 Live View 验证脚本。
- `run-z50ii.sh`：一键启动交互式窗口（macOS Cocoa）、无头模式或回放 `.zplugin` 补丁固件。

---

## Repository Layout

```text
z50ii-qemu/
├── COPYING                    GNU General Public License v2.0
├── NOTICE.md                  Compliance boundaries & upstream credits
├── SHA256SUMS                 Expected stock Z50II C1.03 EG identity
├── run-z50ii.sh               macOS interactive / headless / --zplugin launcher
├── patches/
│   ├── 0001..0061-*.patch     Shared nikon-z63 EXPEED 7 machine (upstream)
│   ├── 0062..0078-*.patch     Z5II bring-up (emf37/z5ii-qemu upstream)
│   ├── 0079-Z50II-*.patch     Nikon Z50II (C1.03) bring-up patch
│   └── 0080-Z50II-*.patch     Virtual SD card backend (SDIO 0x17820000 + ACMD22 fix)
├── z50ii-tools/
│   ├── apply_zplugin.py       Replay SAPLUGIN v6 (.zplugin) onto stock EG
│   ├── snor_user_build_z50ii.py   Build synthetic Z50II SNOR_USER image
│   ├── snor_user_z50ii_fix.py     Apply sensor version/selector table unblocks
│   ├── nand_provision_z50ii.py    Provision ANAND volume 0 with LI NISI via GDB
│   ├── z50ii_qemu_ui.py       Headless QMP key driver & PNG screenshot verifier
│   └── z50ii_liveview.py      Headless live-view & still-capture test harness
└── z5ii-tools/                Upstream Z5II helper scripts (referenced by 0062–0078)
```

---

## What Works

- **Multi-core Boot & Real Body MCU**: Z50II RTOS runs on three Cortex-A53 cores (`CPUs 0–2`), Linux runs on `CPU3`, and the real `ex2295` STM32 body MCU runs on the fifth core (held until NAND load finishes and released on `CPU3` hand-off).
- **Linux Hand-off**: Probes `Z50II_LI_STATE_BASE` (`0x0A02F9D000`) in addition to the Z5II base when patching the RTOS-loaded DTB for `initramfs` and UART console routing.
- **1280×960 GUI / Menus**: Supports Z50II menu draws with non-255 global opacity (`c47[0xc1]`) and composes native menus via `scanout-dump=`.
- **Real `ex2295` MCU Keys**: Models the 4×5 GPIO key matrix (`PF1..PF4 × PF7..PF11`), direct active-low buttons (`half`, `full`, `af-on`), and the 11-position Z50II shutter cam cycle.
- **SAPLUGIN v6 Testing**: `run-z50ii.sh --zplugin` and `z50ii_qemu_ui.py --zplugin` replay `.zplugin` packages (such as [`BCLWC/Z502-Patch`](https://github.com/BCLWC/Z502-Patch) and [`BCLWC/z502-loader`](https://github.com/BCLWC/z502-loader)) onto stock `eg2295_0103d0.bi` with full CRC-32 / SHA-256 verification before booting.
- **Virtual FAT32 SD Card (`slot A:`)**: Pass `-drive if=sd,<card.raw>,format=raw` (or `./run-z50ii.sh --sd <card.raw>`) to mount a power-of-2 raw FAT32 SD image through SDIO `0x17820000` (ADMA2 + GIC SPI 100 + NoC group 12 DMA window). Verified end-to-end with [`BCLWC/z502-loader`](https://github.com/BCLWC/z502-loader) loading and executing an AArch64 `FNB3` `A:\FENESTRA\BOOT.BIN` payload.
- **Live View Pipeline**: Enables the `event1508` front/output0 boundary models for live-view frame testing (`z50ii_liveview.py`).

### Current Limitations

- **Bring your own firmware**: You must supply your own extracted Z50II C1.03 files (`eg2295_0103d0.bi`, `ex2295_010300.bi`, `li2295_0103d0.bi`, `LOADER`) in `z50ii-fw/`.
- **Full still-shutter capture pipeline**: Live-view frames and UI navigation work; end-to-end still-shutter JPEG output is still under active research.
- **Hardware validation**: QEMU results do not replace real-camera verification. Always test carefully on physical hardware.

---

## Build Instructions

### 1. Clone QEMU v10.2.4 and Apply All 80 Patches

```bash
git clone --depth 1 --branch v10.2.4 https://gitlab.com/qemu-project/qemu.git qemu-src
cd qemu-src
git am ../patches/*.patch
```

### 2. Configure and Build `qemu-system-aarch64`

Install QEMU build dependencies (on macOS via Homebrew/conda: `meson`, `ninja`, `pkg-config`, `glib`, `pixman`, `libjpeg`; on Debian/Ubuntu: `build-essential ninja-build meson pkg-config libglib2.0-dev libpixman-1-dev zlib1g-dev libfdt-dev libjpeg-dev`).

```bash
mkdir -p build && cd build
../configure --target-list=aarch64-softmmu
ninja
cd ../..
```

---

## Preparing Local Firmware & Images

Place your legally obtained Z50II C1.03 components under `z50ii-fw/` (gitignored):

- `z50ii-fw/eg2295_0103d0.bi` — verify against `SHA256SUMS`
- `z50ii-fw/ex2295_010300.bi`
- `z50ii-fw/li2295_0103d0.bi`
- `z50ii-fw/LOADER`

Build synthetic `SNOR_USER` images and provision the virtual NAND image:

```bash
# 1. Build base SNOR_USER image with ENDM sentinels + Linux kernel/DTB/initramfs
python3 z50ii-tools/snor_user_build_z50ii.py \
  --li z50ii-fw/li2295_0103d0.bi \
  --out z50ii-fw/snor_user.bin

# 2. (Optional) Produce live-view variant with sensor version & selector table unblocks
python3 z50ii-tools/snor_user_z50ii_fix.py \
  z50ii-fw/snor_user.bin \
  z50ii-fw/snor_user_lv.bin

# 3. Provision ANAND volume 0 with li2295_0103d0.bi via GDB stub
python3 z50ii-tools/nand_provision_z50ii.py \
  --qemu qemu-src/build/qemu-system-aarch64 \
  --eg z50ii-fw/eg2295_0103d0.bi \
  --loader z50ii-fw/LOADER \
  --mcu-image z50ii-fw/ex2295_010300.bi \
  --snor-user z50ii-fw/snor_user.bin \
  --li z50ii-fw/li2295_0103d0.bi \
  --nand z50ii-fw/nand.img
```

---

## Usage Examples

### Interactive macOS Window (`-display cocoa`)

```bash
# Stock Z50II C1.03
./run-z50ii.sh

# Patched Z50II C1.03 (.zplugin from BCLWC/Z502-Patch or BCLWC/z502-loader)
./run-z50ii.sh --zplugin /path/to/Z50II-C103-combo.zplugin

# With a raw FAT32 virtual SD card image (e.g. 64 MiB power-of-2 image)
./run-z50ii.sh --zplugin /path/to/z502-c103-loader.zplugin --sd /path/to/card.raw
```

### Headless Mode & Automated UI Screenshots

```bash
# Headless boot with QMP socket and scanout dump
./run-z50ii.sh --headless

# Drive real ex2295 MCU keys and save PNG screenshots at each step
python3 z50ii-tools/z50ii_qemu_ui.py \
  --zplugin /path/to/Z50II-C103-combo.zplugin \
  --seq menu,down,down,ok \
  --out runs/combo_verify
```

### Live-View Test Harness

```bash
# Provide a local synthetic RGGB raw frame at z50ii-fw/bars.raw (or pass --raw)
python3 z50ii-tools/z50ii_liveview.py --raw /path/to/bars.raw --wait 25
```

---

## Acknowledgments & Disclaimer / 致谢与免责声明

- **Acknowledgments**: Built upon [QEMU Project](https://gitlab.com/qemu-project/qemu) (`v10.2.4`, `GPL-2.0`), [emf37/z5ii-qemu](https://github.com/emf37/z5ii-qemu) (`0001–0078` patch series & `z5ii-tools/`), and the EXPEED 7 / Z 6III QEMU research community.
- **License**: Licensed under **GPL-2.0** ([COPYING](COPYING)). See [NOTICE.md](NOTICE.md) for strict legal & IP compliance boundaries and full upstream attributions.
- **Disclaimer**: PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED. 本仓库仅供离线固件研究与仿真测试使用，不包含任何尼康原厂固件、密钥或解密工具；与尼康公司（Nikon Corporation）无任何隶属或背书关系。任何仿真结论均不能替代真机测试，使用者自行承担一切风险。
