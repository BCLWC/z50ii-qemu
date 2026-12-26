# Notice & Compliance Boundaries

**`z50ii-qemu`** — QEMU v10.2.4 patch series and tooling for the **Nikon Z50II (Firmware C1.03)** EXPEED 7 research machine.

## License

This repository is licensed under the **GNU General Public License v2.0** (`GPL-2.0`; full text in [COPYING](COPYING)), matching QEMU and upstream `emf37/z5ii-qemu`.

## Strict Legal & IP Boundaries

1. **NO Nikon Firmware Distributed**: This repository contains **zero** Nikon firmware images (`*.bi`, `*.bin`), MCU binaries, NAND/SNOR dumps, raw sensor captures (`*.raw`), or `.zplugin` packages. Users must legally own their camera hardware and supply their own firmware files locally under `z50ii-fw/`.
2. **NO Keys or Decryption Tools**: This repository does **not** include encryption keys, signing certificates, firmware decryption utilities, or anti-circumvention tools.
3. **Minimal Interoperability Anchors**: Virtual addresses, offsets, and hashes in `patches/` and `z50ii-tools/` are strictly functional interoperability parameters required to run user-supplied Z50II C1.03 firmware in QEMU.
4. **No Affiliation**: Independent, unofficial open-source research project. Not affiliated with or endorsed by Nikon Corporation. All trademarks belong to their respective owners.

## Upstream Acknowledgements

- **[QEMU Project](https://gitlab.com/qemu-project/qemu)**: Base emulator (`v10.2.4`, `GPL-2.0`).
- **[emf37/z5ii-qemu](https://github.com/emf37/z5ii-qemu)**: Upstream 78-patch QEMU v10.2.4 series (`0001–0078`) and `z5ii-tools/` (`GPL-2.0`).
- **Z 6III / EXPEED 7 QEMU research community**: Foundational `nikon-z63` and `nikon-z9lab` machine and peripheral models included via patches `0001–0061`.
- **[BCLWC/Z502-Patch](https://github.com/BCLWC/Z502-Patch)**: Companion Nikon Z50II C1.03 modular native-menu firmware patch suite (`AGPL-3.0-or-later`), verified via `z50ii-tools/apply_zplugin.py` and `z50ii-tools/z50ii_qemu_ui.py`.

## Disclaimer

PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED. This emulator is intended for offline firmware research and testing only.
