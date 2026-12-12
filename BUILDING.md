# Rebuilding the binaries

All binaries were built on Linux from Rockbox commit `3f9b8fc`, with arm-none-eabi gcc 8.3 (symlinked as `arm-elf-eabi-*` on PATH) and mingw-w64 for the Windows tool.

## syscfgtool bootloader (`build/bl6g-syscfgtool-*.ipod`)

```
git clone https://git.rockbox.org/cgit/rockbox.git && cd rockbox && git checkout 3f9b8fc
python3 /path/to/rockbox-patches/apply_hook.py .            # add --dryrun for the no-write build
mkdir build-bl6g && cd build-bl6g
../tools/configure --target=ipod6g --type=b                  # standard Rockbox bootloader configure
make
```

Before re-applying the hook, run `git checkout -- bootloader/`.

Check every build. The real build must contain exactly one `bootflash_write` symbol, and the dry-run build must contain none:

```
arm-elf-eabi-nm bootloader.elf | grep -c bootflash_write
```

RAM-run image for read-only dumps (nothing is installed): `mks5lboot --mkdfu-raw bootloader.bin out.dfu`, then send it from DFU with `mks5lboot --dfusend out.dfu`.

## Apple-first bootloader (`build/bootloader-ipod6g-applefirst.ipod`)

The Rockbox 6G bootloader from commit `3f9b8fc` (newer than the vendored official image: it has stock's LBA48 guard) with the start-up choice inverted: the Apple firmware starts by default; MENU at power-on or the hold switch starts Rockbox. SELECT+LEFT / SELECT+PLAY are unchanged. Apple starts early (no disk spin-up) only when HwVr >= 0x130200 (LBA48-capable firmware, as on re-identified units); otherwise the decision goes through stock's LBA48 guard after spin-up.

Side effect: on a unit with HwVr below 0x130200 and a disk over 128 GiB (2^28 sectors), stock's guard stops a normal power-on at "OF does not support LBA48" (stock shows that only with hold on). Hold MENU or set hold to start Rockbox there. Re-identified units are not affected.

```
git checkout -- bootloader/
python3 /path/to/rockbox-patches/apply_applefirst.py .
mkdir build-bl6g && cd build-bl6g
../tools/configure --target=ipod6g --type=b
make VERSION=3f9b8fcA1-applefirst
```

The shipped file: sha256 `52dab1506cc06df53942ee42a5d10f1469748b0da97f294fd612284bfe3cc55a`.

## mks5lboot-202 (`vendor/mks5lboot-202/mks5lboot.exe`)

The same `utils/mks5lboot` from Rockbox, but with its embedded dual-boot installer (`dualboot.c`) regenerated from source. The checked-in blob at `3f9b8fc` was stale: its OF table only covered 1.1.2, 2.0.1, 2.0.4 and 2.0.5.

```
cd utils/mks5lboot/dualboot
make CONFIGDIR_ipod6g=<path-to-rockbox>/firmware/export CONFIGDIR_ipodnano3g=<path-to-rockbox>/firmware/export   # regenerates ../dualboot.c
cd .. && make CROSS=x86_64-w64-mingw32-
```

The regenerated `dualboot.c` used for the shipped exe is kept as `vendor/mks5lboot-202/dualboot-generated.c`.

## Beep test (RAM-only, no NOR write code)

If an iPod seems silent, first check the back case is on: the 6G piezo is mounted on it. To compare piezo
drive methods on a unit, build the dry-run bootloader with `SYSCFGTOOL_BEEPLAB` and RAM-run it:

```
python3 /path/to/rockbox-patches/apply_hook.py . --dryrun
echo '#define SYSCFGTOOL_BEEPLAB 1' >> bootloader/syscfgtool_config.h
cd build-bl6g && make && mks5lboot --mkdfu-raw bootloader.bin beeplab.dfu   # then --dfusend from DFU
```

It waits for SELECT, then plays 8 numbered variants (one pin / two pins / timer PWM, fixed tones and
rising sweeps), each repeating until SELECT. All 8 were audible on iPod #3 with the back case fitted.

## Host tests for the validator

```
python rockbox-patches/test/gen_fixtures.py fx > cases.txt
cd rockbox-patches/test && cc -std=c99 -Wall -Wextra -I.. test_syscfgvalid.c ../syscfgvalid.c -o t && ./t ../../fx $(cat ../../cases.txt)
```
